# 07. Folder structure

One repository, two separate apps. Each agent gets its own file, each prompt its own Markdown file.

```text
inquira/
├── CLAUDE.md
├── README.md
├── inquira.code-workspace
├── docker-compose.yml
├── .gitignore
├── .vscode/
│   ├── extensions.json
│   ├── settings.json
│   ├── launch.json
│   └── tasks.json
├── docs/
│   ├── 01-overview.md ... 15-sources.md
│   └── pitch/                       # deck, demo video, screenshots
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py                  # FastAPI app, CORS, routers, startup (db init)
│   │   ├── cli.py                   # run the pipeline in the terminal
│   │   ├── core/
│   │   │   ├── config.py            # Settings from .env: keys, model tiers, limits, caps
│   │   │   ├── domains.py           # domain trust rules for the Source Evaluator
│   │   │   └── logging.py
│   │   ├── api/
│   │   │   ├── runs.py              # POST /runs, answers, plan, GET /runs/{id}
│   │   │   ├── stream.py            # GET /runs/{id}/stream (SSE)
│   │   │   ├── reports.py           # list, get, export
│   │   │   └── usage.py             # GET /usage (quota left today)
│   │   ├── graph/
│   │   │   ├── state.py             # ResearchState
│   │   │   ├── builder.py           # build + compile graph with checkpointer
│   │   │   ├── routing.py           # fan-out, after_analysis, after_review, budget
│   │   │   └── runner.py            # start/resume runs, relay stream to DB + queue
│   │   ├── agents/
│   │   │   ├── base.py              # shared runner: prompt, model, limiter, cache, schema, retry
│   │   │   ├── clarifier.py
│   │   │   ├── planner.py
│   │   │   ├── web_researcher.py
│   │   │   ├── paper_researcher.py
│   │   │   ├── source_evaluator.py
│   │   │   ├── analyst.py
│   │   │   ├── fact_checker.py
│   │   │   ├── writer.py
│   │   │   ├── citation.py
│   │   │   ├── reviewer.py
│   │   │   ├── supervisor.py
│   │   │   └── publish.py           # plain code: save report, trigger export
│   │   ├── prompts/                 # one .md system prompt per agent
│   │   ├── schemas/
│   │   │   ├── agents.py            # agent output models
│   │   │   ├── api.py               # request/response models
│   │   │   └── events.py            # SSE event models
│   │   ├── tools/
│   │   │   ├── tavily.py
│   │   │   ├── duckduckgo.py
│   │   │   ├── arxiv.py
│   │   │   └── semantic_scholar.py
│   │   ├── services/
│   │   │   ├── llm.py               # model factory, rate limiter, 429 handling, fallback
│   │   │   ├── cache.py             # LLM response cache
│   │   │   ├── usage.py             # daily usage counters
│   │   │   ├── events.py            # emit() via LangGraph stream writer, per-run queues
│   │   │   ├── replay.py            # replay a stored run
│   │   │   └── export.py            # md, pdf, docx
│   │   └── db/
│   │       ├── models.py            # Run, Source, Claim, Report, AgentEvent, ModelUsage, LLMCache
│   │       └── session.py
│   ├── evals/
│   │   ├── queries.jsonl            # 20 test questions
│   │   ├── judge.py                 # LLM-as-judge rubric
│   │   └── run.py                   # run all, write results/<date>.json
│   └── tests/
│       ├── test_schemas.py
│       ├── test_routing.py
│       ├── test_citation_checker.py
│       ├── test_rate_limiter.py
│       └── test_api.py
└── frontend/
    ├── package.json
    ├── .env.local.example
    ├── next.config.ts
    ├── app/
    │   ├── layout.tsx
    │   ├── globals.css
    │   ├── page.tsx                 # landing
    │   ├── new/page.tsx             # ask a question
    │   ├── run/[id]/page.tsx        # clarify, plan review, live run
    │   ├── report/[id]/page.tsx     # finished report
    │   └── library/page.tsx         # past reports
    ├── components/
    │   ├── agent-graph/             # React Flow graph, AgentNode, animated edges
    │   ├── activity-feed/
    │   ├── sources-panel/
    │   ├── plan-review/
    │   ├── clarify-chips/
    │   ├── report-viewer/           # TOC, CitationHoverCard, FactBadge, ScoreCard
    │   ├── usage-meter/             # runs left today
    │   └── ui/                      # shadcn components
    └── lib/
        ├── api.ts                   # typed API client
        ├── sse.ts                   # useRunStream hook
        ├── store.ts                 # Zustand run store
        ├── agents.ts                # agent names, icons, colours, graph layout
        └── types.ts                 # mirrors backend schemas
```
