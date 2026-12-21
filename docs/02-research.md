# 02. Research: how deep research systems are built

The proven pattern is **orchestrator plus workers**: a lead agent plans, spawns focused sub-agents that search in parallel, then a separate step attaches citations. Inquira follows that pattern and adds a fact-check step and a review loop.

## What existing products do

OpenAI, Anthropic, Perplexity and Google all ship deep research products. LangChain's open-source **Open Deep Research** (built on LangGraph) runs: clarify the request, write a research brief, run researcher sub-graphs in parallel, write the final report. It supports Tavily search and MCP servers.

## Lessons from Anthropic's multi-agent research system

- Give each sub-agent a clear objective, output format, allowed tools and boundaries. Vague tasks caused duplicate work.
- Scale effort to the question: simple queries need 1 agent with 3 to 10 tool calls, complex ones need many sub-agents.
- Search broad first, then narrow down.
- Running 3 to 5 sub-agents in parallel cut research time by up to 90% on complex queries.
- Multi-agent systems use about 15 times the tokens of a normal chat, so token budgets matter.
- A separate citation agent attaches sources to claims.
- Evaluate with about 20 test queries and an LLM judge scoring factual accuracy, citation accuracy, completeness, source quality and tool efficiency.
- Humans still catch things judges miss, such as agents preferring SEO content farms over good sources.

## Orchestration options in LangGraph

LangGraph supports three multi-agent patterns:
- **Supervisor:** one agent routes work to the others.
- **Swarm:** agents hand off to each other directly.
- **Hierarchy:** supervisors over teams.

For a report pipeline with clear stages, an **explicit state graph with a Supervisor at the decision points** is easier to debug, cheaper on tokens, and easier to show in a demo than a free swarm.

## Design decisions we take from this

1. Explicit LangGraph `StateGraph`, not a free chat between agents.
2. Parallel researchers using LangGraph's `Send` fan-out, one per sub-question.
3. Structured outputs (Pydantic) for every agent, so each hand-off is predictable.
4. A human approval step on the plan, before tokens are spent.
5. Two bounded loops: "research more" after analysis, "revise" after review, each capped at 2 rounds.
6. A small eval set from day one, scored by an LLM judge.
7. Tools called by plain code, not LLM tool calling (fits Groq's free tier better, see `05-free-tier-groq.md`).

Sources are listed in `15-sources.md`.
