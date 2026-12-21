"""emit(): push a custom event from inside a graph node through LangGraph's stream writer.

The CLI prints these events live. In Phase 3 the graph runner stores them and relays them over
SSE (event shapes in docs/08-api-and-data.md). Outside a graph run, emit() does nothing.
"""

from datetime import UTC, datetime
from typing import Any

from langgraph.config import get_stream_writer


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def emit(event_type: str, **data: Any) -> None:
    try:
        writer = get_stream_writer()
    except (RuntimeError, KeyError):
        return
    writer({"type": event_type, "ts": now_iso(), **data})
