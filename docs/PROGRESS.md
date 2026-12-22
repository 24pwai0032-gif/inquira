# Progress

Newest note on top. Each note: what's done, what was tested, what's next, problems, real Groq calls.

## 2026-12-22 · Deployed

- **Done:** web app on Vercel at https://inquira-research.vercel.app, API on Render's free plan at https://inquira-api-128o.onrender.com/api (Docker from `main`, root `backend`). The Groq, Tavily and model settings are set on Render only; Vercel holds just `NEXT_PUBLIC_API_URL`. `DEPLOY.md` has the addresses and how to update each part.
- **Tested on the live addresses:** health, usage, 6 recorded reports in the library, a report page (24 citations, 11 references, score card), all three exports (valid PDF, DOCX, Markdown, with the CORS header), a replay to the end (0 Groq requests), 0 browser errors. One real Quick run through the UI ("How effective is solar-powered irrigation for small farmers in South Asia?"): 20 LLM calls, 192 s, review 0.78, all exports. A reload in the middle of it caught up with no gaps (events 1..54, then 1..75).
- **Next:** owner: backup video, "Team and ask" slide, rehearsal, friend test. Open the app 5 minutes before a pitch so the API is awake.
- **Problems:** the first Vercel build failed because my upload filter left out `tests/`, which a typed test file imports; fixed by uploading it. Render's log service was down for a while (the app was not affected). The free API's disk also resets when it wakes from sleep, so reports made on the server last until it next sleeps (now in `DEPLOY.md` and the README).
- **CI:** GitHub Actions now runs ruff, the 215 backend tests, lint, types, tests and a build on every push (`.github/workflows/ci.yml`). Its first runs found a rare stream race: a stream opened just as a run ended could stop before `run_done` (the browser recovered by reconnecting). `follow()` now reads the stored events once more before it closes; a test forces that timing.
- **Real Groq calls:** 20 (the live run). Tavily: a few searches.

## 2026-12-22 · After Phase 5 (model capacity, more evals)

- **Done:** the app now uses Groq's own request counts (read from response headers through the Groq SDK, which replaced langchain-groq), falls back through every tier, retries a used-up model now and then, and waits for a busy model when every fallback fails (D60, D61). The deck merges all result files. Only three models on the key suit the agents, so capacity comes from using them fully.
- **Tested:** 214 backend tests, including mocked tests of the real Groq client (respx). Real: one service call moved gpt-oss-20b from the app's "100 of 100 used" to Groq's 85; 4 new eval questions all pass (e02 0.86, e06 0.86, e09 0.89, e14 0.87), so 9 of 20 are judged, average 0.855. Citation accuracy on the four is 0.85 to 0.90, after D59.
- **Next:** the other 11 eval questions and a Deep run for replay, a few runs a day; deploy, video, rehearsal and the "Team and ask" slide are the owner's.
- **Problems:** the first try of the new client missed an `await` and 4 runs failed at their first call (4 requests); fixed with client tests. One e14 run failed when gpt-oss-120b hit its 200K tokens/day limit while Qwen was only busy, which led to D61 (unit-tested; the retry run did not need it).
- **Real Groq calls:** about 95 (4 finished runs 76, 4 judgements, the failed e14 run, 4 failed first calls, 4 checks). Tavily: 8 credits today.

## 2026-12-21 · Phase 5 (quality and pitch) · gate met except the rehearsal (owner)

- **Done:** 20-question eval set, LLM judge and HTTP eval runner that reuses stored runs; fixes from the evals (duplicate papers merge, low-trust domains dropped, Planner covers gaps and cost, accented names in PDFs, exports off the event loop, runner retries); demo-run seeding for hosts that wipe the disk; API and web Dockerfiles, docker-compose, `docs/DEPLOY.md`; README with screenshots; 3 sample PDFs; 9-slide HTML pitch deck (`docs/pitch/deck.html`). D52 to D58.
- **Tested:** 206 backend tests, ruff clean; frontend lint, types, 12 tests and `pnpm build` (standalone server smoke-tested). Evals: 5 of 20 judged, average 0.842, all pass, 100% valid markers (gate 0.75 met). Offline replay check passed (pitch run replayed in 31 s with outside hosts blocked, 0 Groq requests). A fresh database seeded from `demo/demo-runs.json` listed all 6 reports, replayed and exported with 0 Groq requests. Docker images not built locally.
- **Next (owner):** deploy (Render and Vercel, see DEPLOY.md), a Deep run for replay, backup video, rehearsal, the friend test, the "Team and ask" slide, the other 15 eval questions over the next days.
- **Problems:** gpt-oss-20b hit its 100 requests/day during the Standard run, so it took 12 minutes on Qwen fallback. The runner once dropped a run on a stale keep-alive connection (fixed, D58). The Planner fix lifted the pitch question's completeness but its citation accuracy fell to 0.70: the Citation Agent left an unsupported fact in place by saying nothing about it (fixed in code, D59, mocked tests only; the next real run confirms it). A paper excerpt carried its author's email, now removed on demo export.
- **Real Groq calls:** 75 (run A 26, run B 29, run C 14, 6 judge calls). Tavily: 182 credits used today across all phases, of 1,000 a month.

## 2026-12-21 · Phase 4 (frontend) · gate passed (friend test still to do)

- **Done:** night theme with one amber accent, Newsreader serif for reports; `lib/` (agents, types, api, sse, store, pure run-state reducer); landing with a looping replay; new research page (depth chips with times and runs left, audience, APA/IEEE); run page (clarify chips, editable plan review, fixed-position agent graph with parallel researchers and loop flashes, activity feed, sources panel, phase bar, cost meter, stop, replay with "Play again"); report page (contents, score card, citation hover cards, weak badges, references, PDF/DOCX/Markdown, how it was made); library; loading, empty, error and 404 states. Frontend README and diagram 8.
- **Tested:** 12 vitest tests on the reducer (one against a real 202-event run), 184 backend tests, lint, types and `pnpm build` clean. Screenshots checked at 1366×768 and 1920×1080 for every page. Gate: 1 real Quick run driven through the UI by `scripts/drive-run.mjs` (typed the question, tapped suggested answers, approved the plan, opened the report, downloaded all three exports); review 0.82, 27 sources, 37 citations; its replay used 0 API calls.
- **Next:** the "non-technical friend runs a Quick report" check is for a person to do. Then Phase 5: evals, Dockerfile and deploy notes, demo replays, README.
- **Problems:** the gate run found a real bug: after the clarifying answers, the questions came back instead of the plan review (fixed with `pauseForm`, D49, regression test). Screenshots found: a replay speed over 20 left the page waiting forever (speed is now capped and a lost stream shows "Reload"), `Date.now()` during prerender, names cut off in graph nodes, loop labels clipped, raw HTML in a search title, a 5-source citation card taller than the screen. All fixed (D45 to D51). The run's feed clock shows a 10 minute gap from the stuck pause, so Phase 5 should record fresh demo replays.
- **Real Groq calls:** 22 (gpt-oss-120b 5, gpt-oss-20b 14, qwen 3), one run. Tavily credits: 18. Paper Researcher pulled 5 findings, which confirms the Qwen cache-key fix (D39) in a real run.

## 2026-12-21 · Phase 3 (API and live stream) · gate passed

- **Done:** run, source, claim, report and event tables; `RunManager` (one task per run, events stored then streamed, resume and cancel); all 12 endpoints from `08-api-and-data.md`; SSE with stored events first and `Last-Event-ID`; quota check (429 with runs left); Markdown, PDF and DOCX exports; replay stream; paused runs survive a restart. API reference in `docs/api/`, run sequence diagram updated.
- **Tested:** 182 mocked tests pass, ruff clean. 17 API tests drive whole runs over HTTP (both pauses, edited plan, live stream through the pauses, reconnect, all exports opened with pypdf and python-docx, replay, quota 429, cancel, 404/409/422, a failing run, a restart while paused). Gate: 3 real Quick runs driven only through the API, 199, 180 and 202 SSE events with no gaps, every marker in the stored sources, all three files downloaded and opened (PDF checked by eye), replay of a stored run used 0 Groq requests.
- **Next:** Phase 4, the frontend (live agent graph, activity feed, sources panel, plan review, report view).
- **Problems:** the gate exposed that Qwen returns empty findings under `json_schema`, which explains most of the empty research since Phase 2; fixed with JSON mode for Qwen (D39), and the Paper Researcher went from 0 to 7 findings. The cache-key part of that fix is unit-tested only (the phase's 3 real runs were used); the first real run in Phase 4 will confirm it. Smart App Control blocks the `uvicorn.exe` launcher, so the server runs as `python -m uvicorn`. Semantic Scholar still answers 429 without a key.
- **Real Groq calls:** 65 (gpt-oss-120b 15, qwen 14 plus 5 diagnostic, gpt-oss-20b 31). Tavily credits: 40.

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
| 3 | 65 | 40 |
| 4 | 22 | 18 |
| 5 | 75 | see note |
