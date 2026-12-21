# 09. Frontend and UI

The look is **"research lab at night"**: a dark, calm interface where the agent graph is the hero, and a clean light "paper" view for the finished report. It has to look good on a projector during the pitch.

## Visual style

- **Background:** near black with a slight blue tint (for example `#0B0F17`), panels one step lighter, hairline borders.
- **One accent colour:** electric teal (for example `#2DD4BF`) or amber. No rainbow gradients, no glassmorphism overload.
- **Agent colours:** each agent gets a muted colour and a Lucide icon, defined once in `lib/agents.ts`, used in the graph, the feed and the cost meter.
- **Type:** UI in Inter or Geist. Report headings in a serif (Newsreader or Fraunces) so the report reads like a real paper.
- **Motion with purpose only:** a node pulses while its agent works, edges animate when data moves, sources slide into the panel, loops animate an edge going backwards. Respect `prefers-reduced-motion`.
- **Accessibility:** WCAG AA contrast, keyboard focus on all controls, status changes announced with `aria-live` in the feed.

## Screens

### 1. Landing (`/`)
- Headline: "Research reports you can actually cite."
- Sub-line: "Ten AI agents plan, search, fact-check and write. You watch every step."
- A looping, muted preview of the agent graph (replay of a stored run).
- Button: "Start researching". Three example question chips.
- Footer: "Runs on free, open models via Groq."

### 2. New research (`/new`)
- Large prompt box (auto-grow), placeholder: "What do you want to research?"
- Depth chips: Quick (about 2 min), Standard, Deep, each showing estimated time.
- Audience dropdown, citation style toggle (APA, IEEE).
- Usage meter: "Runs left today: Quick 6 · Standard 4 · Deep 2" from `GET /usage`.
- On submit: `POST /runs`, then go to `/run/[id]`.

### 3. Run page (`/run/[id]`), three states on one page

**a. Clarify:** Clarifier questions as cards with quick-reply chips and a free text box. "Continue" posts answers.

**b. Plan review:** brief at the top; sub-questions as editable cards (edit text, delete, add, toggle "papers"); outline as a reorderable list. Button: "Approve and start research". (A "Regenerate plan" button is left out for now: there is no endpoint for it, and editing the cards covers the same need without another large-model call. See D47.)

**c. Live run (the pitch screen):**
- Top: phase progress bar: Plan · Research · Analyse · Write · Review.
- Left (40%): React Flow agent graph laid out like `03-architecture.md`. Parallel researchers appear as stacked nodes ("Web Researcher ×3"). Node states: idle (dim), working (pulsing accent ring), done (check), error (red). Loop edges animate backwards when a loop fires.
- Middle (35%): activity feed. Each line: agent icon, agent name, message, time. Example: "Web Researcher Q2 · Found 6 sources on AI tutoring pilots".
- Right (25%): sources panel. Cards with a letter tile for the domain (a document icon for papers), title, domain, web/paper tag, credibility bar. Kept sources sort above dropped ones once they are scored. Letter tiles instead of favicons: the page makes no requests to third parties (D48). Dropped sources fade to 40%.
- Bottom strip: cost meter: total LLM calls, tokens, time, plus a small bar per agent.
- On `run_done`: a confident card "Report ready · score 0.86 · 14 sources" with "Open report".

### 4. Report (`/report/[id]`)
- Light paper layout, max width about 720px, serif headings, generous line height.
- Sticky table of contents on the left (desktop).
- Score card at the top: overall score, five rubric bars, sources count, time taken.
- Summary box.
- Sections with citation markers rendered as superscript numbers. Hover or tap shows a card: source title, domain, year, snippet, "Open source".
- Fact badges beside weak claims ("weak support") with the Fact-Checker's note on hover.
- References list at the end, numbered, formatted APA or IEEE.
- Export buttons: Markdown, PDF, DOCX. "Copy link".
- "How this report was made" collapsible: the agent timeline from stored events.

### 5. Library (`/library`)
- Grid of report cards: title, date, depth, score, number of sources. Search box.

## Frontend architecture

- `lib/sse.ts`: `useRunStream(runId)` opens `EventSource`, dispatches each event into the Zustand store, reconnects with `Last-Event-ID`.
- `lib/store.ts`: run state: status, agents map (state, tokens), feed lines, sources, plan, pending interrupt, metrics.
- `components/agent-graph`: React Flow with fixed node positions from `lib/agents.ts` (no auto-layout during the demo, it must not jump around). Custom `AgentNode` and animated `FlowEdge`.
- Server components for Library and Report data fetching; client components for the live run.
- `NEXT_PUBLIC_API_URL` is the only env var. No keys in the frontend.

## Design first

Before coding the frontend, mock up the Live run and Report screens. These two carry the pitch.
