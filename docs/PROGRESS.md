# Progress

Newest note on top. Each note: what's done, what was tested, what's next, problems, real Groq calls.

## 2026-12-21 · Phase 0 (setup) · waiting on keys

- **Done:** git repo, folder skeleton, backend (uv, Python 3.12, settings for every `.env` var, `/api/health`), frontend (Next.js 16.5, Tailwind 4, ESLint, shadcn/ui Radix Nova, local Geist fonts), VS Code fixes, 6 Mermaid diagrams with PNGs, OpenAPI export, `scripts/check_groq.py`.
- **Tested:** 15 backend tests pass (config, CORS, health, network guard); ruff clean; `uvicorn` served `/api/health` and `/docs`; `pnpm lint` and `pnpm build` pass; `next dev` served the page.
- **Next:** you add keys to `backend/.env`, then `uv run python scripts/check_groq.py` closes the gate (3 Groq requests). Then Phase 1.
- **Problems:** pnpm is not installed system-wide (needed for `pnpm dev` and the Full stack launch). Ports 3000 and 8000 are taken by other apps on this machine. `uuid-utils` pinned for Smart App Control (D3).
- **Real Groq calls:** 0 this phase.

| Phase | Real Groq calls |
| --- | --- |
| 0 | 0 |
