"""Publish: plain code, no LLM. Phase 2 reports what is ready; Phase 3 saves the report to the
database and makes the PDF and DOCX exports."""

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan
from app.agents.citation import marker_ids
from app.graph.state import ResearchState

AGENT = "publish"


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    report = state["report"]
    async with AgentSpan(AGENT, config) as span:
        texts = [report.summary, *(s.markdown for s in report.sections)]
        citations = sum(len(marker_ids(t)) for t in texts)
        span.log(
            f"Report ready: {len(report.sections)} sections, {citations} citations, "
            f"{len(report.references)} references"
        )
    return span.bookkeeping()
