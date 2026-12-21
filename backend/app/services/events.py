"""emit(): push a custom event from inside a graph node through LangGraph's stream writer.

The CLI prints these events live. In Phase 3 the graph runner stores them and relays them over
SSE (event shapes in docs/08-api-and-data.md). Outside a graph run, emit() does nothing.
Events emitted while an agent runs carry its "agent" and "instance" fields, even when a shared
service (the LLM limiter, paper search) emits them.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from langgraph.config import get_stream_writer

# The agent (and instance) whose node is running. Each node, and each parallel Send, runs in
# its own asyncio task with a copy of the context, so parallel researchers never mix this up.
_agent: ContextVar[dict[str, Any] | None] = ContextVar("inquira_agent", default=None)


@contextmanager
def agent_context(ids: dict[str, Any]) -> Iterator[None]:
    token = _agent.set(ids)
    try:
        yield
    finally:
        _agent.reset(token)


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def emit(event_type: str, **data: Any) -> None:
    try:
        writer = get_stream_writer()
    except (RuntimeError, KeyError):
        return
    writer({"type": event_type, "ts": now_iso(), **(_agent.get() or {}), **data})
