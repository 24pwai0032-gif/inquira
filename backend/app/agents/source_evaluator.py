"""5. Source Evaluator.

Code first: dedupe sources by normalised URL, assign final ids S1..Sn, rewrite finding ids.
- ids are stable across research rounds: existing S# ids are kept, new sources are numbered
  after the highest one (D16)
- findings are written to ranked_findings, because `findings` has an add reducer (D14)

Phase 2 adds the domain rules (app/core/domains.py) and the LLM credibility and relevance scores.
Until then every source is kept with neutral scores.
"""

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan
from app.graph.state import ResearchState
from app.schemas.agents import Finding, RankedSource, Source
from app.tools.urls import normalize_url

AGENT = "source_evaluator"
UNSCORED_REASON = "Not scored yet"


def _number(source_id: str) -> int:
    return int(source_id[1:]) if source_id.startswith("S") and source_id[1:].isdigit() else 0


def assign_ids(
    existing: list[RankedSource], sources: list[Source]
) -> tuple[list[RankedSource], dict[str, str]]:
    """Return ranked sources (existing first, then new ones) and a map from any id to its S# id."""
    ranked = list(existing)
    by_url = {normalize_url(s.url): s.id for s in existing}
    id_map = {s.id: s.id for s in existing}
    next_n = max((_number(s.id) for s in existing), default=0) + 1
    for src in sources:
        key = normalize_url(src.url)
        if key in by_url:
            id_map[src.id] = by_url[key]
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
        by_url[key] = new_id
        id_map[src.id] = new_id
    return ranked, id_map


def remap_findings(findings: list[Finding], id_map: dict[str, str]) -> list[Finding]:
    out = []
    for f in findings:
        ids = list(dict.fromkeys(id_map[i] for i in f.source_ids if i in id_map))
        if ids:
            out.append(f.model_copy(update={"source_ids": ids}))
    return out


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    raw = state.get("sources", [])
    async with AgentSpan(AGENT, config) as span:
        ranked, id_map = assign_ids(state.get("ranked_sources", []), raw)
        findings = remap_findings(state.get("findings", []), id_map)
        for s in ranked:
            span.event("source_ranked", id=s.id, credibility=s.credibility, keep=s.keep)
        span.log(f"Kept {len(ranked)} unique sources out of {len(raw)} results")
    return {"ranked_sources": ranked, "ranked_findings": findings, **span.bookkeeping()}
