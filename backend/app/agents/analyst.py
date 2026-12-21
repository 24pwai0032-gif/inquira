"""6. Analyst: themes, key claims, contradictions and gaps, plus the research-more request.

Reads ranked_findings (kept sources only), ranked_sources, plan and research_round.
Code after the LLM:
- key claims may cite kept sources only; claims left with no source are dropped
- follow-up questions are renumbered F1..F3 and only kept while the round cap allows
Writes analysis and research_round (rounds of research done so far, 1-based).
"""

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, clean_model, get_deps, plural, truncate
from app.core.config import ANALYST_MAX_FINDINGS
from app.graph.state import ResearchState
from app.schemas.agents import Analysis, Finding, RankedSource, SubQuestion

AGENT = "analyst"
MAX_FOLLOW_UPS = 3
CLAIM_CHARS = 300


def pick_findings(findings: list[Finding], sources: dict[str, RankedSource]) -> list[Finding]:
    """At most ANALYST_MAX_FINDINGS, preferring claims backed by credible sources."""
    if len(findings) <= ANALYST_MAX_FINDINGS:
        return findings

    def strength(f: Finding) -> float:
        return max((sources[i].credibility for i in f.source_ids if i in sources), default=0)

    best = sorted(findings, key=strength, reverse=True)[:ANALYST_MAX_FINDINGS]
    keep = {id(f) for f in best}
    return [f for f in findings if id(f) in keep]


def findings_block(findings: list[Finding]) -> str:
    return "\n".join(
        f"- [{f.sub_question_id}] {truncate(f.claim, CLAIM_CHARS)} ({', '.join(f.source_ids)})"
        for f in findings
    )


def tidy_analysis(
    out: Analysis, kept_ids: set[str], research_round: int, max_rounds: int
) -> tuple[Analysis, int]:
    claims = []
    for c in out.key_claims:
        ids = list(dict.fromkeys(i for i in c.source_ids if i in kept_ids))
        if ids:
            claims.append(c.model_copy(update={"source_ids": ids}))
    follow_ups = [
        SubQuestion(
            id=f"F{n}", text=q.text, search_queries=q.search_queries, needs_papers=q.needs_papers
        )
        for n, q in enumerate(out.follow_up_questions[:MAX_FOLLOW_UPS], start=1)
    ]
    more = out.needs_more_research and bool(follow_ups) and research_round < max_rounds
    tidy = out.model_copy(
        update={
            "key_claims": claims,
            "follow_up_questions": follow_ups if more else [],
            "needs_more_research": more,
        }
    )
    return tidy, len(out.key_claims) - len(claims)


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    plan = state["plan"]
    settings = get_deps(config).settings
    research_round = state.get("research_round", 0) + 1
    sources = {s.id: s for s in state.get("ranked_sources", []) if s.keep}
    findings = pick_findings(state.get("ranked_findings", []), sources)
    async with AgentSpan(AGENT, config) as span:
        if not findings:
            span.warn("Research found nothing usable, so there are no claims to analyse")
            empty = Analysis(
                themes=[],
                key_claims=[],
                contradictions=[],
                gaps=[q.text for q in plan.sub_questions],
                needs_more_research=False,
            )
            return {"analysis": empty, "research_round": research_round, **span.bookkeeping()}
        if len(findings) < len(state.get("ranked_findings", [])):
            strongest = plural(len(findings), "finding")
            span.log(f"Reading the {strongest} backed by the strongest sources")
        out = await span.llm(
            Analysis,
            {
                "brief": plan.brief,
                "sub_questions": "\n".join(f"- {q.id}: {q.text}" for q in plan.sub_questions),
                "outline": "\n".join(f"- {s.title}: {s.purpose}" for s in plan.outline),
                "findings": findings_block(findings),
                "sources": "\n".join(
                    f"- {s.id}: {truncate(s.title, 100)} (credibility {s.credibility:.1f})"
                    for s in sources.values()
                ),
                "research_round": research_round,
                "max_rounds": settings.max_research_rounds,
            },
        )
        analysis, dropped = tidy_analysis(
            clean_model(out), set(sources), research_round, settings.max_research_rounds
        )
        if dropped:
            span.warn(f"Dropped {plural(dropped, 'key claim')} that cited no kept source")
        if not analysis.key_claims and findings:
            span.warn("No usable key claims came back; passing all findings on")
            analysis = analysis.model_copy(update={"key_claims": findings})
        span.log(
            f"{plural(len(analysis.themes), 'theme')}, "
            f"{plural(len(analysis.key_claims), 'key claim')}, "
            f"{plural(len(analysis.contradictions), 'contradiction')}, "
            f"{plural(len(analysis.gaps), 'gap')}"
        )
        if analysis.needs_more_research:
            wanted = plural(len(analysis.follow_up_questions), "follow-up question")
            span.log(f"Wants {wanted} researched")
    return {"analysis": analysis, "research_round": research_round, **span.bookkeeping()}
