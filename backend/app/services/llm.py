"""LLM layer (docs/05-free-tier-groq.md, implementation rules 1 to 9).

Every agent LLM call goes through LLMService.structured():
1. The response cache is checked first (no quota spent on a hit).
2. The daily request count for the model is checked against RPD.
3. A per-model sliding-window limiter waits until requests/min and tokens/min both have room.
4. 429: wait for retry-after (or back off) and retry up to 3 times, then try the fallback tier.
5. Output is requested as json_schema; a model that rejects it is switched to json_object.
6. Output is validated with Pydantic. One retry shows the model its own error. Then it fails.

Tools never call the LLM, and the LLM never calls tools.
"""

import asyncio
import copy
import json
import math
import re
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

from app.core.config import (
    AGENT_MAX_OUTPUT_TOKENS,
    AGENT_TEMPERATURE,
    DEFAULT_MAX_OUTPUT_TOKENS,
    DEFAULT_TEMPERATURE,
    FALLBACK_TIERS,
    RATE_LIMIT_RETRIES,
    SPILL_OVER_WAIT_S,
    Settings,
    Tier,
)
from app.core.text import clean_model
from app.services.cache import LLMResponseCache
from app.services.events import emit
from app.services.usage import UsageTracker

Mode = Literal["json_schema", "json_object"]
Clock = Callable[[], float]
Sleep = Callable[[float], Any]

# A 429 asking us to wait longer than this means the daily budget is gone: switch models.
MAX_RETRY_AFTER_S = 60.0
# Groq refills each model's daily requests through the day, not at midnight (D60). When the count
# says a model is used up, it is tried again after this long; a refused call costs nothing.
RECHECK_USED_UP_S = 900.0
# Room left in tokens/min after the prompt, so the request never exceeds TPM.
TPM_SAFETY_MARGIN = 200
OTPM_SAFETY_MARGIN = 100
LIMITER_RECHECK_S = 2.0
MIN_OUTPUT_TOKENS = 400


# ---------------------------------------------------------------- errors


class LLMError(Exception):
    """Base class for LLM layer errors."""


class RateLimited(LLMError):
    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class OutputRejected(LLMError):
    """Groq refused the generation because it was not valid JSON for the schema."""

    def __init__(self, message: str, failed_generation: str | None = None) -> None:
        super().__init__(message)
        self.failed_generation = failed_generation or ""


class SchemaUnsupported(LLMError):
    """The model does not accept response_format json_schema (or this schema)."""


class RequestTooLarge(LLMError):
    """Prompt plus output cannot fit inside the model's tokens/min."""


class TransientError(LLMError):
    """Network error, timeout or 5xx."""


class RouteFailed(LLMError):
    """One model could not serve the request; the fallback tier may still work."""


class LLMCallFailed(LLMError):
    """The call failed for good. Agents turn this into AgentError."""


# ---------------------------------------------------------------- helpers


def estimate_tokens(text: str) -> int:
    """Rough token count: characters / 4 (docs/05-free-tier-groq.md, rule 1)."""
    return math.ceil(len(text) / 4)


def inline_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema with every $ref inlined (no $defs), which every model accepts."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].split("/")[-1]
                merged = {
                    **copy.deepcopy(defs[name]),
                    **{k: v for k, v in node.items() if k != "$ref"},
                }
                return resolve(merged)
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


def extract_json(content: str) -> str:
    """Strip code fences or chatter around a JSON object."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + " [truncated]"


# ---------------------------------------------------------------- client


@dataclass
class LLMRequest:
    model: str
    messages: list[dict[str, str]]
    response_format: dict[str, Any]
    max_tokens: int
    temperature: float
    reasoning_effort: str | None = None


@dataclass
class LLMResponse:
    content: str
    input_tokens: int = 0
    output_tokens: int = 0
    # from Groq's x-ratelimit-*-requests headers: the daily allowance and what is left of it
    requests_limit: int | None = None
    requests_remaining: int | None = None

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


class GroqClient:
    """Real client: the Groq SDK, with its own retries off (LLMService owns them). Raw responses
    carry the rate-limit headers that keep the daily counts in step with Groq's (D60)."""

    def __init__(self, api_key: str, *, timeout: float = 90.0) -> None:
        self._api_key = api_key
        self._timeout = timeout
        self._client: Any = None

    def _sdk(self) -> Any:
        if self._client is None:
            import groq

            self._client = groq.AsyncGroq(
                api_key=self._api_key, max_retries=0, timeout=self._timeout
            )
        return self._client

    async def complete(self, request: LLMRequest) -> LLMResponse:
        import groq

        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": request.messages,
            "response_format": request.response_format,
            "max_completion_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        if request.reasoning_effort:
            kwargs["reasoning_effort"] = request.reasoning_effort
        try:
            raw = await self._sdk().chat.completions.with_raw_response.create(**kwargs)
        except groq.RateLimitError as exc:
            raise RateLimited(provider_message(exc), _retry_after(exc.response.headers)) from exc
        except groq.BadRequestError as exc:
            body = _error_body(exc)
            text = provider_message(exc)
            if body.get("code") == "json_validate_failed":
                raise OutputRejected(text, body.get("failed_generation")) from exc
            if "response_format" in text or "json_schema" in text or "schema" in text.lower():
                raise SchemaUnsupported(text) from exc
            raise LLMCallFailed(f"Groq rejected the request: {text}") from exc
        except groq.APIStatusError as exc:
            if exc.status_code == 413:
                raise RequestTooLarge(provider_message(exc)) from exc
            if exc.status_code >= 500:
                raise TransientError(provider_message(exc)) from exc
            raise LLMCallFailed(f"Groq error {exc.status_code}: {provider_message(exc)}") from exc
        except (groq.APIConnectionError, groq.APITimeoutError) as exc:
            raise TransientError(str(exc)) from exc

        completion = await raw.parse()
        usage = completion.usage
        limit, remaining = rate_limit_requests(raw.headers)
        return LLMResponse(
            completion.choices[0].message.content or "",
            usage.prompt_tokens if usage else 0,
            usage.completion_tokens if usage else 0,
            requests_limit=limit,
            requests_remaining=remaining,
        )


def rate_limit_requests(headers: Any) -> tuple[int | None, int | None]:
    """(daily request limit, requests left) from Groq's response headers, when present."""

    def number(name: str) -> int | None:
        value = headers.get(name) if headers is not None else None
        try:
            return int(value) if value is not None else None
        except ValueError:
            return None

    return number("x-ratelimit-limit-requests"), number("x-ratelimit-remaining-requests")


def _retry_after(headers: Any) -> float | None:
    value = headers.get("retry-after") if headers is not None else None
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def provider_message(exc: Any) -> str:
    """The provider's error text without account details or sales links (it can reach the UI)."""
    text = str(_error_body(exc).get("message") or exc)
    text = re.sub(r" in organization `[^`]*`", "", text)
    text = re.sub(r" service tier `[^`]*`", "", text)
    text = re.sub(r"\s*(Need more tokens\?|Upgrade to).*$", "", text, flags=re.S)
    return text.strip()


def _error_body(exc: Any) -> dict[str, Any]:
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        inner = body.get("error", body)
        return inner if isinstance(inner, dict) else {}
    return {}


# ---------------------------------------------------------------- rate limiter


@dataclass
class Reservation:
    entry: list[float]
    waited_s: float = 0.0


class SlidingWindowLimiter:
    """Requests/min, tokens/min and (when the model has one) output tokens/min over a sliding
    60 s window, for one model.

    acquire() reserves the estimated tokens; settle() replaces the estimate with the real count.
    Waiters are served in order (one lock), which keeps parallel agents fair.
    """

    def __init__(
        self,
        rpm: int,
        tpm: int,
        *,
        otpm: int = 0,
        window_s: float = 60.0,
        clock: Clock = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.rpm = rpm
        self.tpm = tpm
        self.otpm = otpm
        self._window = window_s
        self._clock = clock
        self._sleep = sleep
        self._events: deque[list[float]] = deque()  # [timestamp, tokens, output tokens]
        self._blocked_until = 0.0
        self._lock = asyncio.Lock()

    def _prune(self, now: float) -> None:
        while self._events and self._events[0][0] + self._window <= now:
            self._events.popleft()

    def _window_wait(self, events: list[list[float]], idx: int, need: int, cap: int) -> float:
        used = sum(e[idx] for e in events)
        if used + need <= cap:
            return 0.0
        excess, freed = used + need - cap, 0.0
        for e in events:
            freed += e[idx]
            if freed >= excess:
                return e[0] + self._window - self._clock()
        return 0.0

    def wait_needed(self, tokens: int, out_tokens: int = 0) -> float:
        now = self._clock()
        self._prune(now)
        wait = max(0.0, self._blocked_until - now)
        events = list(self._events)
        if len(events) >= self.rpm:
            oldest_needed = events[len(events) - self.rpm]
            wait = max(wait, oldest_needed[0] + self._window - now)
        wait = max(wait, self._window_wait(events, 1, tokens, self.tpm))
        if self.otpm and out_tokens:
            wait = max(wait, self._window_wait(events, 2, out_tokens, self.otpm))
        return wait

    async def acquire(
        self,
        tokens: int,
        on_wait: Callable[[float], None] | None = None,
        *,
        out_tokens: int = 0,
    ) -> Reservation:
        if tokens > self.tpm:
            raise RequestTooLarge(f"request needs about {tokens} tokens, limit is {self.tpm}/min")
        if self.otpm and out_tokens > self.otpm:
            raise RequestTooLarge(
                f"request may write {out_tokens} tokens, output limit is {self.otpm}/min"
            )
        waited = 0.0
        async with self._lock:
            while (wait := self.wait_needed(tokens, out_tokens)) > 0:
                wait += 0.05
                if on_wait and not waited:
                    on_wait(wait)
                # Sleep in short steps: when an earlier call settles with fewer tokens than it
                # reserved, room opens up before the window would have moved on.
                step = min(wait, LIMITER_RECHECK_S)
                await self._sleep(step)
                waited += step
            entry = [self._clock(), float(tokens), float(out_tokens)]
            self._events.append(entry)
            return Reservation(entry, waited)

    @staticmethod
    def settle(
        reservation: Reservation, actual_tokens: int, actual_out_tokens: int | None = None
    ) -> None:
        reservation.entry[1] = float(actual_tokens)
        if actual_out_tokens is not None:
            reservation.entry[2] = float(actual_out_tokens)

    def block_for(self, seconds: float) -> None:
        self._blocked_until = max(self._blocked_until, self._clock() + seconds)


# ---------------------------------------------------------------- service


@dataclass
class StructuredResult[T: BaseModel]:
    value: T
    model: str
    tokens: int = 0
    calls: int = 0
    cached: bool = False
    latency_ms: int = 0
    warnings: list[str] = field(default_factory=list)


class LLMService:
    def __init__(
        self,
        settings: Settings,
        client: LLMClient,
        usage: UsageTracker,
        cache: LLMResponseCache,
        *,
        clock: Clock = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self.client = client
        self.usage = usage
        self.cache = cache
        self._clock = clock
        self._sleep = sleep
        self._limiters: dict[str, SlidingWindowLimiter] = {}
        self._modes: dict[str, Mode] = {}
        self._recheck_at: dict[str, float] = {}  # model -> when to try a used-up model again

    # -- public

    async def structured[T: BaseModel](
        self, *, agent: str, schema: type[T], system: str, user: str
    ) -> StructuredResult[T]:
        tier = self.settings.tier_for_agent(agent)
        max_out = AGENT_MAX_OUTPUT_TOKENS.get(agent, DEFAULT_MAX_OUTPUT_TOKENS)
        temperature = AGENT_TEMPERATURE.get(agent, DEFAULT_TEMPERATURE)

        prompt_tokens = estimate_tokens(system + user)
        if prompt_tokens > self.settings.max_prompt_tokens:
            raise LLMCallFailed(
                f"{agent}: prompt is about {prompt_tokens} tokens, over MAX_PROMPT_TOKENS "
                f"({self.settings.max_prompt_tokens}). Trim the inputs."
            )

        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        primary = self.settings.model_for_tier(tier)
        # the output mode changes the answer (D39), so json_object answers get their own entries
        mode = self.mode_for(primary)
        name = schema.__name__ if mode == "json_schema" else f"{schema.__name__}:{mode}"
        key = self.cache.key(primary, messages, name)
        hit = await self.cache.get(key)
        if hit is not None:
            try:
                return StructuredResult(
                    clean_model(schema.model_validate(hit)), primary, cached=True
                )
            except ValidationError:
                pass  # entry from an older schema: call the model again

        started = self._clock()
        convo = list(messages)
        tokens = calls = 0
        warnings: list[str] = []
        error = ""
        for attempt in (1, 2):
            raw = ""
            try:
                response, model = await self._complete(
                    tier, convo, schema, max_out, temperature, warnings
                )
                calls += 1
                tokens += response.total_tokens
                raw = response.content
                value = schema.model_validate_json(extract_json(raw))
            except OutputRejected as exc:
                calls += 1
                raw, error = exc.failed_generation, str(exc)
            except ValidationError as exc:
                error = str(exc)
            else:
                await self.cache.set(key, model, value.model_dump(mode="json"))
                return StructuredResult(
                    value=clean_model(value),
                    model=model,
                    tokens=tokens,
                    calls=calls,
                    latency_ms=int((self._clock() - started) * 1000),
                    warnings=warnings,
                )
            if attempt == 1:
                convo = [
                    *messages,
                    {"role": "assistant", "content": _short(raw, 2000)},
                    {
                        "role": "user",
                        "content": (
                            f"That JSON does not match the {schema.__name__} schema. "
                            f"Fix these problems and return the corrected JSON only:\n"
                            f"{_short(error, 1500)}"
                        ),
                    },
                ]
        raise LLMCallFailed(
            f"{agent}: output still did not match {schema.__name__} after one retry: "
            f"{_short(error, 500)}"
        )

    def limiter(self, model: str, tier: Tier) -> SlidingWindowLimiter:
        if model not in self._limiters:
            limits = self.settings.limits_for_tier(tier)
            self._limiters[model] = SlidingWindowLimiter(
                limits.rpm, limits.tpm, otpm=limits.otpm, clock=self._clock, sleep=self._sleep
            )
        return self._limiters[model]

    def mode_for(self, model: str) -> Mode:
        default: Mode = (
            "json_object" if model in self.settings.json_object_model_list else "json_schema"
        )
        return self._modes.get(model, default)

    # -- internals

    async def _complete(
        self,
        tier: Tier,
        messages: list[dict[str, str]],
        schema: type[BaseModel],
        max_out: int,
        temperature: float,
        warnings: list[str],
    ) -> tuple[LLMResponse, str]:
        errors: list[str] = []
        routes = (tier, *FALLBACK_TIERS[tier])
        spilled: Tier | None = None  # the agent's own tier, when it was only busy
        for i, route in enumerate(routes):
            model = self.settings.model_for_tier(route)
            limits = self.settings.limits_for_tier(route)
            if not await self._has_requests(model, limits.rpd):
                errors.append(f"{model} used all {limits.rpd} requests for today")
                continue
            if i == 0 and await self._should_spill(
                model, route, routes[1:], messages, schema, max_out, temperature
            ):
                errors.append(f"{model} is busy for more than {SPILL_OVER_WAIT_S:.0f}s")
                spilled = route
                continue
            try:
                response = await self._call_model(
                    model, route, messages, schema, max_out, temperature
                )
            except RouteFailed as exc:
                errors.append(str(exc))
                continue
            if i > 0:
                note = f"Used fallback model {model}: {'; '.join(errors)}"
                warnings.append(note)
                emit("warning", message=note)
            return response, model
        if spilled is not None:
            # Busy is not used up: when every fallback failed, wait for the agent's own model (D61)
            model = self.settings.model_for_tier(spilled)
            try:
                response = await self._call_model(
                    model, spilled, messages, schema, max_out, temperature
                )
            except RouteFailed as exc:
                errors.append(str(exc))
            else:
                note = f"Waited for {model}: no other model could take the call"
                warnings.append(note)
                emit("warning", message=note)
                return response, model
        raise LLMCallFailed("No model could serve the request: " + "; ".join(errors))

    async def _has_requests(self, model: str, rpd: int) -> bool:
        """False while the daily count says the model is used up, except for one try at once and
        then one every RECHECK_USED_UP_S: Groq refills through the day, and its 429 costs
        nothing (D60). A success brings the count back in step through the response headers."""
        if (await self.usage.today(model)).requests < rpd:
            self._recheck_at.pop(model, None)
            return True
        now = self._clock()
        if now < self._recheck_at.get(model, now):
            return False
        self._recheck_at[model] = now + RECHECK_USED_UP_S
        return True

    def _request(
        self,
        model: str,
        messages: list[dict[str, str]],
        schema: type[BaseModel],
        max_out: int,
        temperature: float,
    ) -> LLMRequest:
        mode = self.mode_for(model)
        if mode == "json_schema":
            response_format: dict[str, Any] = {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": inline_schema(schema)},
            }
            msgs = messages
        else:
            response_format = {"type": "json_object"}
            schema_text = json.dumps(inline_schema(schema), separators=(",", ":"))
            msgs = [
                *messages[:-1],
                {
                    "role": messages[-1]["role"],
                    "content": f"{messages[-1]['content']}\n\nReturn one JSON object that "
                    f"matches this JSON schema:\n{schema_text}",
                },
            ]
        reasoning = self.settings.reasoning_effort if model.startswith("openai/gpt-oss") else None
        return LLMRequest(model, msgs, response_format, max_out, temperature, reasoning)

    def _fit(
        self,
        model: str,
        tier: Tier,
        messages: list[dict[str, str]],
        schema: type[BaseModel],
        max_out: int,
        temperature: float,
    ) -> tuple[LLMRequest, int]:
        """Build the request and shrink max_tokens so it fits tokens/min and output tokens/min."""
        limiter = self.limiter(model, tier)
        request = self._request(model, messages, schema, max_out, temperature)
        prompt_est = estimate_tokens(json.dumps(request.messages, ensure_ascii=False))
        room = limiter.tpm - prompt_est - TPM_SAFETY_MARGIN
        if limiter.otpm:
            room = min(room, limiter.otpm - OTPM_SAFETY_MARGIN)
        if room < MIN_OUTPUT_TOKENS:
            raise LLMCallFailed(
                f"{model}: prompt (about {prompt_est} tokens) leaves no room for an answer "
                f"inside its per-minute token limits. Trim the inputs."
            )
        request.max_tokens = min(request.max_tokens, room)
        return request, prompt_est

    async def _should_spill(
        self,
        model: str,
        tier: Tier,
        fallbacks: tuple[Tier, ...],
        messages: list[dict[str, str]],
        schema: type[BaseModel],
        max_out: int,
        temperature: float,
    ) -> bool:
        """True when the agent's model would make it wait long and the first fallback with
        requests left is free much sooner."""
        try:
            request, prompt_est = self._fit(model, tier, messages, schema, max_out, temperature)
        except LLMCallFailed:
            return False
        out = request.max_tokens if self.limiter(model, tier).otpm else 0
        wait = self.limiter(model, tier).wait_needed(prompt_est + request.max_tokens, out)
        if wait <= SPILL_OVER_WAIT_S:
            return False
        for fallback_tier in fallbacks:
            fb_model = self.settings.model_for_tier(fallback_tier)
            fb_limits = self.settings.limits_for_tier(fallback_tier)
            if (await self.usage.today(fb_model)).requests < fb_limits.rpd:
                break
        else:
            return False
        try:
            fb_request, fb_est = self._fit(
                fb_model, fallback_tier, messages, schema, max_out, temperature
            )
        except LLMCallFailed:
            return False
        fb_limiter = self.limiter(fb_model, fallback_tier)
        fb_out = fb_request.max_tokens if fb_limiter.otpm else 0
        # the fallback is free now, or its wait is at least SPILL_OVER_WAIT_S shorter
        fb_wait = fb_limiter.wait_needed(fb_est + fb_request.max_tokens, fb_out)
        return fb_wait <= wait - SPILL_OVER_WAIT_S

    async def _call_model(
        self,
        model: str,
        tier: Tier,
        messages: list[dict[str, str]],
        schema: type[BaseModel],
        max_out: int,
        temperature: float,
    ) -> LLMResponse:
        limiter = self.limiter(model, tier)
        attempt = 0
        while True:
            request, prompt_est = self._fit(model, tier, messages, schema, max_out, temperature)
            out_reserved = request.max_tokens if limiter.otpm else 0

            def _announce(wait: float, m: str = model) -> None:
                emit("rate_limited", model=m, wait_s=round(wait, 1))

            reservation = await limiter.acquire(
                prompt_est + request.max_tokens, _announce, out_tokens=out_reserved
            )
            try:
                response = await self.client.complete(request)
            except SchemaUnsupported as exc:
                limiter.settle(reservation, prompt_est)
                if self.mode_for(model) == "json_schema":
                    self._modes[model] = "json_object"
                    emit("warning", message=f"{model} rejected json_schema, using json_object")
                    continue
                raise LLMCallFailed(f"{model}: {exc}") from exc
            except RateLimited as exc:
                limiter.settle(reservation, 0, 0)
                message = str(exc)
                if "too large" in message.lower():
                    learned = _otpm_limit(message)
                    if learned and attempt < RATE_LIMIT_RETRIES and learned != limiter.otpm:
                        limiter.otpm = learned
                        emit(
                            "warning",
                            message=f"{model} allows {learned} output tokens/min. "
                            f"Set OTPM_{tier.upper()}={learned} in backend/.env.",
                        )
                        attempt += 1
                        continue
                    raise RouteFailed(f"{model}: request too large for its limits") from exc
                wait = exc.retry_after if exc.retry_after is not None else 2.0 * 2**attempt
                if wait > MAX_RETRY_AFTER_S or attempt >= RATE_LIMIT_RETRIES:
                    raise RouteFailed(f"{model} rate limited ({exc})") from exc
                limiter.block_for(wait)
                attempt += 1
                continue
            except TransientError as exc:
                limiter.settle(reservation, 0)
                if attempt >= RATE_LIMIT_RETRIES:
                    raise RouteFailed(f"{model} unavailable ({exc})") from exc
                await self._sleep(2.0 * 2**attempt)
                attempt += 1
                continue
            except RequestTooLarge as exc:
                limiter.settle(reservation, 0)
                raise LLMCallFailed(f"{model}: request too large ({exc})") from exc
            except OutputRejected:
                limiter.settle(reservation, prompt_est + request.max_tokens)
                await self.usage.record(model, tokens=prompt_est)
                raise
            limiter.settle(reservation, response.total_tokens, response.output_tokens)
            await self.usage.record(model, tokens=response.total_tokens)
            if response.requests_limit and response.requests_remaining is not None:
                # Groq's own count beats ours: it refills through the day (D60)
                used = max(0, response.requests_limit - response.requests_remaining)
                await self.usage.set_requests(model, used)
            return response


def _otpm_limit(message: str) -> int | None:
    """Read 'output tokens per minute (OTPM): Limit 1000' from a Groq 429 message."""
    match = re.search(r"\(OTPM\):\s*Limit\s+(\d+)", message)
    return int(match.group(1)) if match else None
