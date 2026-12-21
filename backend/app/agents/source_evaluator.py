"""5. Source Evaluator: which sources the team can trust.

Code first:
- dedupe by normalised URL and assign final ids S1..Sn; ids are stable across research rounds,
  new sources are numbered after the highest one (D16)
- a domain hint per source from app/core/domains.py (trusted, neutral, low)
LLM: credibility, relevance, a one-line reason and keep, for new sources only (batches of 15).
Rule: a source with keep false is dropped, unless that would leave a sub-question with no source;
then its best source stays.
Writes ranked_sources (every source, with keep) and ranked_findings: findings with final ids,
citing kept sources only (D14).
"""

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, plural, truncate
from app.core.config import SOURCES_PER_EVAL_CALL
from app.core.domains import Hint, domain_hint
from app.graph.state import ResearchState
from app.schemas.agents import Finding, RankedSource, Source, SourceEvalOutput, SourceScore
from app.tools.urls import domain, source_key, title_key

AGENT = "source_evaluator"
UNSCORED_REASON = "Not scored yet"
EVAL_SNIPPET_CHARS = 220

# Used when the model skips a source: the domain hint decides.
DEFAULT_SCORES: dict[Hint, tuple[float, float, bool]] = {
    "trusted": (0.8, 0.6, True),
    "neutral": (0.5, 0.5, True),
    "low": (0.3, 0.5, False),
}
# A low-trust domain (social posts, essay mills, hosted blogs) is never kept on the model's word:
# the gate-run judge found LinkedIn posts scored 0.5 and cited. The rescue step below can still
# keep one if it is the only source for a sub-question.
LOW_DOMAIN_MAX_CREDIBILITY = 0.4


def _number(source_id: str) -> int:
    return int(source_id[1:]) if source_id.startswith("S") and source_id[1:].isdigit() else 0


def assign_ids(
    existing: list[RankedSource], sources: list[Source]
) -> tuple[list[RankedSource], dict[str, str]]:
    """Return ranked sources (existing first, then new ones) and a map from any id to its S# id."""
    ranked = list(existing)
    # the same page under another URL, or the same paper from another site, is one source
    by_key = {source_key(s.url): s.id for s in existing}
    by_key |= {k: s.id for s in existing if (k := title_key(s.title))}
    id_map = {s.id: s.id for s in existing}
    next_n = max((_number(s.id) for s in existing), default=0) + 1
    for src in sources:
        keys = [source_key(src.url), title_key(src.title)]
        if known := next((by_key[k] for k in keys if k and k in by_key), None):
            id_map[src.id] = known
            continue
        new_id = f"S{next_n}"
        next_n += 1
        ranked.append(
            RankedSource(
                **src.model_dump(exclude={"id"}),
                id=new_id,
                credibility=0.5,
                relevance=0.5,
                reason=UNSCORED_REASON,
                keep=True,
            )
        )
        by_key |= {k: new_id for k in keys if k}
        id_map[src.id] = new_id
    return ranked, id_map


def remap_findings(findings: list[Finding], id_map: dict[str, str]) -> list[Finding]:
    out = []
    for f in findings:
        ids = list(dict.fromkeys(id_map[i] for i in f.source_ids if i in id_map))
        if ids:
            out.append(f.model_copy(update={"source_ids": ids}))
    return out


def sources_block(sources: list[RankedSource], hints: dict[str, Hint]) -> str:
    rows = []
    for s in sources:
        rows.append(
            f"[{s.id}] {s.title}\n  URL: {s.url} | domain: {domain(s.url)} | kind: {s.kind} | "
            f"year: {s.year or 'n.d.'} | domain_hint: {hints[s.id]}\n"
            f"  {truncate(s.snippet, EVAL_SNIPPET_CHARS)}"
        )
    return "\n".join(rows)


def apply_scores(
    ranked: list[RankedSource], scores: dict[str, SourceScore], hints: dict[str, Hint]
) -> tuple[list[RankedSource], list[str]]:
    """Copy LLM scores onto new sources; fall back to the domain hint for skipped ones."""
    out, skipped = [], []
    for s in ranked:
        if s.id not in hints:  # scored in an earlier round
            out.append(s)
            continue
        if (sc := scores.get(s.id)) is not None:
            update = {
                "credibility": sc.credibility,
                "relevance": sc.relevance,
                "reason": truncate(sc.reason, 160),
                "keep": sc.keep,
            }
            if hints[s.id] == "low" and (sc.keep or sc.credibility > LOW_DOMAIN_MAX_CREDIBILITY):
                update |= {
                    "credibility": min(sc.credibility, LOW_DOMAIN_MAX_CREDIBILITY),
                    "keep": False,
                    "reason": truncate(f"{sc.reason} Dropped: low-trust domain.", 160),
                }
        else:
            cred, rel, keep = DEFAULT_SCORES[hints[s.id]]
            update = {
                "credibility": cred,
                "relevance": rel,
                "reason": f"Not scored by the model; domain rated {hints[s.id]}",
                "keep": keep,
            }
            skipped.append(s.id)
        out.append(s.model_copy(update=update))
    return out, skipped


def keep_one_per_sub_question(
    ranked: list[RankedSource], findings: list[Finding]
) -> tuple[list[RankedSource], list[str]]:
    """If every source behind a sub-question was dropped, keep its best one."""
    by_id = {s.id: s for s in ranked}
    rescued: list[str] = []
    for sq_id in dict.fromkeys(f.sub_question_id for f in findings):
        ids = {i for f in findings if f.sub_question_id == sq_id for i in f.source_ids}
        candidates = [by_id[i] for i in ids if i in by_id]
        if not candidates or any(s.keep for s in candidates):
            continue
        best = max(candidates, key=lambda s: (s.credibility + s.relevance, -_number(s.id)))
        by_id[best.id] = best.model_copy(
            update={"keep": True, "reason": f"{best.reason} Kept as the best source for {sq_id}."}
        )
        rescued.append(best.id)
    return [by_id[s.id] for s in ranked], rescued


def kept_findings(findings: list[Finding], ranked: list[RankedSource]) -> list[Finding]:
    kept = {s.id for s in ranked if s.keep}
    out = []
    for f in findings:
        ids = [i for i in f.source_ids if i in kept]
        if ids:
            out.append(f.model_copy(update={"source_ids": ids}))
    return out


async def score_sources(
    span: AgentSpan, goal: str, new: list[RankedSource], hints: dict[str, Hint]
) -> dict[str, SourceScore]:
    scores: dict[str, SourceScore] = {}
    for start in range(0, len(new), SOURCES_PER_EVAL_CALL):
        batch = new[start : start + SOURCES_PER_EVAL_CALL]
        out = await span.llm(
            SourceEvalOutput, {"goal": goal, "sources": sources_block(batch, hints)}
        )
        wanted = {s.id for s in batch}
        scores.update({sc.id: sc for sc in out.scores if sc.id in wanted})
    return scores


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    raw = state.get("sources", [])
    existing = state.get("ranked_sources", [])
    async with AgentSpan(AGENT, config) as span:
        ranked, id_map = assign_ids(existing, raw)
        old_ids = {s.id for s in existing}
        new = [s for s in ranked if s.id not in old_ids]
        hints = {s.id: domain_hint(s.url) for s in new}

        scores = await score_sources(span, state["clarified_goal"].goal, new, hints) if new else {}
        ranked, skipped = apply_scores(ranked, scores, hints)
        if skipped:
            span.warn(f"Model skipped {plural(len(skipped), 'source')}; scored by domain")

        findings = remap_findings(state.get("findings", []), id_map)
        ranked, rescued = keep_one_per_sub_question(ranked, findings)
        if rescued:
            span.log(f"Kept {', '.join(rescued)} so no sub-question is left without a source")
        for s in ranked:
            if s.id not in old_ids or s.id in rescued:
                span.event(
                    "source_ranked",
                    id=s.id,
                    url=s.url,  # links this S# to the source_found card (whose id is tmp-...)
                    title=s.title,
                    credibility=s.credibility,
                    relevance=s.relevance,
                    keep=s.keep,
                    reason=s.reason,
                )
        kept = sum(s.keep for s in ranked)
        span.log(f"Kept {kept} of {len(ranked)} unique sources ({len(raw)} results in total)")
    return {
        "ranked_sources": ranked,
        "ranked_findings": kept_findings(findings, ranked),
        **span.bookkeeping(),
    }
