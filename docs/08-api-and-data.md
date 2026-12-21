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

Response `201`:

```json
{ "run_id": "r_01J...", "status": "running", "estimated_llm_calls": 15 }
```

Response `429` when the run won't fit today's quota:

```json
{ "error": "quota", "message": "Not enough Groq requests left today for a Standard run. Try Quick or replay mode.", "runs_left": { "quick": 1, "standard": 0, "deep": 0 } }
```

### POST /runs/{id}/answers

```json
{ "answers": { "0": "University and school students", "1": "Last 5 years" } }
```

### POST /runs/{id}/plan

```json
{ "approved": true, "plan": { "brief": "...", "sub_questions": [ ... ], "outline": [ ... ] } }
```

`plan` is optional. If present it replaces the Planner's plan.

## Run status values

`running`, `awaiting_answers`, `awaiting_plan`, `writing`, `reviewing`, `done`, `failed`, `cancelled`.

## SSE events

Every event: `id` (incrementing per run), `event` (type), `data` (JSON). Common fields in `data`: `run_id`, `agent`, `ts`.

| Event | Extra data | UI effect |
| --- | --- | --- |
| `run_started` | depth, estimated_llm_calls | Progress bar appears |
| `agent_started` | agent, instance (e.g. "Q2" for parallel researchers) | Node glows |
| `agent_log` | message | Line in activity feed |
| `agent_finished` | tokens, latency_ms, model | Node turns done, cost meter updates |
| `source_found` | source (id, title, url, kind, domain) | Card slides into sources panel |
| `source_ranked` | id, credibility, keep | Credibility bar fills, dropped sources fade |
| `clarify_needed` | questions | Quick-reply chips shown |
| `plan_ready` | plan | Plan review cards shown |
| `loop` | kind ("research_more" or "revise"), round, reason | Edge animates back, feed explains why |
| `section_written` | title | Section ticks off |
| `review_scored` | overall, passed, scores | Score card |
| `warning` | message | Yellow line in feed |
| `rate_limited` | model, wait_s | "Waiting 12s for Groq rate limit" in feed |
| `run_done` | report_id, total_tokens, llm_calls, duration_s | Redirect button to report |
| `run_error` | message, agent | Error state with retry |

Example:

```
id: 42
event: source_found
data: {"run_id":"r_01J...","agent":"web_researcher","instance":"Q2","ts":"2026-12-21T12:00:03Z","source":{"id":"tmp-9f2c","title":"AI tutoring pilot results","url":"https://...","kind":"web","domain":"example.org"}}
```

## Database tables (SQLModel, SQLite)

| Table | Fields |
| --- | --- |
| `run` | id, question, depth, audience, citation_style, status, created_at, finished_at, total_tokens, llm_calls, duration_s, error |
| `source` | id (S#), run_id, url, title, kind, authors (json), year, publisher, snippet, credibility, relevance, keep |
| `claim` | id, run_id, text, source_ids (json), status, note |
| `report` | id, run_id, title, summary, markdown, references (json), review (json), created_at |
| `agent_event` | id, run_id, seq, type, agent, data (json), created_at |
| `model_usage` | model, date, requests, tokens |
| `llm_cache` | key, model, response (json), created_at |

LangGraph's checkpoints live in a separate SQLite file (`checkpoints.db`) managed by `langgraph-checkpoint-sqlite`.
