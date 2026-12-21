# Inquira

**Ask one question, get a report you can actually cite, and see exactly how the agents built it.**

Inquira is a multi-agent research report generator. Ten specialised AI agents plan the research, search the web and academic papers in parallel, judge sources, check facts, write the report, attach a citation to every claim and review the result. You watch them work live, approve the plan before they start, and download the finished report.

Runs entirely on free tiers: Groq for the LLMs, Tavily and DuckDuckGo for web search, arXiv and Semantic Scholar for papers.

## Features

- Clarifying questions and an editable research plan you approve before any research starts
- Live agent graph that lights up as each agent works, with an activity feed
- Live sources panel with credibility scores
- Cited report with hover cards that show the source snippet
- Fact-check badges on key claims
- Quality score from a Reviewer agent
- Export to Markdown, PDF and DOCX

## The agent team

| # | Agent | Job |
| --- | --- | --- |
| 1 | Clarifier | Asks 2 to 3 questions to pin down scope and audience |
| 2 | Planner | Writes the brief, sub-questions and report outline |
| 3 | Web Researcher | Searches the web for each sub-question, in parallel |
| 4 | Paper Researcher | Finds academic papers |
| 5 | Source Evaluator | Scores sources and removes weak ones |
| 6 | Analyst | Finds themes, contradictions and gaps |
| 7 | Fact-Checker | Checks key claims against source text |
| 8 | Writer | Writes each section from verified claims |
| 9 | Citation Agent | Links every claim to its source |
| 10 | Reviewer | Scores the report and sends it back if needed |
| S | Supervisor | Routes the loops, enforces caps and budget |

## Quick start

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 20+, pnpm.

```bash
# 1. Keys (all free): Groq and Tavily
cp backend/.env.example backend/.env   # then fill in GROQ_API_KEY and TAVILY_API_KEY

# 2. Backend
cd backend
uv sync
uv run uvicorn app.main:app --reload

# 3. Frontend (new terminal)
cd frontend
cp .env.local.example .env.local
pnpm install
pnpm dev
```

Open http://localhost:3000.

In VS Code, open `inquira.code-workspace` and run the **Full stack** launch config to start both.

## Docs

The full spec is in [`docs/`](docs/), numbered in reading order. Start with [`docs/01-overview.md`](docs/01-overview.md) and [`docs/03-architecture.md`](docs/03-architecture.md).
