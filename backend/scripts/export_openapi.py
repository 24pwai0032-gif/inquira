"""Write the API's OpenAPI spec to docs/api/openapi.json.

Run from backend/:  uv run python scripts/export_openapi.py
Re-run whenever an endpoint changes. No network, no API keys needed.
"""

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

OUT = BACKEND.parent / "docs" / "api" / "openapi.json"


def main() -> None:
    spec = create_app(Settings(_env_file=None)).openapi()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(BACKEND.parent)} ({len(spec.get('paths', {}))} paths)")


if __name__ == "__main__":
    main()
