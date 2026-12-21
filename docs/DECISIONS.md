# Decisions

Choices made where the spec was unclear, wrong for this machine, or silent. Newest at the bottom of each
section. "Planned" decisions apply when that phase is built.

## Phase 0: setup

**D1. Own git repo in `inquira/`.** Git was falling through to an empty repo at the home folder
(`C:\Users\HASSAN`). The project now has its own repo on branch `main`.

**D2. PDF export uses `xhtml2pdf` only.** WeasyPrint needs GTK on Windows. One engine is simpler than an
engine plus a fallback, and `xhtml2pdf` installs cleanly here.

**D3. `uuid-utils` pinned below 1.3.** Windows Smart App Control blocks native wheels released in the
last few weeks. `uuid-utils` 1.3.0 (a `langchain-core` dependency) was blocked; 1.2.0 loads. Set as a
uv `constraint-dependencies` entry in `backend/pyproject.toml`. Lift it once 1.3+ is a few weeks old.

**D4. `.env.example` changes.** Comments moved to their own lines (VS Code's `envFile` parser keeps a
trailing `# ...` as part of the value). Added `TPD_*` (tokens/day), which the spec's limit table lists
but the file lacked. `MODEL_SMALL` was empty; see D20.

**D20. Small tier is `qwen/qwen3.8-27b`.** `llama-3.1-8b-instant` is no longer offered to this Groq
account. Of the 11 models the key can use, the only other general chat model is Qwen (the rest are an
Arabic model, a safety classifier, prompt guards and speech models). It has its own daily budget, which
is the point of tiers. Real limits read from Groq's headers on 2026-12-21, all three tiers: 100
requests/day and 8,000 tokens/min. RPM (10) and TPD (200K) are the spec's numbers; Groq does not send
them as headers, so confirm them on the console's Limits page.

**D21. Tavily key checked through its usage endpoint** (`scripts/check_tavily.py`), which spends no
search credits. Plan: Researcher (free), 1,000 credits a month.

**D5. Fonts ship with the app, never from Google at build time.** The first `next build` failed because
`fonts.gstatic.com` timed out (`next/font/google` downloads fonts during the build). Geist now comes from
the `geist` npm package (`next/font/local`). The report serif (Newsreader or Fraunces) will also be
self-hosted in Phase 4. A build must never depend on the network the day of the pitch.

**D6. shadcn/ui: Radix base, Nova preset** (`style: radix-nova`, Lucide icons, neutral base colour).
Radix is the mature option and has the HoverCard used for citation cards.

**D7. ESLint 10 kept.** `create-next-app` 16.5.3 installs ESLint 10; three plugins inside
`eslint-config-next` declare peers up to ESLint 9. A probe file confirmed the React, a11y, Next and
TypeScript rules all fire, so the warning is cosmetic.

**D8. `create-next-app` defaults kept for now:** `cacheComponents` and `partialPrefetching` are on in
`next.config.ts`. Revisit in Phase 4 against `node_modules/next/dist/docs/` before writing data fetching.

**D9. Helper scripts live in `backend/scripts/`** (not in the folder spec): `check_groq.py` is the
Phase 0 gate script, `export_openapi.py` writes `docs/api/openapi.json`.

**D10. Health route in `app/api/health.py`,** one router per file like the other `api/` modules.

**D11. VS Code on Windows.** `python.defaultInterpreterPath` points to `.venv/Scripts/python.exe`. The
"Lint: backend" task chains commands with `&&`, which Windows PowerShell 5.1 cannot parse, so on Windows
that task runs through `cmd.exe`.

**D12. Tests cannot reach the network.** `tests/conftest.py` makes DNS lookups of any non-local host
raise, so a unit test can never spend Groq or Tavily quota. It also clears environment variables that
match settings, so tests never read real keys.

**D13. Loop caps are validated.** `MAX_RESEARCH_ROUNDS` and `MAX_REVISIONS` must be between 0 and 2 in
`Settings`, so a typo in `.env` cannot break the "capped at 2" rule.

## Planned: Phases 1 to 3

**D14. Source Evaluator writes `ranked_findings`.** `findings` has an add reducer (parallel researchers
append to it), so no node can rewrite it. The Source Evaluator writes the findings with final `S#` IDs
to a new key it owns, `ranked_findings`; the Analyst and Fact-Checker read that key.

**D15. Human pauses are separate nodes.** On resume, LangGraph reruns the interrupted node from the top.
With `interrupt()` inside the Clarifier or Planner, the LLM call would repeat (one wasted request, and
with the cache off the questions could change after the user answered them). So each LLM node is
followed by a small node that only calls `interrupt()`.

**D16. Stable `S#` IDs across research rounds.** In round 2 the Source Evaluator keeps every existing ID
and numbers new sources after the highest one, so markers written earlier stay valid.

**D17. Reviewer arithmetic in code.** `overall` (mean of the five rubric scores) and
`passed` (`overall >= REVIEW_PASS_SCORE`) are computed in code, not taken from the LLM.

**D18. `source` table key is `(run_id, id)`.** `S1..Sn` restart in every run, so `id` alone cannot be
the primary key.

**D19. Structured output mode chosen per model in Phase 1.** Groq's strict `json_schema` mode wants every
field required and no defaults, and may reject `ge`/`le`. Several spec schemas use defaults. Phase 1 tests
the real models and picks strict mode or `json_mode` plus Pydantic validation and one retry.
*Outcome:* every model gets `response_format` `json_schema` (not strict, `$ref`s inlined), which all
three models accepted in the real runs. If Groq ever rejects a schema, that model switches to
`json_object` with the schema in the prompt. Pydantic always validates, and a failure gets one retry
with the validation error shown to the model.

**D22. Writer output kept whole in `draft`.** The spec's `draft_sections` drops the title and summary,
which the Citation Agent and the report need. The Writer also writes `draft` (`WriterOutput`), and
`draft_sections` stays for the spec's consumers.

**D23. Search results are cached too.** `search_cache(key, provider, response, created_at)` next to
`llm_cache`, keyed by provider + query + depth, so a rerun spends no Tavily credits. Shared search code
lives in `tools/search.py` (Tavily first, DuckDuckGo when Tavily fails), with `tools/types.py`
(`RawResult`) and `tools/urls.py` (URL normalising, temporary source IDs). `services/container.py`
builds the settings, LLM service, search service and usage tracker once and passes them through the
run config, so tests can swap in fakes.

**D24. Spill-over to the fallback model.** Gate run 1 showed the three Web Researchers queuing on Qwen
(about 25 s of waiting). Now, when the agent's own model would make it wait more than 15 s and the
fallback model is free right now, the call goes to the fallback. Quick runs dropped from 42 s to 15 s
with the same number of requests. The agent-to-tier table stays as the spec says; this only changes
where a call goes when its model is busy.

**D25. Output tokens per minute (OTPM).** Qwen on Groq allows only 1,000 output tokens a minute, a limit
Groq shows only in a 429. The limiter tracks it (`OTPM_*` settings, 0 = none), `max_tokens` is capped
to fit, and a 429 that names an OTPM limit teaches the limiter the number. "Request too large" 429s
go straight to the fallback instead of being retried with backoff.

**D26. House style enforced in code as well as prompts.** gpt-oss writes em dashes, non-breaking hyphens
(U+2011) and narrow spaces (U+202F) even when asked not to. The Writer prompt forbids em dashes, and
`clean_text()` in `agents/base.py` replaces them in Planner and Writer output (em dash to a comma,
U+2011 to `-`, odd spaces to normal ones). A bullet list written on one line is split back into lines.
Source titles are left as the publisher wrote them.

**D27. Provider errors are trimmed.** Groq's 429 text includes the organization ID and an upgrade
link. `provider_message()` removes both before the text can reach warnings, logs or the UI.
