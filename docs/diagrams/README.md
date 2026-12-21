# Diagrams

Mermaid sources (`.mmd`) with rendered PNGs. The sources are the truth: edit them, then re-render.

| # | Diagram | Shows |
| --- | --- | --- |
| 1 | [System context](01-system-context.png) | Who uses Inquira and which free services it calls |
| 2 | [Containers](02-containers.png) | Frontend, API, graph runner, services, the two SQLite files |
| 3 | [Agent graph](03-agent-graph.png) | The LangGraph workflow, both human pauses and both capped loops |
| 4 | [Run status](04-run-status.png) | The `status` values a run moves through (`docs/08-api-and-data.md`) |
| 5 | [Run sequence](05-run-sequence.png) | One run through the API as built (Phase 3): quota check, SSE with stored events first, pauses, resumes, reconnect, replay |
| 6 | [Data model](06-data-model.png) | SQLite tables (SQLModel) |
| 7 | [LLM call](07-llm-call.png) | One agent LLM call: cache, routing, spill-over, limits, 429 handling, validation retry |
| 8 | [Frontend run view](08-frontend-run-view.png) | The run page as built (Phase 4): SSE into a per-run store, the panels, and how a pause form is chosen (D49) |

The agent graph includes two choices from [DECISIONS.md](../DECISIONS.md): the human pauses are separate
nodes (D15), and source IDs are unique per run, so `source` has a composite key (D18).

## Agent graph

![Agent graph](03-agent-graph.png)

## Containers

![Containers](02-containers.png)

## Re-render

mermaid-cli needs a Chromium browser. On this machine it uses the installed Chrome, so nothing is downloaded:

```bash
# puppeteer.json: {"executablePath": "C:/Program Files/Google/Chrome/Application/chrome.exe", "headless": true}
PUPPETEER_SKIP_DOWNLOAD=1 pnpm dlx @mermaid-js/mermaid-cli@12.2.0 \
  -i 03-agent-graph.mmd -o 03-agent-graph.png -p puppeteer.json -b white -s 2
```

Theme used: `{"theme": "neutral"}` passed with `-c`.
