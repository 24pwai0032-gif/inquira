# Deploy

The web app goes on **Vercel** (free Hobby plan). The API goes in **Docker** on **Render** (free web service). Hugging Face Spaces and Railway work the same way, with the notes at the end. Nothing here needs a paid key: the API uses your Groq and Tavily free keys, set on the host and never put into an image or the frontend.

```
Browser ──► Vercel: Next.js (frontend/) ──(fetch + SSE, CORS)──► Render: FastAPI in Docker (backend/)
                                                                     └─ SQLite in /data (resets on deploy)
```

## Live deployment

| Part | Address | Where it lives |
| --- | --- | --- |
| Web app | https://inquira-research.vercel.app (also https://inquira-blush.vercel.app) | Vercel project `inquira` (team `24pwai0032-gifs-projects`) |
| API | https://inquira-api-128o.onrender.com/api | Render free web service `inquira-api`, region Virginia, Docker from `main`, root `backend` |

Deployed on 22 December 2026 and checked against the list in section 3: health, usage, the 6
recorded reports, all three exports, a replay (0 Groq requests), one real Quick run through the UI,
and a reload in the middle of that run (no missing or repeated events).

- **API updates:** Render redeploys by itself when a commit on `main` changes files under
  `backend/` (seen on 22 December: commit `9d84a39` went live about 2 minutes after the push).
  Commits that only touch docs or the frontend do not redeploy it. To redeploy by hand: Render
  dashboard > `inquira-api` > **Manual Deploy** > **Deploy latest commit**. A redeploy or a
  sleep wipes the disk and stops any run in progress: runs made on the server go, the recorded
  runs come back. The Groq, Tavily and model settings are set on the service (copied from
  `backend/.env`); `CORS_ORIGINS` lists both web addresses.
- **Web app updates:** the Vercel project is not linked to GitHub, so a push does not redeploy it.
  Either link it once (Vercel > `inquira` > Settings > Git, Root Directory `frontend`), or deploy
  from a clean copy of the repo:

  ```bash
  git archive HEAD frontend | tar -x -C ../inquira-deploy      # a copy with no local files
  cd ../inquira-deploy/frontend && vercel link --yes --project inquira && vercel deploy --prod
  ```

  `vercel link` writes a `VERCEL_OIDC_TOKEN` into `.env.local`; delete it before deploying.
  `NEXT_PUBLIC_API_URL` is set on the project for Production. If the API address changes, update
  it there (`vercel env rm` then `vercel env add`) and redeploy.

## What to know about free plans first

| Fact | What it means for Inquira | What to do |
| --- | --- | --- |
| Render free services sleep after 15 minutes without traffic, and take about a minute to wake | The first page load before a pitch can hang | Open the app 5 minutes before you present, and keep a tab on it |
| The disk is wiped on every deploy and restart, and when the service wakes from sleep | Runs, reports and the response cache start empty; the app's Groq counts start at zero and catch up from Groq's own counts on the first call | `SEED_DEMO_RUNS=true` (the image default) loads the recorded runs in `backend/demo/demo-runs.json`, so the library and replay mode always work. Runs made on the server are lost at the next restart or sleep (15 minutes without visits): download the reports you want to keep. Keeping them would need an outside database, such as a free Postgres |
| One small instance | Runs share one process and one rate limiter, which is what the free Groq limits need anyway | Keep a single instance and a single worker (the image does) |
| Groq free limits are per key: about 100 requests a day per model | About 5 Quick runs a day, shared by everyone using the deploy | Check `GET /api/usage` the morning of a demo. Use replay when it runs low |

## 1. API on Render

1. Push the repo to GitHub (it must not contain `backend/.env`; `.gitignore` already keeps it out).
2. Render dashboard: **New** > **Web Service** > connect the repository.
3. Settings:
   - **Root Directory:** `backend`
   - **Language / Runtime:** Docker (it finds `backend/Dockerfile`)
   - **Instance type:** Free
   - **Health Check Path:** `/api/health`
4. **Environment variables** (copy the values from your local `backend/.env`):

   | Name | Value |
   | --- | --- |
   | `GROQ_API_KEY` | your key |
   | `TAVILY_API_KEY` | your key (optional: DuckDuckGo is the fallback) |
   | `CORS_ORIGINS` | the Vercel address from step 2 below, for example `https://inquira.vercel.app` (comma separated if you have more than one) |
   | `REPLAY_MODE` | `false` (set `true` to make every new run a replay with no API calls) |

   Everything else has a default in `app/core/config.py` and the image (`DATABASE_URL` and `CHECKPOINT_DB` point to `/data`, `SEED_DEMO_RUNS=true`, the port comes from Render's `$PORT`).
5. Deploy. When it is live, open `https://<your-api>.onrender.com/api/health`: it should answer `{"status":"ok",...}`.

## 2. Web app on Vercel

1. Vercel dashboard: **Add New** > **Project** > import the same repository.
2. Settings:
   - **Root Directory:** `frontend`
   - **Framework Preset:** Next.js (detected). pnpm is detected from `packageManager` in `package.json`.
   - **Environment Variable:** `NEXT_PUBLIC_API_URL` = `https://<your-api>.onrender.com/api`
3. Deploy. `NEXT_PUBLIC_API_URL` is read at build time: if the API address changes, redeploy.
4. Go back to Render and set `CORS_ORIGINS` to the Vercel address (Render restarts the API).

`output: "standalone"` in `next.config.ts` is for the Docker image only; Vercel ignores it.

## 3. Test the deployed URLs

Do these in order, on the deployed addresses:

- [ ] `GET <api>/api/health` answers `ok`
- [ ] `GET <api>/api/usage` shows today's requests and runs left
- [ ] The web app's library lists the recorded reports, and one opens with its citations and score card
- [ ] Each export (PDF, DOCX, Markdown) downloads from a report page
- [ ] A replay plays to the end: `<web>/run/<run id>?replay=1&speed=4` (no Groq requests: `/api/usage` does not change)
- [ ] One real Quick run from **New research**: answer the questions, approve the plan, watch it finish, open the report. This uses about 20 of the day's Groq requests
- [ ] Reload the page in the middle of that run: the view catches up with no gaps

## Run both parts with Docker on one machine

```bash
docker compose up --build      # API on :8000, web app on :3000, data in the inquira-data volume
```

Keys are read from `backend/.env` at run time. To build the images one by one:

```bash
docker build -t inquira-api backend
docker build -t inquira-web --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000/api frontend
```

## Other hosts

- **Hugging Face Spaces (Docker):** create a Docker Space and push `backend/` as its root. Spaces expect port 7860: add the variable `PORT=7860` and the secrets above. The free CPU Space also has a disk that resets, and it sleeps after 48 hours without visits.
- **Railway:** new project from the repo, root `backend`, it builds the Dockerfile and sets `$PORT`. The free trial gives credits rather than a free tier; check the current terms.

## When a demo goes wrong

- Groq is slow or out of requests: set `REPLAY_MODE=true` on the API (every new run becomes a replay of the newest recorded run of that depth), or open a recorded run with `?replay=1`.
- No internet at all: run both parts on the laptop (`docker compose up`, or `uv run python -m uvicorn app.main:app` and `pnpm start`). Replays, the library and the reports need no internet: fonts and scripts are local and replays make no API calls.
- Keep the backup video on the laptop.

## Recording new demo runs

`backend/demo/demo-runs.json` ships 6 runs: the pitch question twice (one recorded through the
UI with the clarify and plan pauses, one after the Planner fix, which the landing page replays),
the Standard mobile money run, and the three runs behind the sample PDFs. There is no Deep run
yet. Email addresses found in scraped text are removed on export. Replay serves the newest finished
run of each depth. After recording good runs locally:

```bash
cd backend
uv run python scripts/export_demo_runs.py r_quick_id r_standard_id r_deep_id   # writes demo/demo-runs.json
```

Commit the file and redeploy: the new runs load on the next start.
