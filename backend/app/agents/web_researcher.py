"""3. Web Researcher: runs once per sub-question, in parallel (Send fan-out).

Code first: run every search query (Tavily, DuckDuckGo fallback), dedupe URLs, keep the top
results with trimmed snippets; on deep runs, extract page text for the top 2.
LLM: read the results and return findings tied to the source ids it was given.
Writes findings and sources (temporary tmp-... ids; the Source Evaluator assigns S#).
"""

import asyncio
import re

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, get_deps, plural, truncate
from app.core.config import RESULTS_PER_SUB_QUESTION, SNIPPET_CHARS
from app.graph.state import WebResearchTask
from app.schemas.agents import Finding, ResearcherOutput, Source
from app.tools.types import RawResult
from app.tools.urls import domain, normalize_url, temp_source_id

AGENT = "web_researcher"
EXTRACT_TOP_N = 2


def dedupe(results: list[RawResult], limit: int) -> list[RawResult]:
    seen: set[str] = set()
    unique: list[RawResult] = []
    for r in results:
        key = normalize_url(r.url)
        if key in seen or not r.content.strip():
            continue
        seen.add(key)
        unique.append(r)
    return unique[:limit]


FILE_TAG = re.compile(r"^\[(?:PDF|HTML|DOC|DOCX|PPT)\]\s*", re.I)


def clean_title(title: str) -> str:
    """Search engines prefix some titles with a file tag: '[PDF] Effectiveness of ...'."""
    return FILE_TAG.sub("", title).strip() or title


def to_sources(results: list[RawResult], texts: dict[str, str] | None = None) -> list[Source]:
    texts = texts or {}
    return [
        Source(
            id=temp_source_id(r.url),
            url=r.url,
            title=truncate(clean_title(r.title), 200),
            kind="web",
            publisher=domain(r.url),
            snippet=truncate(texts.get(r.url) or r.content, SNIPPET_CHARS),
        )
        for r in results
    ]


def results_block(sources: list[Source]) -> str:
    return "\n\n".join(f"[{s.id}] {s.title}\nURL: {s.url}\n{s.snippet}" for s in sources)


def keep_valid(findings: list[Finding], sub_question_id: str, valid_ids: set[str]) -> list[Finding]:
    kept = []
    for f in findings:
        ids = list(dict.fromkeys(i for i in f.source_ids if i in valid_ids))
        if ids:
            kept.append(
                f.model_copy(update={"sub_question_id": sub_question_id, "source_ids": ids})
            )
    return kept


async def run(task: WebResearchTask, config: RunnableConfig) -> dict:
    sq = task["sub_question"]
    depth = task["depth"]
    deps = get_deps(config)
    async with AgentSpan(AGENT, config, instance=sq.id) as span:
        batches = await asyncio.gather(*(deps.search.search(q, depth) for q in sq.search_queries))
        top = dedupe([r for batch in batches for r in batch], RESULTS_PER_SUB_QUESTION)
        texts = (
            await deps.search.extract([r.url for r in top[:EXTRACT_TOP_N]])
            if depth == "deep"
            else {}
        )
        sources = to_sources(top, texts)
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
        span.log(f"Found {plural(len(sources), 'source')} on {truncate(sq.text, 80)}")
        if not sources:
            span.warn(f"No search results for {sq.id}")
            return {"findings": [], "sources": [], **span.bookkeeping()}

        out = await span.llm(
            ResearcherOutput,
            {
                "sub_question_id": sq.id,
                "sub_question": sq.text,
                "results": results_block(sources),
            },
        )
        findings = keep_valid(out.findings, sq.id, {s.id for s in sources})
        if dropped := len(out.findings) - len(findings):
            span.warn(f"Dropped {dropped} findings that cited ids not in the results")
        span.log(f"Pulled {plural(len(findings), 'finding')} for {sq.id}")
    return {"findings": findings, "sources": sources, **span.bookkeeping()}
