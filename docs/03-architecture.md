# 03. Architecture

## System overview

```
Browser (Next.js)
   │  REST: start run, answer questions, approve plan, export
   │  SSE:  live agent events
   ▼
FastAPI (backend/app/api)
   │  starts the graph as a background task per run
   │  relays graph stream events to SSE and stores them in SQLite
   ▼
LangGraph StateGraph (backend/app/graph)
   │  10 agents + Supervisor routing, checkpointed in SQLite
   ▼
Services: Groq LLM (rate limited, cached) · Tavily / DuckDuckGo · arXiv · Semantic Scholar · Export
```

## Agent workflow

```mermaid
flowchart TD
    Q([Your question]) --> C[1. Clarifier]
    C -->|interrupt: user answers| P[2. Planner]
    P -->|interrupt: user approves plan| FAN{{fan-out per sub-question}}
    FAN --> W1[3. Web Researcher #1]
    FAN --> W2[3. Web Researcher #2]
    FAN --> WN[3. Web Researcher #N]
    FAN --> PR[4. Paper Researcher]
    W1 --> SE[5. Source Evaluator]
    W2 --> SE
    WN --> SE
    PR --> SE
    SE --> AN[6. Analyst]
    AN --> S1{Supervisor: gaps left?}
    S1 -->|yes, round < 2| FAN
    S1 -->|no| FC[7. Fact-Checker]
    FC --> WR[8. Writer]
    WR --> CI[9. Citation Agent]
    CI --> RV[10. Reviewer]
    RV --> S2{Supervisor: score >= 0.75?}
    S2 -->|no, revision < 2| WR
    S2 -->|yes or cap reached| PUB([Publish: MD, PDF, DOCX])
```

Dashed human steps: the run **pauses twice** with LangGraph `interrupt()`, once for clarifying answers and once for plan approval. The frontend resumes it through the API.

## Graph state

`backend/app/graph/state.py`

```python
from typing import Annotated, Literal, TypedDict
import operator
from app.schemas.agents import (
    ClarifiedGoal, ResearchPlan, Finding, Source, RankedSource,
    Analysis, VerifiedClaim, DraftSection, CitedReport, Review,
)

class ResearchState(TypedDict, total=False):
    # input
    run_id: str
    question: str
    depth: Literal["quick", "standard", "deep"]
    audience: str
    citation_style: Literal["apa", "ieee"]

    # 1. Clarifier
    clarifying_questions: list[str]
    user_answers: dict[str, str]
    clarified_goal: ClarifiedGoal

    # 2. Planner
    plan: ResearchPlan            # brief, sub_questions, outline

    # 3-4. Researchers (parallel, so these lists use add reducers)
    findings: Annotated[list[Finding], operator.add]
    sources: Annotated[list[Source], operator.add]

    # 5. Source Evaluator
    ranked_sources: list[RankedSource]

    # 6. Analyst
    analysis: Analysis            # themes, contradictions, gaps, follow_up_questions
    research_round: int

    # 7. Fact-Checker
    verified_claims: list[VerifiedClaim]

    # 8. Writer
    draft_sections: list[DraftSection]
    revision: int

    # 9. Citation Agent
    report: CitedReport

    # 10. Reviewer
    review: Review

    # bookkeeping
    tokens_used: Annotated[int, operator.add]
    llm_calls: Annotated[int, operator.add]
    warnings: Annotated[list[str], operator.add]
```

Rules:
- Each agent returns **only** the keys it owns (see `04-agents.md`).
- `findings`, `sources`, `tokens_used`, `llm_calls`, `warnings` use add reducers because parallel nodes write them at the same time.
- Source IDs are assigned centrally (`S1`, `S2`, ...) by the Source Evaluator after dedupe, so they are stable for the Writer and Citation Agent. Researchers use temporary IDs (`tmp-<hash of url>`).

## Graph construction

`backend/app/graph/builder.py` (shape, adjust to installed LangGraph version)

```python
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

g = StateGraph(ResearchState)
g.add_node("clarifier", clarifier.run)
g.add_node("planner", planner.run)
g.add_node("web_researcher", web_researcher.run)       # receives one sub-question via Send
g.add_node("paper_researcher", paper_researcher.run)
g.add_node("source_evaluator", source_evaluator.run)
g.add_node("analyst", analyst.run)
g.add_node("fact_checker", fact_checker.run)
g.add_node("writer", writer.run)
g.add_node("citation", citation.run)
g.add_node("reviewer", reviewer.run)
g.add_node("publish", publish.run)                     # plain code, no LLM

g.add_edge(START, "clarifier")
g.add_edge("clarifier", "planner")
g.add_conditional_edges("planner", routing.fan_out_research)   # returns list[Send]
g.add_edge("web_researcher", "source_evaluator")
g.add_edge("paper_researcher", "source_evaluator")
g.add_edge("source_evaluator", "analyst")
g.add_conditional_edges("analyst", routing.after_analysis)      # Send list or "fact_checker"
g.add_edge("fact_checker", "writer")
g.add_edge("writer", "citation")
g.add_edge("citation", "reviewer")
g.add_conditional_edges("reviewer", routing.after_review)       # "writer" or "publish"
g.add_edge("publish", END)

graph = g.compile(checkpointer=sqlite_checkpointer)
```

- `routing.fan_out_research(state)` returns `[Send("web_researcher", {"sub_question": q, ...}) for q in sub_questions] + [Send("paper_researcher", {...})]`. In round 2 it uses `analysis.follow_up_questions` instead.
- Parallel fan-out is limited by `MAX_PARALLEL_AGENTS` (pass `max_concurrency` in the run config) so we stay inside Groq's requests-per-minute limit.
- The Supervisor is `routing.py` plus `agents/supervisor.py`. Routing is deterministic code (round counters, score thresholds, budget). The Supervisor LLM is only called when the Analyst's gap list is ambiguous, to decide if the gaps are worth another round. This keeps calls low.

## Human-in-the-loop

- Clarifier calls `interrupt({"type": "clarify", "questions": [...]})`.
- Planner calls `interrupt({"type": "plan_review", "plan": {...}})`.
- API resumes with `graph.ainvoke(Command(resume=payload), config={"configurable": {"thread_id": run_id}})`.
- Thread ID = run ID. The SQLite checkpointer keeps the paused state, so a page refresh or server restart does not lose the run.
- Quick depth skips the Clarifier interrupt if the question is already specific (Clarifier returns `needs_clarification: false`).

## Live event streaming

1. `POST /api/runs` creates the run and starts `graph.astream(..., stream_mode=["updates", "custom"])` in a background task.
2. Inside agents, `services/events.py` exposes `emit(type, **data)` which uses LangGraph's `get_stream_writer()` to push custom events (agent_started, source_found, agent_log, ...).
3. The background task reads the stream, saves each event to the `agent_event` table, and puts it on an in-memory `asyncio.Queue` per run.
4. `GET /api/runs/{id}/stream` is an SSE endpoint (`sse-starlette`) that first replays stored events for the run, then follows the queue. Reconnects use `Last-Event-ID`.
5. Replay mode serves a stored run's events with their original timing, with no API calls.

Event shapes: `08-api-and-data.md`.

## Citations end to end

1. Researchers store each source with URL, title, snippet and the note text they took from it.
2. Source Evaluator dedupes by URL and assigns final IDs `S1..Sn`.
3. Analyst and Fact-Checker refer to sources only by these IDs.
4. Writer writes markers like `[S3]` or `[S3, S7]` after claims.
5. Citation Agent checks every marker exists, adds markers to uncited claims where a verified claim supports them, removes or flags any claim it cannot support, and builds the reference list in APA or IEEE.
6. Frontend renders `[S3]` as a numbered superscript with a hover card (title, domain, snippet, link).
