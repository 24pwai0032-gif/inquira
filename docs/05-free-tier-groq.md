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

**Measured on this project's key (2026-12-21).** From Groq's response headers and 429 messages:

| Model | Tier | Requests/day | Tokens/min | Output tokens/min |
| --- | --- | --- | --- | --- |
| openai/gpt-oss-120b | large | 100 | 8,000 | not limited separately |
| openai/gpt-oss-20b | medium | 100 | 8,000 | not limited separately |
| qwen/qwen3.8-27b | small | 100 | 8,000 | **1,000** |

**The daily allowance refills through the day (measured 2026-12-21).** It is not a counter that
resets at midnight: after a busy day, Groq's `x-ratelimit-remaining-requests` header showed 17
requests left on gpt-oss-20b while the app's own count said all 100 were used. So the app takes
Groq's figure from every response as the truth (rule 3) and tries a used-up model again now and
then (rule 11).

Only three models on this key suit the agents: the three above. The others it lists are speech
models, prompt guards, a safety classifier (`gpt-oss-safeguard-20b`) and a 4K-context model
(`allam-2-7b`), all unfit for 5K-token prompts or report writing.

Some models also cap **output tokens per minute** (OTPM). Groq only reveals it in a 429 ("Request too
large ... (OTPM): Limit 1000"). Set it as `OTPM_LARGE`, `OTPM_MEDIUM`, `OTPM_SMALL` (0 means no separate
limit). When a 429 names an OTPM limit the code adopts it for the rest of the process and warns you to
put it in `.env`.

## Model routing by tier

| Tier | Env var | Example model (confirm in console) | Agents |
| --- | --- | --- | --- |
| Large | `MODEL_LARGE` | openai/gpt-oss-120b | Planner, Analyst, Writer, Reviewer |
| Medium | `MODEL_MEDIUM` | openai/gpt-oss-20b or a Qwen model | Clarifier, Fact-Checker, Citation Agent, Supervisor |
| Small | `MODEL_SMALL` | qwen/qwen3.8-27b (llama-3.1-8b-instant is no longer offered, see DECISIONS D20) | Web Researcher, Paper Researcher, Source Evaluator |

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

## Request budget per run

**Measured in Phase 1** (Planner, 3 Web Researchers, Source Evaluator in code, Writer; no Fact-Checker,
Citation Agent or Reviewer yet), three real Quick runs on 2026-12-21:

| Run | LLM calls | Tokens | Tavily credits | Time | Requests by model |
| --- | --- | --- | --- | --- | --- |
| AI tutors in Pakistan | 5 | 7,944 | 9 | 42.1 s | 120b: 2, qwen: 2, 20b: 1 (before the OTPM fix) |
| RAG vs fine-tuning | 5 | 9,798 | 12 | 15.0 s | 120b: 2, qwen: 1, 20b: 2 |
| Intermittent fasting | 5 | 9,601 | 12 | 15.2 s | 120b: 2, qwen: 1, 20b: 2 |

So a Phase 1 Quick run is 5 calls and about 10K tokens. Tokens are the tighter limit, not requests:
two researchers on Qwen in one minute already fill its 1,000 output tokens/min, which is why the third
spills over to the medium model (rule 10).

**Measured in Phase 2** (the full team of 10 agents plus the Supervisor), three real Quick runs on
2026-12-21:

| Run | LLM calls | Tokens | Tavily | Time | Loops | Requests by model (120b / qwen / 20b) |
| --- | --- | --- | --- | --- | --- | --- |
| Remote work and productivity (both pauses answered) | 25 | 42,780 | 15 | 4.5 min | research 1, revise 1 | 7 / 7 / 11 |
| Microplastics and health | 22 | 46,476 | 18 | 3.4 min | research 1 | 5 / 6 / 11 |
| EV subsidies | 13 | 25,331 | 9 | 2.2 min | none | 4 / 2 / 7 |

A Quick run costs 13 calls with no loops and about 25 with both loops. The medium model
(gpt-oss-20b) carries the most requests because it is the fallback for the busy small and large
models, so it sets the daily ceiling: 100 requests a day is about 4 to 7 Quick runs, or 9 without
loops. Time is mostly spent waiting for per-minute token windows, not on the calls themselves.

**Measured in Phase 3** (the same team, driven only through the HTTP API), three real Quick runs on
2026-12-21, plus 5 direct diagnostic calls to Qwen (D39):

| Run | LLM calls | Tokens | Tavily | Time | Loops | Review |
| --- | --- | --- | --- | --- | --- | --- |
| Four-day work week (both pauses answered) | 24 | 46,683 | 18 | 3.3 min | research 1, revise 1 | 0.58, then 0.78 |
| Heat pumps in cold climates | 20 | 35,851 | 13 | 2.1 min | research 1 | 0.86 |
| Heat pumps again, after the Qwen fix (planner and search cached) | 16 | 40,025 | 9 | 3.5 min | research 1 | 0.87 |

Requests by model across the three runs: gpt-oss-120b 15, qwen 14 (plus 5 diagnostic), gpt-oss-20b 31.

| Depth | Sub-questions | LLM calls per run | Budget cap (`CALL_BUDGET_BY_DEPTH`) |
| --- | --- | --- | --- |
| Quick | 3 | 13 to 25 (measured in 6 runs) | 28 |
| Standard | 5 | about 20 to 35 (estimate) | 40 |
| Deep | 6, up to 2 research rounds | about 30 to 50 (estimate) | 55 |

The run's estimated cost is checked against remaining daily quota **before** starting. If it doesn't fit, the UI says so and suggests Quick depth or replay mode.

## Implementation rules (`backend/app/services/llm.py`)

1. **Per-model rate limiter.** A sliding-window limiter per model that tracks requests/min, tokens/min and, where set, output tokens/min. Before each call, estimate tokens (prompt chars / 4 + max output tokens), shrink `max_tokens` so the call fits the per-minute caps, and wait until every window has room.
2. **429 handling.** On HTTP 429, read the `retry-after` header if present, wait, retry up to 3 times with backoff. Then try the fallback tiers' models in order (large: medium, then small; medium: small, then large; small: medium, then large). Then fail the agent with a clear message. A 429 that says "Request too large" is never retried as is: if it names an OTPM limit the call is resized and sent again at once, otherwise it goes straight to the fallback model. Error text shown to users has account IDs and upgrade links removed.
3. **Daily counter.** Table `model_usage(model, date, requests, tokens)`. Increment after each call, then overwrite the request count with Groq's own (`x-ratelimit-limit-requests` minus `x-ratelimit-remaining-requests`), which the client reads from the raw response (the Groq SDK is called directly for this, D60). `GET /api/usage` returns today's usage and estimated runs left per depth.
4. **Small context.** Researchers pass trimmed snippets (max about 600 characters per source), never whole pages. Writer splits long reports into two calls. Every prompt is checked against `MAX_PROMPT_TOKENS` (default 5,000 for an 8K TPM model) before sending.
5. **Structured output.** Request `response_format` `json_schema` where the model handles it; otherwise `json_object` with the schema in the prompt, plus Pydantic validation and one retry. A model that rejects `json_schema` is switched for the rest of the process. Models in `JSON_OBJECT_MODELS` (default `qwen/qwen3.8-27b`) start in `json_object`: under `json_schema` Qwen returns the shortest valid object, an empty findings list (D39). Every answer then goes through `clean_model()` (no em dashes or odd spaces, D44). Groq's docs note that streaming and tool use are not supported together with structured outputs, which is another reason we don't use LLM tool calling.
6. **Response cache.** SQLite table `llm_cache(key, response, created_at)`, key = SHA-256 of model + full prompt + schema name (+ output mode for `json_object` models). On by default in development (`CACHE_LLM_RESPONSES=true`).
7. **Replay mode.** `REPLAY_MODE=true`, or `POST /runs` with `"replay": true`, picks a stored run; `/replay/{run_id}/stream` sends its events with the original timing (long gaps shortened, D42). Zero API calls. This is the safe path for the live pitch.
8. **Concurrency.** `MAX_PARALLEL_AGENTS=2` by default (pass as `max_concurrency` in the LangGraph run config). Raise only if your limits allow.
9. **Temperature.** 0.2 for all agents except Writer (0.4).
10. **Spill-over.** If the agent's model would make it wait more than `SPILL_OVER_WAIT_S` (15 s) and the fallback model has room right now, or its wait is at least 15 s shorter (and it has requests left today), the call goes to the fallback model with a warning instead of waiting. A waiting call re-checks every 2 s, so a call that used fewer tokens than it reserved frees the queue at once.
If every fallback then fails, the call goes back and waits for the agent's own model: busy is not used up (D61).
11. **Used-up models are tried again.** When the daily count says a model is used up, the next call tries it once anyway, then once every 15 minutes (`RECHECK_USED_UP_S`). Groq's 429 for a used-up model costs nothing, and a success brings the count back in step through the headers.

## Other free services

| Service | Free allowance | Notes |
| --- | --- | --- |
| Tavily | 1,000 credits/month, no card. Basic search = 1 credit, advanced = 2 | Count credits in `model_usage` too (model = "tavily") |
| DuckDuckGo (`ddgs` package) | No key | Fallback only. Can be rate-limited; wrap in try/except |
| arXiv API | Free | Be polite: one request every few seconds |
| Semantic Scholar API | Free without key, key optional for higher limits | Handle 429 with backoff |
| LangSmith / Langfuse | Free plans | Optional tracing |
| Vercel, Render, Railway, Hugging Face Spaces | Free or hobby plans exist | Check current terms before deploying |
