# 10. VS Code setup

Open the project through `inquira.code-workspace`, a multi-root workspace with `backend` and `frontend` as folders, so each gets its own interpreter, linter and terminal. The **Full stack** launch config starts both apps with one click.

## Extensions (`.vscode/extensions.json`)

| Extension ID | Used for |
| --- | --- |
| `ms-python.python`, `ms-python.vscode-pylance` | Python support and type checking |
| `charliermarsh.ruff` | Python lint and format on save |
| `dbaeumer.vscode-eslint` | TypeScript lint |
| `esbenp.prettier-vscode` | Frontend format on save |
| `bradlc.vscode-tailwindcss` | Tailwind autocomplete |
| `rangav.vscode-thunder-client` | Test API endpoints in VS Code |
| `ms-azuretools.vscode-docker` | Docker |
| `eamodio.gitlens` | Git history |
| `usernamehw.errorlens` | Inline errors |
| `mikestead.dotenv` | .env highlighting |
| `tamasfe.even-better-toml` | pyproject.toml |
| `anthropic.claude-code` | Claude Code |

## Run configs

- **Backend: FastAPI** runs `uvicorn app.main:app --reload --port 8000` from `backend/` with `backend/.env`.
- **Frontend: Next.js** runs `pnpm dev` from `frontend/`.
- **Full stack** starts both.
- Tasks: install all, test backend, lint all, run evals.

The actual files are in `.vscode/` and `inquira.code-workspace`.

**On Windows:** change `python.defaultInterpreterPath` in `.vscode/settings.json` to `${workspaceFolder}/backend/.venv/Scripts/python.exe`.

## Environment variables

`backend/.env` (copy from `backend/.env.example`, never commit). `frontend/.env.local` holds only `NEXT_PUBLIC_API_URL`.
