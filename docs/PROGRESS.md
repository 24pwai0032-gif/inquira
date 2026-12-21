# Progress

Newest note on top. Each note: what's done, what was tested, what's next, problems, real Groq calls.

## 2026-12-21 · Phase 2 (full agent team) · gate passed

- **Done:** Clarifier and plan review pauses (separate nodes), SQLite checkpoints, Paper Researcher (arXiv, Semantic Scholar), Source Evaluator with domain rules and LLM scores, Analyst, Fact-Checker, Citation Agent (code checks markers and formats APA/IEEE references), Reviewer, Supervisor with loop caps and a call budget, CLI that answers the pauses (`--yes` to skip them).
- **Tested:** 154 mocked tests pass, ruff clean. Both loops fire and stop at 2 in tests; invented ids never reach a report; a paused run resumes from a fresh SQLite connection. Gate: 3 real Quick runs (one answering both pauses), every marker pointed to a stored source (26, 34, 37), research loop fired twice and revise loop once in real runs; review scores 0.68, 0.81, 0.89.
- **Next:** Phase 3, the API and live stream (runs, answers, plan, SSE, exports, replay).
- **Problems:** run 1 exposed empty research leading to invented claims (fixed, D37). Semantic Scholar's public pool returned 429 all day, so papers added nothing (D35: a free key should fix it). Quick runs take 2 to 4.5 min, mostly waiting for per-minute token windows; the pitch should use replay.
- **Real Groq calls:** 60 (gpt-oss-120b 16, qwen 15, gpt-oss-20b 29). Tavily credits: 42.

## 2026-12-21 · Phase 1 (core pipeline in the terminal) · gate passed

- **Done:** all agent schemas, LLM service (per-model RPM/TPM/OTPM limiter, 429 handling, fallback and spill-over, daily usage, response cache, schema retry), search tools (Tavily, DuckDuckGo fallback, search cache), Planner, Web Researcher (parallel with `Send`), Source Evaluator (IDs only for now), Writer, and `python -m app.cli`.
- **Tested:** 95 mocked tests pass, ruff clean. Gate: 3 real Quick runs on different topics gave readable reports, no rate-limit crash, every `[S#]` marker pointed to a stored source (20, 43 and 22 markers). 5 LLM calls and about 15 s per Quick run.
- **Next:** Phase 2, the full agent team: Clarifier and plan pauses, Paper Researcher, real Source Evaluator, Analyst, Fact-Checker, Citation Agent, Reviewer, Supervisor, both loops capped at 2.
- **Problems:** Qwen allows only 1,000 output tokens/min (found through a 429, fixed by D25 and D24). Reports still lean on SEO blog sources, contain some uncited sentences and one misattributed study (a Sri Lanka study described as Pakistani); these are exactly the Source Evaluator, Citation Agent and Fact-Checker jobs in Phase 2.
- **Real Groq calls:** 15 accepted (gpt-oss-120b 6, gpt-oss-20b 5, qwen 4) plus a few rejected 429s in run 1. Tavily credits: 33.

## 2026-12-21 · Phase 0 (setup) · gate passed

- **Done:** git repo, folder skeleton, backend (uv, Python 3.12, settings for every `.env` var, `/api/health`), frontend (Next.js 16.5, Tailwind 4, ESLint, shadcn/ui Radix Nova, local Geist fonts), VS Code fixes, 6 Mermaid diagrams with PNGs, OpenAPI export, `check_groq.py` and `check_tavily.py`, keys in `.env`, pnpm 12.30.1 installed for the user.
- **Tested:** 15 backend tests pass, ruff clean, `pnpm lint` and `pnpm build` pass. Gate: all 3 Groq tiers replied (`gpt-oss-120b`, `gpt-oss-20b`, `qwen/qwen3.8-27b`), Tavily key valid (0 of 1,000 credits used), uvicorn and `pnpm dev` both served pages when started the way the launch configs start them.
- **Next:** Phase 1, the core pipeline in the terminal.
- **Problems:** `llama-3.1-8b-instant` is no longer offered, small tier is Qwen (D20). Real limits are 100 requests/day and 8K tokens/min per model, so a Quick run must stay well under 100 calls per model. Ports 3000 and 8000 are used by other apps on this machine: stop them before the Full stack launch.
- **Real Groq calls:** 3 (gate check). Tavily credits: 0.

| Phase | Real Groq calls | Tavily credits |
| --- | --- | --- |
| 0 | 3 | 0 |
| 1 | 15 | 33 |
| 2 | 60 | 42 |
