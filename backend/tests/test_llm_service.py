"""LLMService: cache, quota, limiter, 429 retry, fallback tier, schema mode and validation retry."""

from pathlib import Path

import pytest
from pydantic import BaseModel

from app.services.llm import (
    RECHECK_USED_UP_S,
    LLMCallFailed,
    LLMResponse,
    OutputRejected,
    RateLimited,
    SchemaUnsupported,
    TransientError,
    rate_limit_requests,
)
from tests.fakes import FakeClock, ScriptedLLMClient, make_services, make_settings, reply


class Answer(BaseModel):
    text: str
    score: float


GOOD = {"text": "ok", "score": 0.5}


@pytest.fixture
async def setup(tmp_path: Path):
    created = []

    async def _make(*results, cache=True, **overrides):
        settings = make_settings(tmp_path, **overrides)
        client = ScriptedLLMClient(*results)
        clock = FakeClock()
        services = await make_services(settings, client, clock=clock, cache=cache)
        created.append(services)
        return services.deps.llm, client, clock, services

    yield _make
    for s in created:
        await s.close()


async def ask(llm, agent: str = "planner", user: str = "go"):
    return await llm.structured(agent=agent, schema=Answer, system="Return JSON.", user=user)


async def test_valid_output_is_parsed_and_counted(setup) -> None:
    llm, client, _, services = await setup(reply(GOOD, tokens=120))
    result = await ask(llm)
    assert result.value == Answer(**GOOD)
    assert (result.calls, result.tokens, result.cached) == (1, 120, False)
    assert result.model == "openai/gpt-oss-120b"
    usage = await services.deps.usage.today("openai/gpt-oss-120b")
    assert (usage.requests, usage.tokens) == (1, 120)


async def test_cache_hit_makes_no_call(setup) -> None:
    llm, client, _, services = await setup(reply(GOOD))
    await ask(llm)
    second = await ask(llm)
    assert second.cached and second.calls == 0
    assert len(client.requests) == 1
    assert (await services.deps.usage.today("openai/gpt-oss-120b")).requests == 1


async def test_cache_off_calls_again(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), reply(GOOD), cache=False)
    await ask(llm)
    await ask(llm)
    assert len(client.requests) == 2


async def test_invalid_output_is_retried_once_with_the_error(setup) -> None:
    llm, client, *_ = await setup(reply({"text": "missing score"}), reply(GOOD))
    result = await ask(llm)
    assert result.value.score == 0.5
    assert result.calls == 2
    retry = client.requests[1].messages
    assert retry[-2]["role"] == "assistant"
    assert "score" in retry[-1]["content"] and "Answer" in retry[-1]["content"]


async def test_output_in_code_fences_is_accepted(setup) -> None:
    llm, *_ = await setup(reply('```json\n{"text": "ok", "score": 1}\n```'))
    assert (await ask(llm)).value.score == 1


async def test_two_invalid_outputs_fail_clearly(setup) -> None:
    llm, *_ = await setup(reply("not json"), reply({"text": "still no score"}))
    with pytest.raises(LLMCallFailed, match="after one retry"):
        await ask(llm)


async def test_groq_json_validation_failure_counts_as_invalid_output(setup) -> None:
    llm, client, *_ = await setup(OutputRejected("bad", '{"text": 1'), reply(GOOD))
    result = await ask(llm)
    assert result.calls == 2
    assert '{"text": 1' in client.requests[1].messages[-2]["content"]


async def test_429_waits_for_retry_after_then_succeeds(setup) -> None:
    llm, client, clock, _ = await setup(RateLimited("slow down", retry_after=7), reply(GOOD))
    result = await ask(llm)
    assert result.value.text == "ok"
    assert sum(clock.sleeps) == pytest.approx(7.05, abs=0.1)
    assert len(client.requests) == 2


async def test_429_three_retries_then_fallback_tier(setup) -> None:
    llm, client, *_ = await setup(*[RateLimited("busy", retry_after=1)] * 4, reply(GOOD))
    result = await ask(llm)
    assert [r.model for r in client.requests] == ["openai/gpt-oss-120b"] * 4 + [
        "openai/gpt-oss-20b"
    ]
    assert result.model == "openai/gpt-oss-20b"
    assert any("fallback" in w for w in result.warnings)


async def test_long_retry_after_means_daily_limit_so_switch_now(setup) -> None:
    llm, client, clock, _ = await setup(RateLimited("day used", retry_after=3600), reply(GOOD))
    result = await ask(llm)
    assert result.model == "openai/gpt-oss-20b"
    assert all(s < 60 for s in clock.sleeps)


async def test_transient_errors_back_off_and_retry(setup) -> None:
    llm, client, clock, _ = await setup(TransientError("timeout"), reply(GOOD))
    assert (await ask(llm)).value.text == "ok"
    assert clock.sleeps and clock.sleeps[0] == 2.0


async def test_used_up_model_is_tried_once_then_skipped(setup) -> None:
    llm, client, _, services = await setup(refused(), reply(GOOD), reply(GOOD), rpd_large=5)
    await services.deps.usage.record("openai/gpt-oss-120b", requests=5)
    result = await ask(llm)  # one try: Groq may have refilled it, and a refusal costs nothing
    assert result.model == "openai/gpt-oss-20b"
    await ask(llm, user="again")  # within the recheck window: no request to the used-up model
    assert [r.model for r in client.requests] == [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-20b",
    ]


def refused() -> RateLimited:
    """What Groq answers when a model's daily requests really are used up."""
    return RateLimited("Limit 100, Used 100 (requests per day)", retry_after=800)


async def test_every_tier_exhausted_fails_clearly(setup) -> None:
    llm, client, _, services = await setup(
        refused(), refused(), refused(), rpd_large=1, rpd_medium=1, rpd_small=1
    )
    for model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
        await services.deps.usage.record(model)
    with pytest.raises(LLMCallFailed, match="No model could serve"):
        await ask(llm)
    with pytest.raises(LLMCallFailed, match="No model could serve"):
        await ask(llm, user="again")  # within the recheck window: no requests at all
    assert [r.model for r in client.requests] == [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ]


async def test_large_work_reaches_the_small_model_when_two_tiers_are_used_up(setup) -> None:
    llm, client, _, services = await setup(
        refused(), refused(), reply(GOOD), rpd_large=1, rpd_medium=1
    )
    await services.deps.usage.record("openai/gpt-oss-120b")
    await services.deps.usage.record("openai/gpt-oss-20b")
    result = await ask(llm)  # planner: large tier
    assert result.model == "qwen/qwen3.8-27b"


async def test_medium_work_uses_the_large_model_only_as_the_last_resort(setup) -> None:
    llm, client, _, services = await setup(
        refused(), refused(), reply(GOOD), rpd_medium=1, rpd_small=1
    )
    await services.deps.usage.record("openai/gpt-oss-20b")
    await services.deps.usage.record("qwen/qwen3.8-27b")
    result = await ask(llm, agent="supervisor")  # medium tier
    assert [r.model for r in client.requests][-1] == result.model == "openai/gpt-oss-120b"


async def test_groqs_remaining_requests_replace_our_count(setup) -> None:
    synced = LLMResponse('{"text": "ok", "score": 0.5}', 50, 50, 100, 17)
    llm, client, _, services = await setup(synced)
    await services.deps.usage.record("openai/gpt-oss-120b", requests=40)
    await ask(llm)
    assert (await services.deps.usage.today("openai/gpt-oss-120b")).requests == 83


async def test_a_used_up_model_is_tried_again_after_a_while(setup) -> None:
    llm, client, clock, services = await setup(
        refused(), reply(GOOD), reply(GOOD), reply(GOOD), cache=False, rpd_large=5
    )
    await services.deps.usage.record("openai/gpt-oss-120b", requests=5)
    await ask(llm)  # tried, refused, served by the fallback
    await ask(llm)  # within the recheck window: skipped
    clock.now += RECHECK_USED_UP_S
    await ask(llm)  # Groq may have refilled it: try it again
    assert [r.model for r in client.requests] == [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ]


def test_rate_limit_headers_are_read_when_present() -> None:
    headers = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "17"}
    assert rate_limit_requests(headers) == (100, 17)
    assert rate_limit_requests({}) == (None, None)
    assert rate_limit_requests({"x-ratelimit-limit-requests": "lots"}) == (None, None)
    assert rate_limit_requests(None) == (None, None)


async def test_schema_unsupported_switches_model_to_json_object(setup) -> None:
    llm, client, *_ = await setup(SchemaUnsupported("json_schema not supported"), reply(GOOD))
    await ask(llm)
    first, second = client.requests
    assert first.response_format["type"] == "json_schema"
    assert second.response_format == {"type": "json_object"}
    assert '"score"' in second.messages[-1]["content"]
    assert llm.mode_for("openai/gpt-oss-120b") == "json_object"


async def test_json_object_models_never_get_json_schema(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), reply(GOOD), cache=False)
    await ask(llm, agent="web_researcher")  # small tier: qwen, json_object by default (D39)
    await ask(llm, agent="planner")  # large tier: gpt-oss, json_schema
    qwen, oss = client.requests
    assert qwen.model == "qwen/qwen3.8-27b"
    assert qwen.response_format == {"type": "json_object"}
    assert '"score"' in qwen.messages[-1]["content"]
    assert oss.response_format["type"] == "json_schema"


async def test_a_json_schema_answer_is_not_served_to_a_json_object_call(setup) -> None:
    empty = {"text": "", "score": 0.0}
    llm, client, *_ = await setup(reply(empty), reply(GOOD), json_object_models="")
    assert (await ask(llm, agent="web_researcher")).value.text == ""
    llm.settings.json_object_models = "qwen/qwen3.8-27b"
    fresh = await ask(llm, agent="web_researcher")
    assert fresh.value == Answer(**GOOD) and not fresh.cached
    assert len(client.requests) == 2


async def test_json_object_models_come_from_settings(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), json_object_models="")
    await ask(llm, agent="web_researcher")
    assert client.requests[0].response_format["type"] == "json_schema"


async def test_prompt_over_budget_is_refused_before_calling(setup) -> None:
    llm, client, *_ = await setup(max_prompt_tokens=50)
    with pytest.raises(LLMCallFailed, match="MAX_PROMPT_TOKENS"):
        await llm.structured(agent="planner", schema=Answer, system="x" * 400, user="go")
    assert client.requests == []


async def test_max_tokens_shrinks_to_fit_tpm(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), tpm_large=2000)
    await ask(llm)
    request = client.requests[0]
    assert request.max_tokens <= 2000 - 200


async def test_reasoning_effort_only_for_gpt_oss(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), reply(GOOD), cache=False)
    await ask(llm, agent="planner")
    await ask(llm, agent="web_researcher")
    assert client.requests[0].reasoning_effort == "low"
    assert client.requests[1].model == "qwen/qwen3.8-27b"
    assert client.requests[1].reasoning_effort is None


async def test_agent_temperature(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), reply(GOOD), cache=False)
    await ask(llm, agent="planner")
    await ask(llm, agent="writer")
    assert [r.temperature for r in client.requests] == [0.2, 0.4]


OTPM_429 = (
    "Error code: 429 - Request too large for model `qwen/qwen3.8-27b` on output tokens per "
    "minute (OTPM): Limit 500, Requested 1148. Reduce max_tokens and try again."
)
TPM_429 = (
    "Error code: 429 - Request too large for model `openai/gpt-oss-120b` on tokens per minute "
    "(TPM): Limit 8000, Requested 9100."
)


async def test_otpm_caps_max_tokens(setup) -> None:
    llm, client, *_ = await setup(reply(GOOD), otpm_small=1000)
    await ask(llm, agent="web_researcher")
    assert client.requests[0].max_tokens <= 900


async def test_otpm_is_learned_from_a_429_and_retried_at_once(setup) -> None:
    llm, client, clock, _ = await setup(RateLimited(OTPM_429), reply(GOOD))
    result = await ask(llm, agent="web_researcher")
    assert [r.model for r in client.requests] == ["qwen/qwen3.8-27b"] * 2
    assert client.requests[1].max_tokens <= 400
    assert clock.sleeps == []
    assert llm.limiter("qwen/qwen3.8-27b", "small").otpm == 500
    assert result.model == "qwen/qwen3.8-27b"


async def test_request_too_large_for_tpm_goes_to_fallback_without_waiting(setup) -> None:
    llm, client, clock, _ = await setup(RateLimited(TPM_429), reply(GOOD))
    result = await ask(llm)
    assert result.model == "openai/gpt-oss-20b"
    assert clock.sleeps == []


async def test_busy_model_spills_to_a_free_fallback(setup) -> None:
    llm, client, clock, _ = await setup(reply(GOOD), reply(GOOD), rpm_large=1, cache=False)
    await ask(llm, user="first")
    second = await ask(llm, user="second")
    assert [r.model for r in client.requests] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert second.model == "openai/gpt-oss-20b"
    assert clock.sleeps == []


async def test_no_spill_when_the_fallback_is_busy_too(setup) -> None:
    llm, client, clock, _ = await setup(
        reply(GOOD), reply(GOOD), reply(GOOD), rpm_large=1, rpm_medium=1, cache=False
    )
    await ask(llm, agent="planner", user="a")
    await ask(llm, agent="clarifier", user="b")  # medium model now busy too
    await ask(llm, agent="planner", user="c")
    assert [r.model for r in client.requests][-1] == "openai/gpt-oss-120b"
    assert sum(clock.sleeps) == pytest.approx(60.0, abs=0.2)


async def test_a_busy_model_is_waited_for_when_every_fallback_fails(setup) -> None:
    llm, client, clock, services = await setup(
        reply(GOOD), refused(), refused(), reply(GOOD), rpm_large=1, cache=False
    )
    await ask(llm, user="first")  # the large model is now busy for a minute
    # the medium model looks free but refuses (as a tokens-per-day 429 does); small is used up
    await services.deps.usage.record("qwen/qwen3.8-27b", requests=100)
    second = await ask(llm, user="second")
    assert [r.model for r in client.requests] == [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ]
    assert second.model == "openai/gpt-oss-120b"
    assert any("Waited for openai/gpt-oss-120b" in w for w in second.warnings)
    assert sum(clock.sleeps) == pytest.approx(60.0, abs=0.2)


def test_provider_message_drops_account_details() -> None:
    from app.services.llm import provider_message

    class Err(Exception):
        body = {
            "error": {
                "message": "Request too large for model `qwen/qwen3.8-27b` in organization "
                "`org_123` service tier `on_demand` on output tokens per minute (OTPM): "
                "Limit 1000, Requested 1148. Need more tokens? Upgrade to Dev Tier at https://x"
            }
        }

    text = provider_message(Err())
    assert "org_" not in text and "Upgrade" not in text and "https" not in text
    assert text.endswith("(OTPM): Limit 1000, Requested 1148.")


async def test_spills_when_the_fallback_wait_is_much_shorter(setup) -> None:
    llm, client, clock, _ = await setup(
        reply(GOOD), reply(GOOD), reply(GOOD), rpm_large=1, rpm_medium=1, cache=False
    )
    await ask(llm, agent="clarifier", user="a")  # medium: busy until t+60
    clock.now += 39
    await ask(llm, agent="planner", user="b")  # large: busy until t+99
    clock.now += 1
    result = await ask(llm, agent="planner", user="c")  # large waits 59 s, medium only 20 s
    assert result.model == "openai/gpt-oss-20b"
    assert sum(clock.sleeps) == pytest.approx(20.0, abs=0.2)


async def test_every_output_is_cleaned_of_em_dashes_fresh_or_cached(setup) -> None:
    odd = {"text": "Key gaps\u2014rural, long\u2011term\u2014remain", "score": 0.5}
    llm, *_ = await setup(reply(odd))
    fresh = await ask(llm)
    cached = await ask(llm)
    assert fresh.value.text == cached.value.text == "Key gaps (rural, long-term) remain"
    assert cached.cached
