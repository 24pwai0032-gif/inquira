"""7. Fact-Checker: is each key claim backed by the text of its sources?

Code first: for every key claim, collect the stored text of its cited sources (snippet or
extracted text, plus the quotes researchers took from it). Claims are split over two or more
calls when the evidence would not fit the prompt budget.
LLM: supported, weak or unsupported, with a short note, one entry per claim in order.
Code after: claim text and source ids always come from the Analyst (the model cannot reword a
claim to make it pass); a claim the model skipped counts as unsupported.
Writes verified_claims (all three labels). Unsupported claims are logged as warnings, and the
Writer uses only supported and weak ones.
"""

from collections import defaultdict

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, plural, truncate
from app.core.config import FACT_CHECK_PROMPT_TOKENS
from app.graph.state import ResearchState
from app.schemas.agents import FactCheckOutput, Finding, RankedSource, VerifiedClaim
from app.services.llm import estimate_tokens

AGENT = "fact_checker"
EVIDENCE_CHARS = 500
QUOTES_PER_SOURCE = 3
SKIPPED_NOTE = "Not checked by the model, so it is treated as unsupported."


def evidence_text(source: RankedSource, quotes: list[str]) -> str:
    lines = [
        f"[{source.id}] {truncate(source.title, 120)}",
        truncate(source.snippet, EVIDENCE_CHARS),
    ]
    lines += [f'Quote: "{q}"' for q in quotes[:QUOTES_PER_SOURCE]]
    return "\n".join(lines)


def quotes_by_source(findings: list[Finding]) -> dict[str, list[str]]:
    quotes: dict[str, list[str]] = defaultdict(list)
    for f in findings:
        for sid in f.source_ids:
            if f.quote and f.quote not in quotes[sid]:
                quotes[sid].append(f.quote)
    return quotes


def claims_block(
    claims: list[Finding], sources: dict[str, RankedSource], quotes: dict[str, list[str]]
) -> str:
    used = list(dict.fromkeys(i for c in claims for i in c.source_ids if i in sources))
    evidence = "\n\n".join(evidence_text(sources[i], quotes.get(i, [])) for i in used)
    listed = "\n".join(
        f"{n}. {c.claim} [{', '.join(c.source_ids)}]" for n, c in enumerate(claims, start=1)
    )
    return f"Source texts:\n{evidence}\n\nClaims to check:\n{listed}"


def batches(
    claims: list[Finding], sources: dict[str, RankedSource], quotes: dict[str, list[str]]
) -> list[list[Finding]]:
    """Greedy split so each call's evidence stays under FACT_CHECK_PROMPT_TOKENS."""
    groups: list[list[Finding]] = [[]]
    for c in claims:
        trial = [*groups[-1], c]
        if groups[-1] and estimate_tokens(claims_block(trial, sources, quotes)) > (
            FACT_CHECK_PROMPT_TOKENS
        ):
            groups.append([c])
        else:
            groups[-1] = trial
    return [g for g in groups if g]


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def align(claims: list[Finding], out: FactCheckOutput) -> list[VerifiedClaim]:
    """One verdict per claim: by position when counts match, else by claim text."""
    if len(out.claims) == len(claims):
        verdicts = list(out.claims)
    else:
        by_text = {_norm(v.claim): v for v in out.claims}
        verdicts = [by_text.get(_norm(c.claim)) for c in claims]
    result = []
    for c, v in zip(claims, verdicts, strict=True):
        status, note = (v.status, v.note) if v is not None else ("unsupported", SKIPPED_NOTE)
        result.append(
            VerifiedClaim(claim=c.claim, source_ids=c.source_ids, status=status, note=note)
        )
    return result


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    claims = state["analysis"].key_claims
    sources = {s.id: s for s in state.get("ranked_sources", []) if s.keep}
    quotes = quotes_by_source(state.get("ranked_findings", []))
    verified: list[VerifiedClaim] = []
    async with AgentSpan(AGENT, config) as span:
        groups = batches(claims, sources, quotes)
        if len(groups) > 1:
            span.log(f"Checking {plural(len(claims), 'claim')} in {plural(len(groups), 'batch')}")
        for group in groups:
            out = await span.llm(
                FactCheckOutput, {"claims_with_evidence": claims_block(group, sources, quotes)}
            )
            verified += align(group, out)
        counts = {s: sum(v.status == s for v in verified) for s in ("supported", "weak")}
        dropped = [v for v in verified if v.status == "unsupported"]
        for v in dropped:
            span.warn(f"Dropped unsupported claim: {truncate(v.claim, 140)} ({v.note})")
        span.log(f"{counts['supported']} supported, {counts['weak']} weak, {len(dropped)} dropped")
    return {"verified_claims": verified, **span.bookkeeping()}
