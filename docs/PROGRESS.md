# Progress

Newest note on top. Each note: what's done, what was tested, what's next, problems, real Groq calls.

## 2026-12-21 · Phase 0 (setup) · gate passed

- **Done:** git repo, folder skeleton, backend (uv, Python 3.12, settings for every `.env` var, `/api/health`), frontend (Next.js 16.5, Tailwind 4, ESLint, shadcn/ui Radix Nova, local Geist fonts), VS Code fixes, 6 Mermaid diagrams with PNGs, OpenAPI export, `check_groq.py` and `check_tavily.py`, keys in `.env`, pnpm 12.30.1 installed for the user.
- **Tested:** 15 backend tests pass, ruff clean, `pnpm lint` and `pnpm build` pass. Gate: all 3 Groq tiers replied (`gpt-oss-120b`, `gpt-oss-20b`, `qwen/qwen3.8-27b`), Tavily key valid (0 of 1,000 credits used), uvicorn and `pnpm dev` both served pages when started the way the launch configs start them.
- **Next:** Phase 1, the core pipeline in the terminal.
- **Problems:** `llama-3.1-8b-instant` is no longer offered, small tier is Qwen (D20). Real limits are 100 requests/day and 8K tokens/min per model, so a Quick run must stay well under 100 calls per model. Ports 3000 and 8000 are used by other apps on this machine: stop them before the Full stack launch.
- **Real Groq calls:** 3 (gate check). Tavily credits: 0.

| Phase | Real Groq calls | Tavily credits |
| --- | --- | --- |
| 0 | 3 | 0 |
