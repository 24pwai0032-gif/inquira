"""4. Paper Researcher: academic papers for the sub-questions that need them.

Code first: search arXiv and Semantic Scholar with each sub-question's broad query, rank by
search position and citation count, keep the top 3 papers per sub-question (no repeats).
LLM: one call over all abstracts, returning findings tied to the paper source ids.
Writes findings and sources (kind "paper", temporary tmp-... ids).
"""

import asyncio
import math
import re

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, get_deps, plural, truncate
from app.core.config import PAPERS_PER_SUB_QUESTION, SNIPPET_CHARS
from app.graph.state import PaperResearchTask
from app.schemas.agents import Finding, ResearcherOutput, Source, SubQuestion
from app.tools.types import Paper
from app.tools.urls import temp_source_id

AGENT = "paper_researcher"
PROVIDER_NAMES = {"arxiv": "arXiv", "semantic_scholar": "Semantic Scholar"}


def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", title.lower())


def rank_papers(papers: list[Paper]) -> list[Paper]:
    """Search position (per provider) first, citation count as a bonus."""
    position: dict[str, int] = {}
    scored = []
    for p in papers:
        rank = position.get(p.provider, 0)
        position[p.provider] = rank + 1
        score = 1 / (1 + rank) + 0.1 * math.log10(1 + (p.citations or 0))
        scored.append((score, p))
    return [p for _, p in sorted(scored, key=lambda sp: sp[0], reverse=True)]


def pick_papers(
    per_sub: list[tuple[SubQuestion, list[Paper]]], limit: int = PAPERS_PER_SUB_QUESTION
) -> list[Paper]:
    seen: set[str] = set()
    chosen: list[Paper] = []
    for _, papers in per_sub:
        taken = 0
        for p in rank_papers(papers):
            key = title_key(p.title)
            if key in seen or taken >= limit:
                continue
            seen.add(key)
            chosen.append(p)
            taken += 1
    return chosen


def to_source(p: Paper) -> Source:
    return Source(
        id=temp_source_id(p.url),
        url=p.url,
        title=truncate(p.title, 200),
        kind="paper",
        authors=p.authors[:10],
        year=p.year,
        publisher=p.venue or PROVIDER_NAMES[p.provider],
        snippet=truncate(p.abstract, SNIPPET_CHARS),
    )


def papers_block(sources: list[Source]) -> str:
    rows = []
    for s in sources:
        authors = ", ".join(s.authors[:3]) + (" et al." if len(s.authors) > 3 else "")
        rows.append(
            f"[{s.id}] {s.title} ({authors or 'unknown authors'}, {s.year or 'n.d.'})\n{s.snippet}"
        )
    return "\n\n".join(rows)


def keep_valid(findings: list[Finding], sub_ids: set[str], valid_ids: set[str]) -> list[Finding]:
    kept = []
    for f in findings:
        ids = list(dict.fromkeys(i for i in f.source_ids if i in valid_ids))
        if ids and f.sub_question_id in sub_ids:
            kept.append(f.model_copy(update={"source_ids": ids}))
    return kept


async def run(task: PaperResearchTask, config: RunnableConfig) -> dict:
    subs = task["sub_questions"]
    deps = get_deps(config)
    async with AgentSpan(AGENT, config) as span:
        results = await asyncio.gather(*(deps.papers.search(sq.search_queries[0]) for sq in subs))
        sources = [to_source(p) for p in pick_papers(list(zip(subs, results, strict=True)))]
        for s in sources:
            span.event(
                "source_found",
                source={
                    "id": s.id,
                    "title": s.title,
                    "url": s.url,
                    "kind": s.kind,
                    "domain": s.publisher,
                },
            )
        span.log(f"Found {plural(len(sources), 'paper')} for {plural(len(subs), 'sub-question')}")
        if not sources:
            span.warn("No papers found")
            return {"findings": [], "sources": [], **span.bookkeeping()}

        out = await span.llm(
            ResearcherOutput,
            {
                "sub_questions": "\n".join(f"- {sq.id}: {sq.text}" for sq in subs),
                "papers": papers_block(sources),
            },
        )
        findings = keep_valid(out.findings, {sq.id for sq in subs}, {s.id for s in sources})
        if dropped := len(out.findings) - len(findings):
            span.warn(f"Dropped {dropped} findings with unknown paper or sub-question ids")
        pulled = plural(len(findings), "finding")
        span.log(f"Pulled {pulled} from {plural(len(sources), 'abstract')}")
    return {"findings": findings, "sources": sources, **span.bookkeeping()}
