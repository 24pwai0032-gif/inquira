# API reference

The machine-readable spec is [openapi.json](openapi.json), generated from the FastAPI app. While the
backend runs, the same spec is browsable at http://localhost:8000/docs.

Regenerate it after any endpoint change (no keys or network needed):

```bash
cd backend
uv run python scripts/export_openapi.py
```

## Endpoints

Base URL: `http://localhost:8000/api`. The full contract, with bodies and SSE events, is in
[08-api-and-data.md](../08-api-and-data.md).

| Method | Path | Does | Errors |
| --- | --- | --- | --- |
| GET | `/health` | Health check | |
| POST | `/runs` | Start a run (or pick a stored one with `replay`) | 404 no stored run, 422, 429 quota, 503 no key |
| GET | `/runs/{id}` | Run state, the pause it waits on, plan, counters | 404 |
| GET | `/runs/{id}/stream` | SSE: stored events, then live ones (`Last-Event-ID` resumes) | 404 |
| POST | `/runs/{id}/answers` | Answer the Clarifier and resume | 404, 409 |
| POST | `/runs/{id}/plan` | Approve or edit the plan and resume | 404, 409, 422 |
| POST | `/runs/{id}/cancel` | Stop a running or paused run | 404, 409 |
| GET | `/reports` | List reports, newest first | |
| GET | `/reports/{id}` | Report with sources and checked claims | 404 |
| GET | `/reports/{id}/export?format=md\|pdf\|docx` | Download | 404, 422 |
| GET | `/usage` | Groq requests used today per model, runs left per depth | |
| GET | `/replay/{run_id}/stream?speed=&max_gap=` | SSE: a stored run with its timing, no API calls | 404 |

All built in Phase 3 and covered by `backend/tests/test_api_runs.py`.

## A run, step by step

The flow the frontend follows (sequence diagram: [05-run-sequence.png](../diagrams/05-run-sequence.png)):

```bash
API=http://localhost:8000/api

# 1. Start. Keep the run_id.
curl -s -X POST $API/runs -H "content-type: application/json" \
  -d '{"question": "How effective are heat pumps in cold climates?", "depth": "quick"}'
# {"run_id":"r_6f92189b09b0","status":"running","estimated_llm_calls":25,"replay":false}

# 2. Listen (keep this open in another terminal; it ends after run_done or run_error).
curl -N $API/runs/r_6f92189b09b0/stream

# 3. When the status is awaiting_answers, GET /runs/{id} shows pending.questions. Answer them.
curl -s -X POST $API/runs/r_6f92189b09b0/answers -H "content-type: application/json" \
  -d '{"answers": {"0": "Homeowners", "1": "Europe and North America", "2": "Since 2019"}}'

# 4. When the status is awaiting_plan, approve the plan (or send an edited one as "plan").
curl -s -X POST $API/runs/r_6f92189b09b0/plan -H "content-type: application/json" \
  -d '{"approved": true}'

# 5. After run_done, read and download the report.
curl -s $API/reports/rep_6f92189b09b0
curl -s -o report.pdf "$API/reports/rep_6f92189b09b0/export?format=pdf"
```

An SSE event on the wire:

```
id: 107
event: rate_limited
data: {"type": "rate_limited", "agent": "web_researcher", "instance": "F2", "model": "qwen/qwen3.8-27b", "wait_s": 47.6, "run_id": "r_6f92189b09b0", "ts": "2026-12-21T14:58:30.512Z"}
```

A refused run (`429`):

```json
{ "error": "quota", "message": "Not enough Groq requests left today for a Quick run. Try replay mode.", "runs_left": { "quick": 0, "standard": 0, "deep": 0 } }
```

## Status values

`running` (researching) → `awaiting_answers` → `running` → `awaiting_plan` → `running` → `writing` (Writer, Citation) → `reviewing` → `done`. Loops move the status back to `running` or `writing`. Ends: `done`, `failed`, `cancelled`.
