"""Shared agent runner (docs/04-agents.md, "Runner").

- render_prompt(): load backend/app/prompts/<agent>.md and fill {placeholders}. A missing value is
  an error, never an empty prompt section.
- AgentSpan: emits agent_started / agent_log / warning / agent_finished, totals tokens, calls and
  latency, and runs the agent's LLM calls through LLMService (limiter, cache, schema, one retry).
- AgentError: the run fails clearly instead of passing bad data on.
"""

import json
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from app.services.container import Deps
from app.services.events import emit
from app.services.llm import LLMError

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
USER_INSTRUCTION = "Return the JSON object now."


class AgentError(Exception):
    def __init__(self, agent: str, message: str) -> None:
        super().__init__(f"{agent}: {message}")
        self.agent = agent


@lru_cache
def load_prompt(agent: str) -> str:
    path = PROMPTS_DIR / f"{agent}.md"
    if not path.exists():
        raise AgentError(agent, f"prompt file missing: {path.name}")
    return path.read_text(encoding="utf-8")


def prompt_placeholders(agent: str) -> set[str]:
    return set(_PLACEHOLDER.findall(load_prompt(agent)))


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, BaseModel):
        return value.model_dump_json(exclude_none=True)
    return json.dumps(value, ensure_ascii=False, default=str)


def render_prompt(agent: str, variables: dict[str, Any]) -> str:
    missing = prompt_placeholders(agent) - variables.keys()
    if missing:
        raise AgentError(agent, f"prompt variables missing: {', '.join(sorted(missing))}")
    return _PLACEHOLDER.sub(lambda m: _as_text(variables[m.group(1)]), load_prompt(agent))


def get_deps(config: RunnableConfig) -> Deps:
    try:
        return config["configurable"]["deps"]
    except (KeyError, TypeError) as exc:
        raise AgentError("runner", "deps missing from the run config") from exc


_EM_DASH = re.compile(r"[ \t]*[\u2014\u2015][ \t]*")


def clean_text(text: str) -> str:
    """House style for agent-written text: no em dashes, plain hyphens and spaces.

    gpt-oss writes em dashes, non-breaking hyphens (U+2011) and narrow spaces (U+202F); the
    last two can also be missing from PDF fonts.
    """
    text = text.replace("\u2011", "-").replace("\u2010", "-")
    text = text.replace("\u202f%", "%").replace("\u202f", " ").replace("\u00a0", " ")
    return _EM_DASH.sub(", ", text).replace(", \n", ",\n")


def clean_model[M: BaseModel](model: M) -> M:
    """clean_text() on every string inside an agent's output (for fully LLM-written models)."""

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return clean_text(value)
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value

    return type(model).model_validate(walk(model.model_dump()))


def truncate(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 12].rstrip() + " [truncated]"


class AgentSpan:
    """One agent node execution: events, bookkeeping and LLM calls."""

    def __init__(self, agent: str, config: RunnableConfig, instance: str | None = None) -> None:
        self.agent = agent
        self.instance = instance
        self.config = config
        self.tokens = 0
        self.calls = 0
        self.models: list[str] = []
        self.cached = False
        self.warnings: list[str] = []
        self._started = 0.0

    def _ids(self) -> dict[str, Any]:
        ids: dict[str, Any] = {"agent": self.agent}
        if self.instance:
            ids["instance"] = self.instance
        return ids

    async def __aenter__(self) -> "AgentSpan":
        self._started = time.perf_counter()
        emit("agent_started", **self._ids())
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if exc is not None:
            return
        emit(
            "agent_finished",
            **self._ids(),
            tokens=self.tokens,
            llm_calls=self.calls,
            latency_ms=int((time.perf_counter() - self._started) * 1000),
            model=", ".join(dict.fromkeys(self.models)) or None,
            cached=self.cached,
        )

    def log(self, message: str) -> None:
        emit("agent_log", **self._ids(), message=message)

    def event(self, event_type: str, **data: Any) -> None:
        emit(event_type, **self._ids(), **data)

    def warn(self, message: str) -> None:
        self.warnings.append(f"{self.agent}: {message}")
        emit("warning", **self._ids(), message=message)

    async def llm[T: BaseModel](
        self, schema: type[T], variables: dict[str, Any], *, user: str = USER_INSTRUCTION
    ) -> T:
        deps = get_deps(self.config)
        system = render_prompt(self.agent, variables)
        try:
            result = await deps.llm.structured(
                agent=self.agent, schema=schema, system=system, user=user
            )
        except LLMError as exc:
            raise AgentError(self.agent, str(exc)) from exc
        self.tokens += result.tokens
        self.calls += result.calls
        self.models.append(result.model)
        self.cached = self.cached or result.cached
        self.warnings.extend(f"{self.agent}: {w}" for w in result.warnings)
        return result.value

    def bookkeeping(self) -> dict[str, Any]:
        out: dict[str, Any] = {"tokens_used": self.tokens, "llm_calls": self.calls}
        if self.warnings:
            out["warnings"] = list(self.warnings)
        return out
