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

| Method | Path | Status |
| --- | --- | --- |
| GET | `/health` | Built (Phase 0) |
| POST | `/runs` | Phase 3 |
| GET | `/runs/{id}` | Phase 3 |
| GET | `/runs/{id}/stream` | Phase 3 (SSE) |
| POST | `/runs/{id}/answers` | Phase 3 |
| POST | `/runs/{id}/plan` | Phase 3 |
| POST | `/runs/{id}/cancel` | Phase 3 |
| GET | `/reports` | Phase 3 |
| GET | `/reports/{id}` | Phase 3 |
| GET | `/reports/{id}/export?format=md\|pdf\|docx` | Phase 3 |
| GET | `/usage` | Phase 3 |
| GET | `/replay/{run_id}/stream` | Phase 3 (SSE) |

### GET /health

```json
{ "status": "ok", "version": "0.1.0" }
```
