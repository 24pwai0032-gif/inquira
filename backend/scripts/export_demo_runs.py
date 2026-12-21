"""Write finished runs to demo/demo-runs.json, for replay on a fresh deploy (app/db/seed.py).

Run from backend/:  uv run python scripts/export_demo_runs.py r_abc123 r_def456
Pick good runs: replay mode serves the newest finished run of each depth, so include one per
depth. The file holds the run, its events, sources, claims and report; no keys, no caches.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import Settings  # noqa: E402
from app.db.seed import export_runs  # noqa: E402
from app.db.session import make_engine, make_session_factory  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_ids", nargs="+")
    parser.add_argument("-o", "--out", type=Path, default=BACKEND / "demo" / "demo-runs.json")
    args = parser.parse_args()
    settings = Settings()
    engine = make_engine(settings.database_path)
    try:
        data = await export_runs(make_session_factory(engine), args.run_ids)
    finally:
        await engine.dispose()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    events = sum(len(r["events"]) for r in data["runs"])
    print(f"Wrote {len(data['runs'])} runs ({events} events, {len(text) // 1024} KB) to {args.out}")


if __name__ == "__main__":
    asyncio.run(main())
