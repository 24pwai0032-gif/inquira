# 08. API, events and data model

Base URL: `http://localhost:8000/api`. All bodies are JSON. CORS allows `http://localhost:3000` and the deployed frontend URL.

## Endpoints

| Method | Path | Does |
| --- | --- | --- |
| POST | `/runs` | Start a run |
| GET | `/runs/{id}` | Current run state (status, pending interrupt, plan, counters) |
| GET | `/runs/{id}/stream` | SSE stream of events (replays stored events first) |
| POST | `/runs/{id}/answers` | Answer the Clarifier, resumes the graph |
| POST | `/runs/{id}/plan` | Approve or edit the plan, resumes the graph |
| POST | `/runs/{id}/cancel` | Stop a run |
| GET | `/reports` | List reports (title, date, score, sources count) |
| GET | `/reports/{id}` | Full report with references and claims |
| GET | `/reports/{id}/export?format=md\|pdf\|docx` | Download |
| GET | `/usage` | Today's usage per model and estimated runs left per depth |
| GET | `/replay/{run_id}/stream` | Replay a stored run's events (no API calls) |
| GET | `/health` | Health check |

### POST /runs

```json
{
  "question": "What is the impact of AI tutors on student learning in Pakistan?",
  "depth": "quick",
  "audience": "university students",
  "citation_style": "apa"
}
```

Optional fields: `"auto_approve": true` skips both pauses (evals, scripts), and `"replay": true` serves the latest finished run of that depth instead of starting one (no API calls).

Response `201`:

```json
{ "run_id": "r_01J...", "status": "running", "estimated_llm_calls": 15, "replay": false }
```

With `replay` (or `REPLAY_MODE=true` on the server) the response names a stored run: `{"run_id": "r_...", "status": "replay", "estimated_llm_calls": 0, "replay": true}`. Open `/replay/{run_id}/stream` for it. `404` if no run has finished yet. `503` if the server has no Groq key. `422` for a question under 8 or over 500 characters.

Response `429` when the run won't fit today's quota:

```json
{ "error": "quota", "message": "Not enough Groq requests left today for a Standard run. Try Quick or replay mode.", "runs_left": { "quick": 1, "standard": 0, "deep": 0 } }
```

### POST /runs/{id}/answers

```json
{ "answers": { "0": "University and school students", "1": "Last 5 years" } }
```

A list in question order (`{"answers": ["...", "..."]}`) works too. Missing answers count as "no preference". `409` if the run is not waiting for answers.

Both resume endpoints return the run state, like `GET /runs/{id}`.

### POST /runs/{id}/plan

```json
{ "approved": true, "plan": { "brief": "...", "sub_questions": [ ... ], "outline": [ ... ] } }
```

`plan` is optional. If present it replaces the Planner's plan (3 to 6 sub-questions; a plan that fails validation is a `422`). `{"approved": false}` without a plan is a `422`: send an edited plan, or cancel the run. `409` if the run is not waiting for a plan.

### GET /runs/{id}

The run row plus `pending` (the pause it waits on: `{"type": "clarify", "questions": [...]}` or `{"type": "plan_review", "plan": {...}}`, else `null`), `plan`, `research_round`, `revision` and `warnings`.

### POST /runs/{id}/cancel

Stops a running or paused run. The stream ends with `run_error` carrying `"cancelled": true`. `409` if the run already finished.

### Streams

- `/runs/{id}/stream` sends the stored events first, then live ones, and ends after `run_done` or `run_error`. It stays open through the pauses. Reconnect with the `Last-Event-ID` header to skip what the client already has. A comment ping goes out every 15 s.
- `/replay/{run_id}/stream?speed=1&max_gap=3` sends a stored run's events with their original timing, divided by `speed` (0.1 to 20), with gaps longer than `max_gap` seconds shortened. Every event has `"replay": true`.
- Paused runs survive a server restart (their state is in `checkpoints.db`). A run that was working when the server stopped is marked `failed` on the next start.

## Run status values

`running`, `awaiting_answers`, `awaiting_plan`, `writing`, `reviewing`, `done`, `failed`, `cancelled`.

## SSE events

Every event: `id` (incrementing per run, from 1, no gaps), `event` (type), `data` (JSON). Common fields in `data`: `run_id`, `ts`, and `agent` (plus `instance` for parallel researchers) on every event raised while an agent runs, including `warning` and `rate_limited` from the shared LLM service.

| Event | Extra data | UI effect |
| --- | --- | --- |
| `run_started` | depth, estimated_llm_calls | Progress bar appears |
| `agent_started` | agent, instance (e.g. "Q2" for parallel researchers) | Node glows |
| `agent_log` | message | Line in activity feed |
| `agent_finished` | tokens, llm_calls, latency_ms, model, cached | Node turns done, cost meter updates |
| `source_found` | source (id, title, url, kind, domain) | Card slides into sources panel |
| `source_ranked` | id (S#), url, title, credibility, relevance, keep, reason | Credibility bar fills, dropped sources fade. Match the card by `url`: `source_found` ids are temporary |
| `clarify_needed` | questions | Quick-reply chips shown |
| `plan_ready` | plan | Plan review cards shown |
| `loop` | kind ("research_more" or "revise"), round, reason | Edge animates back, feed explains why |
| `section_written` | title | Section ticks off |
| `review_scored` | overall, passed, scores | Score card |
| `warning` | message | Yellow line in feed |
| `rate_limited` | model, wait_s | "Waiting 12s for Groq rate limit" in feed |
| `run_done` | report_id, total_tokens, llm_calls, duration_s | Redirect button to report |
| `run_error` | message, agent, cancelled (only on cancel) | Error state with retry |

Example:

```
id: 42
event: source_found
data: {"run_id":"r_01J...","agent":"web_researcher","instance":"Q2","ts":"2026-12-21T12:00:03Z","source":{"id":"tmp-9f2c","title":"AI tutoring pilot results","url":"https://...","kind":"web","domain":"example.org"}}
```

## Database tables (SQLModel, SQLite)

| Table | Fields |
| --- | --- |
| `run` | id, question, depth, audience, citation_style, status, created_at, finished_at, total_tokens, llm_calls, duration_s (working time, without the pauses), error, report_id, replay_of |
| `source` | id (S#), run_id, url, title, kind, authors (json), year, publisher, snippet, credibility, relevance, keep, reason. Key: (run_id, id) |
| `claim` | id, run_id, text, source_ids (json), status, note |
| `report` | id (`rep_` + run id without `r_`), run_id, title, summary, markdown, sections (json), references (json), review (json), removed_claims (json), warnings (json), created_at |
| `agent_event` | id, run_id, seq, type, agent, data (json), created_at |
| `model_usage` | model, date, requests, tokens |
| `llm_cache` | key, model, response (json), created_at |
| `search_cache` | key, provider, response (json), created_at |

LangGraph's checkpoints live in a separate SQLite file (`checkpoints.db`) managed by `langgraph-checkpoint-sqlite`.
