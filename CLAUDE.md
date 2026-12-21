# CLAUDE.md

Instructions for Claude Code when working in this repository. Read this file first, then the spec files in `docs/` that the current task touches.

## What we are building

**Inquira** (working name): a Multi-Agent Research Report Generator. A user asks one research question. A team of 10 specialised AI agents plus a Supervisor plans the research, searches the web and academic papers in parallel, checks sources and facts, writes a report, attaches a citation to every claim, and reviews the result. The user watches every agent work live in the browser and downloads the report as Markdown, PDF or DOCX.

It is a product MVP that will be pitched live, so two things matter as much as correctness:
1. The live agent view must look polished and work every time.
2. Every agent must be used for a real reason, with a clear contract.

## Hard constraints

- **No paid API keys.** All LLM calls go through the **Groq free tier**. Search uses the Tavily free plan with DuckDuckGo (`ddgs`, no key) as fallback. Papers come from arXiv and Semantic Scholar (free).
- Groq free limits are tight and **per model** (example from Groq's docs: 10 requests/min, 100 requests/day, 8K tokens/min for `openai/gpt-oss-120b`). Read `docs/05-free-tier-groq.md` before writing any LLM code.
- Never put an API key in the frontend. Never commit `.env`.
- Every agent returns a Pydantic model. No free-text hand-offs between agents.
- Tools (search, paper lookup, page extract) are called by plain Python code. Do **not** use LLM tool calling. The LLM only reads tool results.
- The Citation Agent may only cite source IDs that already exist in state. Never invent sources.
- The Writer may only use claims the Fact-Checker marked `supported` (or `weak`, with a badge).
- Both loops (research-more, revise) are capped at 2 rounds.

## Repository layout

```
inquira/
├── CLAUDE.md                 # this file
├── README.md
├── docs/                     # the full spec, numbered in reading order
├── backend/                  # Python 3.12, FastAPI, LangGraph
├── frontend/                 # Next.js (App Router), TypeScript, Tailwind
├── .vscode/
├── inquira.code-workspace
└── docker-compose.yml
```

Full tree: `docs/07-folder-structure.md`.

## Spec files (read the ones your task touches)

| File | Read when |
| --- | --- |
| `docs/01-overview.md` | Any task, for context |
| `docs/02-research.md` | Changing agent design or orchestration |
| `docs/03-architecture.md` | Touching the graph, state, routing or streaming |
| `docs/04-agents.md` | Writing or changing any agent |
| `docs/05-free-tier-groq.md` | Any LLM call, rate limiting, caching |
| `docs/06-tech-stack.md` | Adding a dependency |
| `docs/07-folder-structure.md` | Creating files |
| `docs/08-api-and-data.md` | Backend endpoints, SSE events, database |
| `docs/09-frontend-ui.md` | Any frontend work |
| `docs/10-vscode-setup.md` | Editor and run configs |
| `docs/11-roadmap-and-tasks.md` | Picking the next task |
| `docs/12-evals.md` | Quality measurement |
| `docs/13-risks.md` | Reliability and demo safety |
| `docs/14-pitch.md` | Demo flow the product must support |
| `backend/app/prompts/*.md` | The system prompt for each agent |

## How to work

- Follow the phases in `docs/11-roadmap-and-tasks.md` in order. Do not start a phase until the previous phase's gate passes.
- Build the backend pipeline as a CLI first (`uv run python -m app.cli "question"`), then the API, then the frontend.
- Small commits, one feature each. Commit message style: `feat(agents): add source evaluator`.
- After each task: run lint and tests, then tick the task in `docs/11-roadmap-and-tasks.md`.
- When something in the spec is unclear or wrong, say so and propose a fix instead of guessing silently.
- Library APIs change. Before using LangGraph, langchain-groq, Tavily or Next.js APIs, check the installed version's docs instead of relying on memory.

## Commands

Backend (from `backend/`):

```bash
uv sync                                   # install
uv run uvicorn app.main:app --reload      # API on :8000
uv run python -m app.cli "your question"  # run the pipeline in the terminal
uv run pytest                             # tests
uv run ruff check . && uv run ruff format .
uv run python -m evals.run                # eval set (uses API quota, run rarely)
```

Frontend (from `frontend/`):

```bash
pnpm install
pnpm dev          # app on :3000
pnpm lint
pnpm build
```

## Code style

- Python: type hints everywhere, async for I/O, Pydantic v2 models, Ruff for lint and format, line length 100.
- One agent per file in `backend/app/agents/`. Each agent is a small async function `async def run(state, config) -> dict` that returns only the state keys it owns.
- Prompts live in `backend/app/prompts/<agent>.md`, loaded at runtime. No long prompt strings inside Python files.
- Model names, limits and loop caps come from `app/core/config.py` (read from `.env`). No hard-coded model IDs in agent files.
- TypeScript: strict mode, functional components, server components by default, `"use client"` only where needed.
- Writing style for all user-facing text: plain, specific, friendly. No em dashes. No corporate buzzwords.
