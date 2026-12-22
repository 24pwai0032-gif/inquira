"""GroqClient against a mocked Groq endpoint (respx): no network, real SDK code path."""

import httpx
import pytest
import respx

from app.services.llm import GroqClient, LLMRequest, RateLimited

URL = "https://api.groq.com/openai/v1/chat/completions"


def request() -> LLMRequest:
    return LLMRequest(
        model="openai/gpt-oss-20b",
        messages=[{"role": "system", "content": "Return JSON."}, {"role": "user", "content": "go"}],
        response_format={"type": "json_object"},
        max_tokens=300,
        temperature=0.2,
        reasoning_effort="low",
    )


def completion(content: str) -> dict:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "openai/gpt-oss-20b",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52},
    }


@respx.mock
async def test_reply_tokens_and_rate_limit_headers_are_read() -> None:
    route = respx.post(URL).mock(
        return_value=httpx.Response(
            200,
            json=completion('{"text": "ok"}'),
            headers={"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "17"},
        )
    )
    out = await GroqClient("gsk_test").complete(request())
    assert out.content == '{"text": "ok"}'
    assert (out.input_tokens, out.output_tokens) == (40, 12)
    assert (out.requests_limit, out.requests_remaining) == (100, 17)
    sent = route.calls.last.request
    body = httpx.Response(200, content=sent.content).json()
    assert body["max_completion_tokens"] == 300 and body["reasoning_effort"] == "low"
    assert body["response_format"] == {"type": "json_object"}


@respx.mock
async def test_a_429_becomes_rate_limited_with_its_retry_after() -> None:
    respx.post(URL).mock(
        return_value=httpx.Response(
            429,
            json={"error": {"message": "Rate limit reached for model (requests per day)"}},
            headers={"retry-after": "838"},
        )
    )
    with pytest.raises(RateLimited) as caught:
        await GroqClient("gsk_test").complete(request())
    assert caught.value.retry_after == 838
