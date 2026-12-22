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

## Phase 2: the full agent team

**D28. `auto_approve` input.** Tests, evals and `python -m app.cli --yes` run without pausing. Both
pause nodes skip `interrupt()`, and the Clarifier is told nobody will answer, so it picks sensible
defaults. If it still returns no goal, the question becomes the goal.

**D29. The Supervisor is two small nodes.** `supervisor_research` (after the Analyst) and
`supervisor_review` (after the Reviewer) write `next_step`; `routing.after_analysis` and
`routing.after_review` read it. That way the Supervisor shows in the live view at both decision
points and its warnings land in state. Code decides the caps, the pass mark and an LLM call budget
per depth (Quick 28, Standard 40, Deep 55; a loop round must leave room for the calls that finish
the report). The Supervisor LLM is asked only when a research-more request is borderline: a single
gap, or a Quick run.

**D30. Citation Agent: code does what code can.** The LLM only handles sentences with no marker
(schema `CitationFixes`), and the call is skipped when every sentence is cited. Code inserts the
markers it returns, only for ids behind a verified claim, without changing a word, and only removes
sentences that code listed as uncited. References are formatted by code from stored metadata (APA
or IEEE), so a reference can never be invented. The Writer's revision starts from the cited text,
so the Citation Agent's fixes survive a revision.

**D31. How rounds are counted.** `research_round` is the number of research rounds done (the
Analyst sets it, starting at 1); another round runs only while it is below `MAX_RESEARCH_ROUNDS`, so
at most 2 rounds of research. `revision` is the number of rewrites (0 for the first draft); the
Writer runs again only while it is below `MAX_REVISIONS`, so at most 2 rewrites. Tests check both
caps.

**D32. Fact-Checker keeps the Analyst's words.** Claim text and source ids always come from the
Analyst; the model only gives the label and note, so it cannot reword a claim to make it pass. A
claim the model skips counts as unsupported. `verified_claims` keeps all three labels (the Writer
uses supported and weak only), and unsupported ones are logged as warnings. Evidence is split into
batches of about 3,000 prompt tokens.

**D33. Source Evaluator keeps every source with a `keep` flag.** Dropped sources stay in
`ranked_sources` with `keep: false`, so ids stay stable across rounds; findings that cite only
dropped sources are removed from `ranked_findings`. Only new sources are scored each round, in
batches of 15. A source the model skips gets default scores from its domain hint.

**D34. Phase 2 gate with 3 real runs.** The gate asks for 5 test reports; the build rules allow 3
real runs per phase. The other 2 reports are mocked end to end runs in which the fake Writer cites
invented ids (`S98`, `S99`), proving they never reach the report
(`test_invented_citation_ids_never_reach_the_report`).

**D35. Paper search.** arXiv queries require every key term (`all:a AND all:b`, up to 4 terms):
a plain query matches any word and returned unrelated computer science papers for a health
question. A provider that fails is skipped for 10 minutes with one warning. On 2026-12-21 the
public Semantic Scholar pool answered 429 to every request, so the Paper Researcher added no
findings in the real runs. A free Semantic Scholar API key (`SEMANTIC_SCHOLAR_API_KEY`) should fix
this; OpenAlex (free, no key) is the fallback option if it does not.

**D36. Limiter re-checks while waiting.** A waiting call wakes every 2 s instead of sleeping the
whole window, so a call that used fewer tokens than it reserved frees the queue at once. Spill-over
also moves a call when the fallback's wait is at least 15 s shorter (rule 10 in
`05-free-tier-groq.md`).

**D37. No findings, no analysis.** In gate run 1 every researcher returned an empty list (the
sub-questions asked for exact internal metrics) and the Analyst wrote 9 claims from nothing; the
Fact-Checker caught 7. Now the Analyst makes no LLM call when there are no findings, its prompt
says every key claim must come from the findings, the Planner keeps sub-questions short and
answerable, and researchers extract partial answers instead of returning nothing.

**D38. Checkpoint serializer allowlist.** The SQLite checkpointer revives only LangGraph's safe types
plus the Pydantic classes in `app/schemas/agents.py` (`make_serializer()` in `graph/builder.py`),
instead of the permissive default. A test resumes a paused run from a new connection and checks the
state comes back as Pydantic models.


## Phase 3 (API and live stream)

**D39. Qwen gets JSON mode, not json_schema (corrects D35 and D37).** In the Phase 3 gate, every
researcher call answered by `qwen/qwen3.8-27b` returned `{"findings": []}` (6 of 7 calls) while
every call that spilled over to `gpt-oss-20b` returned 3 to 6 findings. Five diagnostic calls with
the Paper Researcher's real prompt and 3 relevant abstracts showed why: under `json_schema` Qwen
answers with the shortest valid object (8 output tokens), with or without reasoning and wherever
the task sits in the prompt; under `json_object` with the schema in the prompt it returned grounded
findings with quotes. So the empty research in Phase 2 was mostly this, not narrow sub-questions
or Semantic Scholar. Models listed in `JSON_OBJECT_MODELS` (default: the Qwen model) use
`json_object` from the first call. The response cache key includes the output mode for those
calls, so the stale empty answers are never served again. Gate run 3 confirmed it: the Paper
Researcher went from 0 to 7 findings on the same abstracts.

**D40. One background task per run, events stored before they are sent.** `RunManager`
(`graph/runner.py`) drives each run in an asyncio task. Every event gets the next `seq` under a
per-run lock, is written to `agent_event`, then fanned out to the open streams. A stream registers
its queue first, then reads the stored events, then the live ones, skipping any `seq` it has seen:
no gaps, no duplicates, and `Last-Event-ID` works. The stream stays open through the pauses and
ends after `run_done` or `run_error`. A resume takes a per-run lock and waits for a task that has
just saved its pause, so a fast client never gets a false 409 and a double click resumes once.
Cancel ends the stream with `run_error` and `"cancelled": true`. On startup, runs left half-way by
a stopped server are marked `failed`; paused runs carry on, since their state is in
`checkpoints.db`. `duration_s` counts working time only, not the time a person spent reading.

**D41. Quota check before a run.** `ESTIMATED_CALLS_BY_DEPTH` holds the requests a run may need per
tier (Quick: 7 large, 11 medium, 7 small = 25, the worst Phase 2 and 3 runs used 13 to 25). The
tiers back each other up through fallback and spill-over, so runs left = all requests left today
across the three models divided by the run's total, rounded down. `POST /runs` answers 429 with
`runs_left` when that is 0, and `GET /usage` shows the same numbers.

**D42. Replay.** `POST /runs` with `"replay": true`, or any run while `REPLAY_MODE=true`, returns the
latest finished run of that depth instead of starting one. `/replay/{run_id}/stream` sends its
stored events with the original gaps divided by `speed`, with gaps over `max_gap` (default 3 s)
shortened, so a person reading the plan or a 50 s rate-limit wait does not stall the pitch. Each
replayed event has `"replay": true`. No Groq or Tavily call is made.

**D43. Exports with no system libraries.** PDF uses xhtml2pdf with the built-in Times and Helvetica
fonts; WeasyPrint would need GTK and Pango on Windows. Characters those fonts lack (subscripts,
superscript 0 and 4 to 9, the math signs models like, arrows, narrow spaces, odd hyphens) are
translated to plain text before rendering. Citation markers are small and in the accent colour.
DOCX uses python-docx's built-in styles (Title, Heading 1, List Bullet), so it opens cleanly in
Word and LibreOffice. Markdown is the stored report text plus the references.

**D44. Every event names its agent; every model answer is cleaned once.** `AgentSpan` sets a
context variable, so events raised by shared services during an agent's work (`rate_limited`, the
fallback `warning`) carry its `agent` and `instance`. Each node and each parallel `Send` runs in its
own task with a copy of the context, so parallel researchers never mix names (tested). The LLM
service runs `clean_model()` on every structured answer, fresh or cached, so no agent can forget
it: the Supervisor's reasons and the Source Evaluator's notes had em dashes. A pair of dashes
around a short aside becomes parentheses ("Key gaps (rural, long-term) remain") instead of a comma
splice. Web page titles stay as published. Also from the gate runs: `source_ranked` carries the
`url` so the UI can link an S# to the `source_found` card (whose id is temporary), marker ids are
sorted, a title ending in "?" gets no extra full stop in APA or comma in IEEE, and two IEEE authors
are joined without a comma.

**D45. Design done in code, checked by screenshots.** The look was designed straight in the app
against a recorded run (replay data), not in a design tool, then checked with headless Chrome at
1366×768 and 1920×1080. Palette: blue-black night background (#0b0f17), panels one step lighter,
one accent, a warm desk-lamp amber (#f2b544), used only for what is happening now (working
agents, active edges, the main button). Agent colours are muted so the accent stays the one
bright thing. The report is a light "paper" view (#f8f6f1, Newsreader serif headings, darker
amber for citations) because people read long text better on light pages and print it.

**D46. A fixed graph that fits any panel.** React Flow with no panning, zooming or dragging; the
13 positions are constants in `lib/agents.ts` and the view is refitted when the panel resizes.
Two columns, with the two researchers side by side under the Planner (they run in parallel). Two
invisible 1 px nodes outside both loop edges keep the loop lines and their labels inside the fit,
and the Supervisor to Fact-Checker edge climbs through the middle of the gap between columns
(`centerX`). Status icons sit in the node's corner and the "×N" badge on its edge, so names are
never cut. On a 1366 px screen the agents panel gets 43% of the width.

**D47. No "Regenerate plan" button yet.** `docs/09` lists one, but the API has no endpoint for
it, and the plan cards are editable (text, delete, add, papers toggle, outline order). A new plan
would cost another large-model request from a 100-a-day budget. Easy to add later as
`POST /runs/{id}/plan {"regenerate": true}`.

**D48. Letter tiles instead of favicons.** A favicon service (Google, DuckDuckGo) would get every
source domain of every run, and slow or blocked icons look broken on a projector. Each web
source gets a two-letter tile coloured from its domain; papers get a document icon.

**D49. Which pause form to show.** A pause has no event that says "saved": the server saves it a
moment after `clarify_needed` or `plan_ready`. The page shows a form only when the pause the
stream announced is the one `GET /runs/{id}` reports as `pending`, and polls every 700 ms until
they match. Found in the Phase 4 gate: the answers call returned the run while it still held the
clarify pause, so the questions came back instead of the plan review. `pauseForm()` is a pure
function with a regression test.

**D50. Run notes for people, not logs.** In the live feed, spill-over to another model reads as
"Switched to gpt-oss-20b while qwen3.8-27b is busy" (a normal wait, not a warning) and model ids
lose their vendor prefix. The report's "What the agents left out" keeps only notes about the
content; rate-limit and model-switch notes stay in the live view. Counts in agent messages use a
`plural()` helper ("1 sentence"). Search titles lose HTML tags when the `Source` is built, and the
UI strips them from older stored runs too. Rate-limit countdowns are timed from when the event
arrives in the browser, so they also work in replays and do not depend on the server's clock.

**D51. Frontend checks without a browser download.** The reducer (`lib/run-state.ts`) is pure and
tested with vitest against a real recorded run (202 events) plus small made-up sequences.
`scripts/shots.mjs` takes screenshots and `scripts/drive-run.mjs` drives a whole run like a first
time user (type, tap suggested answers, approve the plan, open the report, download every
export); both use puppeteer-core with the installed Chrome, so nothing is downloaded.
`drive-run.mjs` uses real quota and is for gates and recording demo replays only.

**D52. The eval runs through the API and reuses finished runs.** `evals.run` talks to a running
API (`POST /runs` with `auto_approve`, then polls), so every eval run is stored and can be
replayed. A finished run with the same question and depth is judged again instead of run again
(unless `--fresh`), and `--judge-only` starts nothing. That lets the 20 questions be spread over
several days of free quota, which the spec asks for, and lets runs made for other reasons (gate
runs, demo recordings) count. Three questions of the set are the ones earlier gates used. The
judge is the large model at temperature 0; the mean and the pass mark (0.75) are computed in
code. Results merge into `evals/results/<date>.json` by question and depth.

**D53. Duplicate sources merge by arXiv id and by title.** The Phase 5 pitch run kept one paper
three times (arxiv.org abs, arxiv.org pdf, and the ar5iv mirror), which inflated the source count
and split its citations. `source_key()` maps any arxiv.org URL to `arxiv:<id>`, and a normalised
title of at least 24 characters (arXiv id prefix and punctuation removed) also merges sources.
Short titles ("Home", "Report") never merge.

**D54. Low-trust domains are dropped in code.** The judge's lowest score in that run was source
quality: the model had kept a LinkedIn post at credibility 0.5. A source on a low-trust domain
(social sites, essay mills, hosted blogs, app store pages, Medium) now gets credibility at most
0.4 and is dropped, whatever the model said. The rule that keeps the best source of a
sub-question that would otherwise have none still applies.

**D55. Recorded demo runs ship with the code.** Free hosts wipe the disk on every deploy, so the
library and replay mode would start empty. `scripts/export_demo_runs.py` writes chosen runs
(run, events, sources, claims, report) to `backend/demo/demo-runs.json`, and with
`SEED_DEMO_RUNS=true` (the Docker image and `.env.example` default; off in tests) the API loads the
missing ones at startup. No keys and no caches are in the file.

**D56. Docker and hosting.** API: a two-stage image (uv sync from the lock file, then a slim
runtime, non-root user, SQLite in `/data`, one worker because runs and the rate limiter live in
one process, port from `$PORT`). Web app: Next.js `output: "standalone"` image for local Docker;
on Vercel it is ignored. The images were written but not built on the development laptop, which
has 7.4 GB of RAM and no Docker engine running; `docs/DEPLOY.md` has the build commands and the
deploy steps, which the owner runs.

**D57. The Planner covers who gains, who is left out, and cost.** Both weakest eval reports
(e01 AI tutors in Pakistan, e03 mobile money in South Asia) lost the most on completeness: the
plans covered adoption and measured outcomes but not cost (e01) or rural users (e03). The Planner
prompt now asks, for impact questions, that the plan cover who gains and who is left out (income,
gender, rural and urban) and what it costs, folded into other sub-questions when the depth leaves
no room. This is the standard shape of an impact assessment, not the eval's word list, so it
should help real questions too; a new run of e01 checks it. The risk of teaching to the test is
noted: the must-cover check is only one of five criteria.

**D58. Exports run in a worker thread; the eval runner retries status checks.** Building a PDF
or DOCX is CPU work, and inside the event loop it held up every live stream for its duration.
Both now run through `asyncio.to_thread`. During the Standard eval run, one status poll failed
with an empty error and the runner dropped a run that was still working on the server.
The runner now retries up to 5 failed polls in a row, allows 30 minutes per run (a Standard run
took 12 minutes once gpt-oss-20b hit its daily cap), and prints the error class when the message
is empty. It also polls every 4 seconds instead of 5: uvicorn closes an idle connection after 5
seconds, and a poll landing at that moment got "Server disconnected without sending a response".

**D59. The Citation Agent must give every unmarked sentence a verdict.** In the re-run of the
pitch question (on the Qwen fallback), the model fixed 2 of 4 unmarked sentences and said nothing
about the other 2. One was a fact no verified claim backs ("Pricing models vary from free basic
access to subscription-based premium features"), and it stayed in the report; the judge cut
citation accuracy to 0.70. Before, silence meant "not a factual claim, keep it". Now the model
lists framing sentences in `kept_sentences`, and code removes any sentence that is still unmarked
and was not kept, including one "fixed" with an id no verified claim backs. An empty reply removes
nothing and logs a warning, so one failed call cannot strip a report. The cost: a framing sentence
the model forgets to list is removed too, which reads better than an uncited fact.

**D60. Groq's own request counts, and a fallback chain through every tier.** After a busy day the
app refused gpt-oss-20b ("used all 100 requests for today") while Groq's response headers showed
17 requests left: Groq refills the daily allowance through the day, the app's counter only at UTC
midnight. And a large-tier call fell back to the medium tier only, so with gpt-oss-120b busy and
gpt-oss-20b used up it failed while Qwen had room. Changes: (1) the client calls the Groq SDK
directly (`with_raw_response`; it is what langchain-groq wraps, and langchain-groq hid the headers)
and the request count is overwritten with Groq's after every response; (2) fallbacks run through
both other tiers, with the large model last for medium and small work, since the Writer and
Reviewer need its requests; (3) a model the count calls used up is tried once at once and then
every 15 minutes, because a 429 costs nothing. No other model on this key suits the agents (the
rest are speech, guard, safety-classifier or 4K-context models), so more capacity has to come from
using these three fully. `langchain-groq` is no longer a dependency; `groq` is.

**D61. A busy model is waited for when every fallback fails.** In an eval run (e14), the Web
Researcher's Qwen call was only busy (a wait over 15 s), so it spilled; gpt-oss-20b was used up and
gpt-oss-120b answered with a tokens-per-day 429 (its 200K daily tokens, a limit the app does not
count), and the run failed although Qwen would have been free within the minute. Spilling now
remembers the agent's own model, and when every fallback fails the call waits for it, with a
warning, instead of failing the agent.
