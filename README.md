# Inquira

[![CI](https://github.com/24pwai0032-gif/inquira/actions/workflows/ci.yml/badge.svg)](https://github.com/24pwai0032-gif/inquira/actions/workflows/ci.yml) [![Live demo](https://img.shields.io/badge/live%20demo-inquira--research.vercel.app-f2b544)](https://inquira-research.vercel.app)

**Ask one question, get a report you can actually cite, and see exactly how the agents built it.**

Inquira is a multi-agent research report generator. Ten specialised AI agents and a Supervisor plan the research, search the web and academic papers in parallel, judge sources, check facts, write the report, attach a citation to every claim and review the result. You watch them work live, approve the plan before they start, and download the finished report.

It runs entirely on free tiers: Groq for the language models, Tavily and DuckDuckGo for web search, arXiv and Semantic Scholar for papers.

**Try it:** https://inquira-research.vercel.app. The API sleeps when nobody uses it, so the first load can take about a minute. The recorded reports are always there; reports you make on the live site last until the API next sleeps, so download the ones you want to keep.

![The live run: agents, activity and sources, with the research loop firing](docs/images/live-run.png)

## What it does

| Step | What you see |
| --- | --- |
| Ask | A question, a depth (Quick about 3 min, Standard about 6, Deep about 10), the audience and APA or IEEE. The page shows how many runs today's free quota still allows. |
| Clarify | The Clarifier asks 2 or 3 short questions, each with one-tap answers. |
| Approve the plan | The Planner's sub-questions and outline, editable: change the wording, remove or add a sub-question, choose which ones also search papers, reorder sections. |
| Watch | A fixed agent graph that lights up as agents work (researchers run in parallel), an activity feed in plain words, sources arriving with credibility bars, the phase, and a cost meter with LLM calls, tokens and time. Rate-limit waits show a countdown. The two quality loops (research more, revise) flash when they fire. |
| Read | A light report view with contents, a score card from the Reviewer, numbered citations with hover cards showing the source and its excerpt, weak-support badges, references, and "how this report was made". |
| Export | Markdown, PDF and DOCX. |

| Clarify | Plan review | Report |
| --- | --- | --- |
| ![Clarifying questions](docs/images/clarify.png) | ![Plan review](docs/images/plan-review.png) | ![Report with a citation card](docs/images/report.png) |

Sample reports: [heat pumps in cold climates](docs/samples/heat-pumps-in-cold-climates.pdf), [four-day work week](docs/samples/four-day-work-week.pdf), [AI tutors and student learning](docs/samples/ai-tutors-and-student-learning.pdf).

## The agent team

| # | Agent | Job | Model tier |
| --- | --- | --- | --- |
| 1 | Clarifier | Asks 2 or 3 questions to pin down scope and audience | medium |
| 2 | Planner | Writes the brief, sub-questions and report outline | large |
| 3 | Web Researcher | Searches the web for each sub-question, in parallel | small |
| 4 | Paper Researcher | Finds papers on arXiv and Semantic Scholar | small |
| 5 | Source Evaluator | Scores sources, drops weak and duplicate ones | small |
| 6 | Analyst | Finds themes, contradictions and gaps | large |
| 7 | Fact-Checker | Checks key claims against the source text | medium |
| 8 | Writer | Writes each section from checked claims only | large |
| 9 | Citation Agent | Ties every claim to a stored source; code checks every marker | medium |
| 10 | Reviewer | Scores the report and sends it back if needed | large |
| S | Supervisor | Routes both loops (each capped at 2) and enforces the call budget | medium |

Every agent returns a Pydantic model. Search and paper tools are plain Python, not LLM tool calls. The Citation Agent can only cite source ids that exist in the run, and the Writer can only use claims the Fact-Checker marked supported (or weak, with a badge).

![Agent graph](docs/diagrams/03-agent-graph.png)

More diagrams (system context, containers, run states, the run sequence, data model, one LLM call, the frontend's live view) are in [docs/diagrams](docs/diagrams/README.md).

## Quality

An LLM judge (the large model, one call per report) scores each report on factual accuracy, citation accuracy, completeness, source quality and tool efficiency, next to code checks: valid citation markers, LLM calls, time and sources kept. See [docs/12-evals.md](docs/12-evals.md) for the set and the results so far.

Every citation marker in every judged report points to a stored source (100%).

## Quick start

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 20 or newer, pnpm. Free keys: [Groq](https://console.groq.com/keys) (required) and [Tavily](https://app.tavily.com) (optional: DuckDuckGo is the fallback).

```bash
# 1. Keys
cp backend/.env.example backend/.env   # fill in GROQ_API_KEY and TAVILY_API_KEY

# 2. API on http://localhost:8000
cd backend
uv sync
uv run python -m uvicorn app.main:app --reload

# 3. Web app on http://localhost:3000 (new terminal)
cd frontend
cp .env.local.example .env.local
pnpm install
pnpm dev
```

With `SEED_DEMO_RUNS=true` (the default in `.env.example`) a new database gets the recorded demo runs, so the library has reports and replays work before you spend any quota.

In VS Code, open `inquira.code-workspace` and run the **Full stack** launch config to start both.

Or with Docker: `docker compose up --build` (keys are read from `backend/.env`).

On Windows, start the API with `python -m uvicorn` as above: Smart App Control can block the `uvicorn.exe` launcher.

## Free-tier limits and replay

Groq's free tier allows about 100 requests a day per model, and a Quick run takes about 20 to 26 requests spread over three models, so a key gives roughly 5 Quick runs a day. The API checks the quota before a run starts and tells you how many runs are left. Responses are cached, rate limits are respected per model, and a busy model hands work to another one.

**Replay** plays a recorded run back with its real timing, without any API call: open `/run/<id>?replay=1`, or set `REPLAY_MODE=true` to make every new run a replay. Use it for demos and when the quota is gone.

## Commands

| Where | Command | What it does |
| --- | --- | --- |
| backend | `uv run pytest` | Tests (no network: every API is faked) |
| backend | `uv run ruff check . && uv run ruff format .` | Lint and format |
| backend | `uv run python -m app.cli "your question"` | One run in the terminal |
| backend | `uv run python -m evals.run --judge-only` | Judge finished reports from the eval set (uses a few requests) |
| backend | `uv run python -m evals.run --limit 5` | Run and judge eval questions (uses real quota) |
| backend | `uv run python scripts/export_demo_runs.py <run ids>` | Save runs for replay on a fresh deploy |
| frontend | `pnpm lint`, `pnpm test`, `pnpm build` | Lint, reducer tests, production build |
| frontend | `node scripts/shots.mjs ...` | Screenshots with the installed Chrome |

## Deploy

Web app on Vercel, API in Docker on Render (both free). Live at https://inquira-research.vercel.app, with the API at https://inquira-api-128o.onrender.com/api. Step by step, with the free-plan gotchas and how to update each part: [docs/DEPLOY.md](docs/DEPLOY.md).

## Repository

```
backend/    FastAPI, LangGraph agents (app/agents), prompts (app/prompts), tools, SQLite, evals
frontend/   Next.js app: landing, new research, live run, report, library
docs/       the spec (01 to 15), decisions, progress, API reference, diagrams, deploy notes
.github/    CI: lint, tests and a production build on every push and pull request
```

## Docs

The spec is in [`docs/`](docs/), numbered in reading order. Start with [`docs/01-overview.md`](docs/01-overview.md) and [`docs/03-architecture.md`](docs/03-architecture.md). Choices made while building are in [`docs/DECISIONS.md`](docs/DECISIONS.md), progress notes in [`docs/PROGRESS.md`](docs/PROGRESS.md), and the API reference in [`docs/api/`](docs/api/README.md).

## Presentation

A 12-slide presentation by Ali Paracha, with speaker notes: [PowerPoint](docs/pitch/inquira-presentation-ali-paracha.pptx) (editable, opens in PowerPoint or Google Slides) and [PDF](docs/pitch/inquira-presentation-ali-paracha.pdf) (for presenting from any browser). The five-minute demo script is in [`docs/14-pitch.md`](docs/14-pitch.md).
