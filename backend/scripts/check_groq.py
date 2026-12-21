"""Phase 0 gate: get one reply from each Groq model in .env and show its real limits.

Run from backend/:  uv run python scripts/check_groq.py [--tier large|medium|small]

Spends one Groq request per tier checked (3 by default) plus one free model-list call.
Never prints the key.
Groq sends the per-day request limit and the per-minute token limit as response headers,
so the output shows the numbers to copy into .env.
"""

import argparse
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import TIERS, Settings, get_settings  # noqa: E402

GROQ_API = "https://api.groq.com/openai/v1"
LIMIT_HEADERS = {
    "x-ratelimit-limit-requests": "RPD",
    "x-ratelimit-limit-tokens": "TPM",
}


def _chat_body(model: str) -> dict:
    body: dict = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with the single word: ready"}],
        "max_completion_tokens": 300,
        "temperature": 0.2,
    }
    if model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"
    return body


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Groq models in backend/.env.")
    parser.add_argument("--tier", choices=TIERS, help="check one tier only (saves quota)")
    args = parser.parse_args()
    tiers = (args.tier,) if args.tier else TIERS

    settings: Settings = get_settings()
    if not settings.has_groq_key:
        print("GROQ_API_KEY is empty in backend/.env. Add your free key from console.groq.com.")
        return 1

    headers = {"Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"}
    ok = True
    with httpx.Client(base_url=GROQ_API, headers=headers, timeout=60) as client:
        models = client.get("/models")
        if models.status_code != 200:
            print(f"Could not list models: HTTP {models.status_code} {models.text[:200]}")
            return 1
        available = {m["id"] for m in models.json().get("data", [])}

        for tier in tiers:
            model = getattr(settings, f"model_{tier}").strip()
            print(f"\n[{tier}] MODEL_{tier.upper()}={model or '(empty)'}")
            if not model:
                print("  FAIL: no model ID set")
                ok = False
                continue
            if model not in available:
                print("  FAIL: your key cannot use this model ID")
                ok = False
                continue

            r = client.post("/chat/completions", json=_chat_body(model))
            if r.status_code != 200:
                print(f"  FAIL: HTTP {r.status_code} {r.text[:200]}")
                ok = False
                continue

            data = r.json()
            reply = (data["choices"][0]["message"].get("content") or "").strip()
            usage = data.get("usage", {})
            print(f"  reply: {reply[:60]!r}  (tokens: {usage.get('total_tokens', '?')})")
            if not reply:
                print("  WARN: empty reply (reasoning may have used the whole token budget)")
            for header, label in LIMIT_HEADERS.items():
                value = r.headers.get(header)
                if value:
                    print(f"  {label}_{tier.upper()}={value}")

    print("\nRPM and TPD are not sent as headers: copy them from the console's Limits page.")
    available_sample = sorted(available)
    print(f"\nModels your key can use ({len(available_sample)}):")
    for model_id in available_sample:
        print(f"  {model_id}")
    print("\nGate:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
