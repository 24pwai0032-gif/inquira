# 05. Running on free tiers only (Groq)

No paid keys anywhere. Groq runs every LLM call, the Tavily free plan and DuckDuckGo handle web search, and arXiv and Semantic Scholar handle papers. **Staying inside free limits is the main design constraint.**

## Groq limits to design around

Groq's rate limits page lists, for example, these limits per model:

| Model | Requests/min | Requests/day | Tokens/min | Tokens/day |
| --- | --- | --- | --- | --- |
| openai/gpt-oss-120b | 10 | 100 | 8K | 200K |
| openai/gpt-oss-20b | 10 | 100 | 8K | 200K |

- Limits apply **per model**, not per key.
- The page does not clearly say whether these are Free or Developer plan numbers. **Check the Limits page in your own Groq console** and put the real numbers in `.env`. The code must read limits from config, never hard-code them.
- Model IDs change. Copy exact IDs from the console.

## Model routing by tier

| Tier | Env var | Example model (confirm in console) | Agents |
| --- | --- | --- | --- |
| Large | `MODEL_LARGE` | openai/gpt-oss-120b | Planner, Analyst, Writer, Reviewer |
| Medium | `MODEL_MEDIUM` | openai/gpt-oss-20b or a Qwen model | Clarifier, Fact-Checker, Citation Agent, Supervisor |
| Small | `MODEL_SMALL` | a small fast Llama model, such as llama-3.1-8b-instant if your console lists it | Web Researcher, Paper Researcher, Source Evaluator |

Each model has its own daily budget, so three tiers give roughly three times the runs per day of putting every agent on one model. Mapping lives in `app/core/config.py`:

```python
AGENT_TIER = {
    "clarifier": "medium", "planner": "large",
    "web_researcher": "small", "paper_researcher": "small", "source_evaluator": "small",
    "analyst": "large", "fact_checker": "medium", "writer": "large",
    "citation": "medium", "reviewer": "large", "supervisor": "medium",
}
FALLBACK_TIER = {"large": "medium", "medium": "small", "small": "medium"}
```

## Request budget per run (planning estimate, measure in Phase 1)

| Depth | Sub-questions | LLM calls per run |
| --- | --- | --- |
| Quick | 3 | about 15 |
| Standard | 5 | about 22 |
| Deep | 6, up to 2 research rounds | about 35 |

The run's estimated cost is checked against remaining daily quota **before** starting. If it doesn't fit, the UI says so and suggests Quick depth or replay mode.

## Implementation rules (`backend/app/services/llm.py`)

1. **Per-model rate limiter.** A sliding-window limiter per model that tracks requests/min and tokens/min. Before each call, estimate tokens (prompt chars / 4 + max output tokens) and wait until both windows have room.
2. **429 handling.** On HTTP 429, read the `retry-after` header if present, wait, retry up to 3 times with backoff. Then try the fallback tier's model once. Then fail the agent with a clear message.
3. **Daily counter.** Table `model_usage(model, date, requests, tokens)`. Increment after each call. `GET /api/usage` returns today's usage and estimated runs left per depth.
4. **Small context.** Researchers pass trimmed snippets (max about 600 characters per source), never whole pages. Writer splits long reports into two calls. Every prompt is checked against `MAX_PROMPT_TOKENS` (default 5,000 for an 8K TPM model) before sending.
5. **Structured output.** Use `ChatGroq(...).with_structured_output(Schema, method="json_schema")` where the model supports strict JSON schema; otherwise `method="json_mode"` plus Pydantic validation and one retry. Groq's docs note that streaming and tool use are not supported together with structured outputs, which is another reason we don't use LLM tool calling.
6. **Response cache.** SQLite table `llm_cache(key, response, created_at)`, key = SHA-256 of model + full prompt + schema name. On by default in development (`CACHE_LLM_RESPONSES=true`).
7. **Replay mode.** `REPLAY_MODE=true` or `?replay=<run_id>` streams a stored run's events with original timing. Zero API calls. This is the safe path for the live pitch.
8. **Concurrency.** `MAX_PARALLEL_AGENTS=2` by default (pass as `max_concurrency` in the LangGraph run config). Raise only if your limits allow.
9. **Temperature.** 0.2 for all agents except Writer (0.4).

## Other free services

| Service | Free allowance | Notes |
| --- | --- | --- |
| Tavily | 1,000 credits/month, no card. Basic search = 1 credit, advanced = 2 | Count credits in `model_usage` too (model = "tavily") |
| DuckDuckGo (`ddgs` package) | No key | Fallback only. Can be rate-limited; wrap in try/except |
| arXiv API | Free | Be polite: one request every few seconds |
| Semantic Scholar API | Free without key, key optional for higher limits | Handle 429 with backoff |
| LangSmith / Langfuse | Free plans | Optional tracing |
| Vercel, Render, Railway, Hugging Face Spaces | Free or hobby plans exist | Check current terms before deploying |
