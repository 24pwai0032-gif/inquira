# Inquira frontend

Next.js 16 (App Router, Cache Components), TypeScript, Tailwind 4, shadcn/ui, React Flow, zustand. See the root [README](../README.md) and the UI spec in [docs/09-frontend-ui.md](../docs/09-frontend-ui.md).

```bash
cp .env.local.example .env.local   # NEXT_PUBLIC_API_URL, the only setting (no keys here)
pnpm install
pnpm dev      # http://localhost:3000, needs the API on :8000
pnpm lint
pnpm test     # vitest: the run-state reducer, no network
pnpm build
```

## Pages

| Path | What it is |
| --- | --- |
| `/` | Landing with a looping replay of a recorded run |
| `/new` | Ask a question: depth, audience, citation style, runs left today |
| `/run/[id]` | The live run: agent graph, activity feed, sources, cost meter, the two pause forms. `?replay=1&speed=4` replays a finished run with no API calls (speed 0.1 to 20) |
| `/report/[id]` | The report on a light "paper" view: contents, score card, citation cards, references, exports, how it was made |
| `/library` | Every finished report |

## How the live view works

![Frontend run view](../docs/diagrams/08-frontend-run-view.png)

- `lib/sse.ts` opens one `EventSource` per run and listens to the named events from `lib/types.ts`.
- `lib/run-state.ts` folds each event into the run's state (`applyEvent`, pure and tested). `lib/store.ts` holds it in a zustand store, one per run.
- `lib/agents.ts` defines every agent once: name, icon, colour, phase and fixed place in the graph.
- A pause form is shown only when the pause in the stream is the one the server has saved (`pauseForm`, D49 in [DECISIONS](../docs/DECISIONS.md)).

## Scripts

Both use the installed Chrome through puppeteer-core (set `CHROME_PATH` if it is elsewhere). On Git Bash, prefix commands with `MSYS_NO_PATHCONV=1` so paths like `/new` are not rewritten.

```bash
# screenshots: path@wait_ms@scroll_px@hover_selector
node scripts/shots.mjs --base http://localhost:3000 --out ./shots --size 1920x1080 \
  / "/run/r_123?replay=1&speed=6@9000" "/report/rep_123@2000@0@a.cite"

# one real run through the UI, like a first-time user. USES REAL QUOTA (about 20 Groq requests)
node scripts/drive-run.mjs --base http://localhost:3000 --api http://localhost:8000/api \
  --out ./shots --question "What does research say about AI tutors and student learning?"
```
