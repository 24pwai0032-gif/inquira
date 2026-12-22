# 06. Tech stack

Python and LangGraph on the backend, Next.js on the frontend, connected by a REST API plus a Server-Sent Events stream. Every service has a free plan with no card.

## Backend (`backend/pyproject.toml`)

| Purpose | Package | Why |
| --- | --- | --- |
| Agent orchestration | `langgraph`, `langgraph-checkpoint-sqlite` | State graph, `Send` fan-out, conditional loops, `interrupt()` for human steps, SQLite checkpoints |
| LLM | `groq` SDK, `langchain-core` | Groq free tier, structured output. The SDK is called directly (it is what langchain-groq wraps) so each response's rate-limit headers can keep the daily counts in step with Groq's (D60) |
| API | `fastapi`, `uvicorn[standard]` | Async API, auto docs at `/docs` |
| Live stream | `sse-starlette` | SSE responses |
| Validation and settings | `pydantic`, `pydantic-settings` | Agent schemas, `.env` config |
| Database | `sqlmodel`, `aiosqlite` | SQLite for MVP, Postgres later |
| Web search | `tavily-python`, `ddgs` | Tavily free plan, DuckDuckGo fallback |
| Papers | `arxiv`, `httpx` (Semantic Scholar REST) | Free academic search |
| Export | `python-docx`, `markdown`, `weasyprint` | DOCX, HTML, PDF. On Windows WeasyPrint needs GTK; use `xhtml2pdf` as fallback |
| HTTP | `httpx`, `tenacity` | Async calls, retries |
| Dev | `pytest`, `pytest-asyncio`, `ruff`, `respx` | Tests, lint, HTTP mocking |

Python 3.12, managed with `uv`.

## Frontend (`frontend/package.json`)

| Purpose | Package |
| --- | --- |
| Framework | `next` (App Router), `react`, `typescript` |
| Styling | `tailwindcss`, `shadcn/ui` components, `lucide-react` icons |
| Motion | `motion` (Framer Motion) |
| Agent graph | `@xyflow/react` (React Flow) |
| Report rendering | `react-markdown`, `remark-gfm` |
| State | `zustand` |
| Fonts | `next/font` with Inter or Geist (UI) and Newsreader or Fraunces (report) |
| Dev | `eslint`, `prettier`, `prettier-plugin-tailwindcss` |

Node 20+, managed with `pnpm`. Live events use the browser's native `EventSource`.

## Ops

| Purpose | Choice |
| --- | --- |
| Tracing (optional) | LangSmith or Langfuse free plan |
| Containers | Dockerfile for backend, `docker-compose.yml` for both |
| Deploy | Frontend on Vercel. Backend in Docker on Render, Railway or Hugging Face Spaces (check free plan terms) |
| CI (optional) | GitHub Actions: ruff, pytest, pnpm lint, pnpm build |
