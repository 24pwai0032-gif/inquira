# 11. Roadmap and tasks

Six phases, about four weeks part-time. Backend first: a working pipeline in the terminal proves the idea before any UI exists. **Do not start a phase until the previous gate passes.** Tick tasks as they are done.

Open question: the actual pitch date, which decides how much stretch work fits.

## Phase 0: Setup (days 1 to 2)

- [x] Create the repo with the structure in `07-folder-structure.md` (empty files are fine)
- [x] `backend/pyproject.toml` with dependencies from `06-tech-stack.md`; `uv sync` works
- [x] `app/core/config.py` with `pydantic-settings`, reading every variable in `.env.example`
- [x] FastAPI app with `/api/health`
- [x] `frontend/` created with Next.js (App Router, TS, Tailwind, ESLint), shadcn/ui initialised
- [x] `.vscode/` files and `inquira.code-workspace` in place; Full stack launch works
- [x] Free keys created: Groq, Tavily. Real model IDs and limits copied from the Groq console into `.env`
- [x] `.gitignore` covers `.env`, `*.db`, `.venv`, `node_modules`, `.next`

**Gate:** both apps start from VS Code, `/api/health` returns ok, a 5-line script gets a reply from each Groq model in `.env`.

## Phase 1: Core pipeline in the terminal (week 1)

- [x] `schemas/agents.py` with all models from `04-agents.md`
- [x] `services/llm.py`: model factory per tier, per-model rate limiter (RPM + TPM), 429 retry, fallback tier
- [x] `services/cache.py` and `services/usage.py` with SQLite tables
- [x] `agents/base.py`: prompt loading, structured output, validate + one retry, token logging
- [x] `tools/tavily.py` and `tools/duckduckgo.py` with a shared `search(query, depth) -> list[RawResult]`
- [x] `graph/state.py` and a minimal graph: Planner → Web Researcher (fan-out with `Send`) → Writer
- [x] `app/cli.py`: run a question, print the plan, the sources and the report in the terminal
- [x] Measure real LLM calls and time for a Quick run; update the budget table in `05-free-tier-groq.md`

**Gate:** 3 test questions give readable reports in the terminal, no rate-limit crash, calls per Quick run measured.

## Phase 2: Full agent team (week 2)

- [x] Clarifier with `interrupt()`; CLI asks the questions in the terminal
- [x] Planner with plan review `interrupt()`; CLI shows plan and accepts "y" or edits
- [x] SQLite checkpointer; resume with `Command(resume=...)`
- [x] Paper Researcher with `tools/arxiv.py` and `tools/semantic_scholar.py`
- [x] Source Evaluator with `core/domains.py` rules and final `S#` IDs
- [x] Analyst plus `routing.after_analysis` research-more loop (cap 2)
- [x] Fact-Checker; unsupported claims dropped and logged
- [x] Writer with `[S#]` markers and revision mode
- [x] Citation Agent: code marker checker + LLM fixes + APA/IEEE references
- [x] Reviewer plus `routing.after_review` revise loop (cap 2)
- [x] Supervisor budget rules in `routing.py`
- [x] Unit tests: routing, citation checker, rate limiter, schemas

**Gate:** every citation in 5 test reports points to a stored source; both loops fire at least once in testing and stop at the cap.

## Phase 3: API and live stream (week 2)

- [x] `db/models.py` and `session.py`
- [x] `services/events.py`: `emit()` through LangGraph stream writer
- [x] `graph/runner.py`: background task per run, stream to DB + per-run queue
- [x] Endpoints from `08-api-and-data.md`: runs, answers, plan, cancel, stream, reports, export, usage
- [x] Quota check before starting a run (429 with runs left)
- [x] `services/export.py`: Markdown, PDF, DOCX
- [x] `services/replay.py` and `/replay/{run_id}/stream`
- [x] API tests with httpx `AsyncClient`

**Gate:** a full run driven only through the API (Thunder Client), with events visible in the SSE stream and all three export formats opening correctly.

## Phase 4: Frontend (week 3)

- [x] Design tokens, fonts, dark theme, `lib/agents.ts` (names, icons, colours, node positions)
- [x] `lib/api.ts`, `lib/types.ts`, `lib/store.ts`, `lib/sse.ts`
- [x] Landing page with replay preview
- [x] New research page with depth chips and usage meter
- [x] Run page: clarify chips, plan review, live run (graph, feed, sources, progress, cost meter)
- [x] Report page: TOC, score card, citation hover cards, fact badges, references, export
- [x] Library page
- [x] Error, empty and loading states everywhere
- [x] Check on a 1366×768 screen and on a projector-like 1920×1080

**Gate:** a non-technical friend can run a Quick report without help, and the live run looks smooth.
Passed 2026-12-21 for the live run (one real Quick run driven through the UI, screenshots at both sizes);
the friend test is still to be done by a person.

## Phase 5: Quality and pitch (week 4)

- [x] 20-question eval set and judge (`12-evals.md`); record baseline scores (9 of 20 judged so far)
- [x] Fix prompts based on the worst 5 results; re-run and record new scores
- [x] Deploy frontend and backend; test on the deployed URLs (https://inquira-research.vercel.app, see `DEPLOY.md`)
- [ ] Record 3 good runs for replay mode, one per depth
- [ ] Record a 2 to 3 minute backup demo video
- [x] Export 3 sample reports as PDF
- [x] README with screenshots, architecture diagram, setup steps
- [ ] Pitch deck (8 to 10 slides) and rehearse the script in `14-pitch.md` twice

**Gate:** eval average ≥ 0.75, a full rehearsal with no failures, replay mode tested offline.

## Stretch goals (only after Phase 5 gate)

- [ ] Follow-up chat over a finished report, grounded on its sources
- [ ] Upload your own PDFs as extra sources
- [ ] Urdu output option
- [ ] Shareable read-only report link
- [ ] Re-run one section with more depth
- [ ] Search across past reports in the Library
