"""Check the Tavily key and credits left, without spending a search credit.

Run from backend/:  uv run python scripts/check_tavily.py
Calls Tavily's usage endpoint only. Never prints the key.
"""

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402

USAGE_URL = "https://api.tavily.com/usage"


def _redact(value: object) -> object:
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str) and value.startswith("tvly-"):
        return "tvly-***"
    return value


def main() -> int:
    settings = get_settings()
    if not settings.has_tavily_key:
        print("TAVILY_API_KEY is empty in backend/.env.")
        return 1
    key = settings.tavily_api_key.get_secret_value()
    r = httpx.get(USAGE_URL, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    if r.status_code != 200:
        print(f"Tavily key check failed: HTTP {r.status_code} {r.text[:200]}")
        return 1
    print("Tavily key OK. Usage:")
    print(json.dumps(_redact(r.json()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
