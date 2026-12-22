"""Run the graph for the API (docs/03-architecture.md, "Live event streaming").

- start(): creates the run row, emits run_started and drives the graph in a background task
- every custom event is stamped (run_id, seq), stored in agent_event and put on each listener queue
- when the graph pauses at an interrupt, the run waits as awaiting_answers or awaiting_plan;
  resume() continues it from the SQLite checkpoint with Command(resume=...)
- when it finishes, sources, claims and the report are saved and run_done is emitted
- follow() is what the SSE endpoint reads: stored events first, then live ones, deduped by seq
"""

import asyncio
import contextlib
import logging
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command

from app.agents.base import AgentError
from app.core.config import Settings
from app.db.models import Run, utcnow
from app.db.store import PAUSED, TERMINAL, RunStore
from app.graph.builder import build_graph
from app.services.container import Deps
from app.services.events import now_iso
from app.services.llm import LLMError

log = logging.getLogger(__name__)
END_EVENTS = {"run_done", "run_error"}
RESEARCH_AGENTS = [
    "clarifier",
    "planner",
    "web_researcher",
    "paper_researcher",
    "source_evaluator",
    "analyst",
    "fact_checker",
]
STATUS_BY_AGENT = {
    **dict.fromkeys(RESEARCH_AGENTS, "running"),
    "writer": "writing",
    "citation": "writing",
    "reviewer": "reviewing",
}
RESUME_WAIT_S = 5.0
PAUSE_STATUS = {"clarify": "awaiting_answers", "plan_review": "awaiting_plan"}


class RunConflict(Exception):
    """The run is not in a state that allows this action."""


def new_run_id() -> str:
    return "r_" + uuid.uuid4().hex[:12]


def friendly_error(exc: BaseException) -> str:
    if isinstance(exc, AgentError | LLMError):
        return str(exc)
    return f"Unexpected error ({type(exc).__name__}). The details are in the server log."


class RunManager:
    def __init__(
        self, deps: Deps, store: RunStore, checkpointer: BaseCheckpointSaver, settings: Settings
    ) -> None:
        self.deps = deps
        self.store = store
        self.settings = settings
        self.graph = build_graph(checkpointer=checkpointer)
        self.tasks: dict[str, asyncio.Task] = {}
        self.listeners: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._seq: dict[str, int] = {}
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._resume_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def config(self, run_id: str) -> dict[str, Any]:
        return {
            "configurable": {"thread_id": run_id, "deps": self.deps},
            "max_concurrency": self.settings.max_parallel_agents,
            "recursion_limit": 80,
        }

    # ------------------------------------------------------------------ events

    async def publish(self, run_id: str, event: dict[str, Any]) -> int:
        async with self._locks[run_id]:
            if run_id not in self._seq:
                self._seq[run_id] = await self.store.last_seq(run_id)
            self._seq[run_id] += 1
            seq = self._seq[run_id]
            stamped = {**event, "run_id": run_id, "ts": event.get("ts") or now_iso()}
            await self.store.add_event(run_id, seq, stamped)
            for queue in list(self.listeners[run_id]):
                queue.put_nowait((seq, stamped))
            return seq

    async def follow(self, run_id: str, after: int = 0) -> AsyncIterator[tuple[int, dict]]:
        queue: asyncio.Queue = asyncio.Queue()
        self.listeners[run_id].add(queue)  # listen first, then read stored events: no gaps
        try:
            last = after
            for row in await self.store.events_after(run_id, after):
                yield row.seq, row.data
                last = row.seq
                if row.type in END_EVENTS:
                    return
            run = await self.store.get_run(run_id)
            if run is None or (run.status in TERMINAL and run_id not in self.tasks):
                # it may have ended while the stored events were read: every event is stored
                # by now, so send what came after them (run_done included)
                for row in await self.store.events_after(run_id, last):
                    yield row.seq, row.data
                    if row.type in END_EVENTS:
                        return
                return
            while True:
                seq, event = await queue.get()
                if seq <= last:
                    continue
                yield seq, event
                last = seq
                if event["type"] in END_EVENTS:
                    return
        finally:
            self.listeners[run_id].discard(queue)

    # ------------------------------------------------------------------ lifecycle

    async def start(
        self,
        *,
        question: str,
        depth: str,
        audience: str,
        citation_style: str,
        estimated_llm_calls: int,
        auto_approve: bool = False,
    ) -> Run:
        run = await self.store.create_run(
            Run(
                id=new_run_id(),
                question=question,
                depth=depth,
                audience=audience,
                citation_style=citation_style,
            )
        )
        await self.publish(
            run.id,
            {
                "type": "run_started",
                "question": question,
                "depth": depth,
                "estimated_llm_calls": estimated_llm_calls,
            },
        )
        state = {
            "run_id": run.id,
            "question": question,
            "depth": depth,
            "audience": audience,
            "citation_style": citation_style,
            "auto_approve": auto_approve,
        }
        self._launch(run.id, state)
        return run

    async def resume(self, run_id: str, expected: str, payload: Any) -> None:
        async with self._resume_locks[run_id]:  # two clicks on "Approve" resume once
            run = await self.store.get_run(run_id)
            if run is None:
                raise KeyError(run_id)
            if run.status != expected:
                raise RunConflict(f"The run is {run.status}, not {expected}.")
            task = self.tasks.get(run_id)
            if task is not None:  # the pause was saved, the task is returning: let it finish
                await asyncio.wait_for(asyncio.shield(task), timeout=RESUME_WAIT_S)
            await self.store.update_run(run_id, status="running")
            self._launch(run_id, Command(resume=payload))

    async def cancel(self, run_id: str) -> Run:
        run = await self.store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        if run.status in TERMINAL:
            raise RunConflict(f"The run is already {run.status}.")
        task = self.tasks.get(run_id)
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        else:  # paused: nothing is running, just close it
            await self._cancelled(run_id)
        updated = await self.store.get_run(run_id)
        assert updated is not None
        return updated

    async def pending(self, run_id: str) -> tuple[dict | None, dict[str, Any]]:
        """The interrupt the run waits on (if any) and the current graph state."""
        snapshot = await self.graph.aget_state(self.config(run_id))
        pending = snapshot.interrupts[0].value if snapshot.interrupts else None
        return pending, snapshot.values

    async def shutdown(self) -> None:
        for task in list(self.tasks.values()):
            task.cancel()
        for task in list(self.tasks.values()):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    # ------------------------------------------------------------------ the background task

    def _launch(self, run_id: str, payload: Any) -> None:
        task = asyncio.create_task(self._drive(run_id, payload), name=f"run-{run_id}")
        self.tasks[run_id] = task

        def _done(t: asyncio.Task) -> None:
            if self.tasks.get(run_id) is t:
                del self.tasks[run_id]

        task.add_done_callback(_done)

    async def _cancelled(self, run_id: str) -> None:
        await self.store.update_run(
            run_id, status="cancelled", finished_at=utcnow(), error="Cancelled"
        )
        await self.publish(
            run_id,
            {
                "type": "run_error",
                "message": "The run was cancelled.",
                "agent": None,
                "cancelled": True,
            },
        )

    async def _drive(self, run_id: str, payload: Any) -> None:
        config = self.config(run_id)
        started = time.perf_counter()
        status = "running"
        try:
            async for event in self.graph.astream(payload, config, stream_mode="custom"):
                await self.publish(run_id, event)
                if event.get("type") == "agent_started":
                    new = STATUS_BY_AGENT.get(event.get("agent", ""), status)
                    if new != status:
                        status = new
                        await self.store.update_run(run_id, status=status)

            snapshot = await self.graph.aget_state(config)
            values = snapshot.values
            run = await self.store.get_run(run_id)
            counters = {
                "total_tokens": values.get("tokens_used", 0),
                "llm_calls": values.get("llm_calls", 0),
                "duration_s": round(
                    (run.duration_s if run else 0) + time.perf_counter() - started, 1
                ),
            }
            if snapshot.interrupts:
                kind = snapshot.interrupts[0].value.get("type", "clarify")
                await self.store.update_run(run_id, status=PAUSE_STATUS[kind], **counters)
                return

            report_id = await self.store.save_result(run_id, values)
            await self.store.update_run(
                run_id, status="done", report_id=report_id, finished_at=utcnow(), **counters
            )
            await self.publish(run_id, {"type": "run_done", "report_id": report_id, **counters})
        except asyncio.CancelledError:
            await self._cancelled(run_id)
            raise
        except Exception as exc:  # the run fails clearly; the server keeps going
            agent = exc.agent if isinstance(exc, AgentError) else None
            message = friendly_error(exc)
            log.exception("run %s failed", run_id)
            await self.store.update_run(
                run_id, status="failed", error=message, finished_at=utcnow()
            )
            await self.publish(run_id, {"type": "run_error", "message": message, "agent": agent})


__all__ = ["PAUSED", "RunConflict", "RunManager", "new_run_id"]
