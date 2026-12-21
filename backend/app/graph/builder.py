"""Build and compile the research graph (docs/03-architecture.md, docs/diagrams/03-agent-graph).

clarifier -> [clarify_wait -> clarifier] -> planner -> plan_review
  -> web_researcher x N + paper_researcher (Send) -> source_evaluator -> analyst
  -> supervisor_research -> (research more: fan out again) | fact_checker
  -> writer -> citation -> reviewer -> supervisor_review -> (revise: writer) | publish -> END

Human pauses are separate nodes (D15). Checkpoints go to SQLite; the serializer only revives our
own schema classes plus LangGraph's safe built-in types.
"""

import inspect
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

import app.schemas.agents as agent_schemas
from app.agents import (
    analyst,
    citation,
    clarifier,
    fact_checker,
    paper_researcher,
    planner,
    publish,
    reviewer,
    source_evaluator,
    supervisor,
    web_researcher,
    writer,
)
from app.graph import routing
from app.graph.state import ResearchState

SCHEMA_TYPES = [
    obj
    for obj in vars(agent_schemas).values()
    if inspect.isclass(obj)
    and issubclass(obj, BaseModel)
    and obj.__module__ == agent_schemas.__name__
]
RESEARCH = ["web_researcher", "paper_researcher"]


def make_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=SCHEMA_TYPES)


@asynccontextmanager
async def sqlite_checkpointer(path: Path) -> AsyncIterator[AsyncSqliteSaver]:
    path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(path)) as conn:
        saver = AsyncSqliteSaver(conn, serde=make_serializer())
        await saver.setup()
        yield saver


def build_graph(*, checkpointer: BaseCheckpointSaver | None = None):
    g = StateGraph(ResearchState)
    g.add_node("clarifier", clarifier.run)
    g.add_node("clarify_wait", clarifier.wait_for_answers)
    g.add_node("planner", planner.run)
    g.add_node("plan_review", planner.review_plan)
    g.add_node("web_researcher", web_researcher.run)
    g.add_node("paper_researcher", paper_researcher.run)
    g.add_node("source_evaluator", source_evaluator.run)
    g.add_node("analyst", analyst.run)
    g.add_node("supervisor_research", supervisor.after_analysis)
    g.add_node("fact_checker", fact_checker.run)
    g.add_node("writer", writer.run)
    g.add_node("citation", citation.run)
    g.add_node("reviewer", reviewer.run)
    g.add_node("supervisor_review", supervisor.after_review)
    g.add_node("publish", publish.run)

    g.add_edge(START, "clarifier")
    g.add_conditional_edges("clarifier", routing.after_clarifier, ["clarify_wait", "planner"])
    g.add_edge("clarify_wait", "clarifier")
    g.add_edge("planner", "plan_review")
    g.add_conditional_edges("plan_review", routing.fan_out_research, RESEARCH)
    g.add_edge("web_researcher", "source_evaluator")
    g.add_edge("paper_researcher", "source_evaluator")
    g.add_edge("source_evaluator", "analyst")
    g.add_edge("analyst", "supervisor_research")
    g.add_conditional_edges(
        "supervisor_research", routing.after_analysis, [*RESEARCH, "fact_checker"]
    )
    g.add_edge("fact_checker", "writer")
    g.add_edge("writer", "citation")
    g.add_edge("citation", "reviewer")
    g.add_edge("reviewer", "supervisor_review")
    g.add_conditional_edges("supervisor_review", routing.after_review, ["writer", "publish"])
    g.add_edge("publish", END)
    return g.compile(checkpointer=checkpointer)
