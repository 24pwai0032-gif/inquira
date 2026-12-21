"""Today's Groq usage per model and an estimate of the runs left per depth (GET /api/usage).

The three tiers back each other up (fallback and spill-over), so runs left = all requests left
today divided by the requests a run needs, rounded down.
"""

from dataclasses import dataclass

from app.core.config import ESTIMATED_CALLS_BY_DEPTH, TIERS, Settings
from app.services.usage import TAVILY, UsageTracker


@dataclass
class ModelToday:
    tier: str
    model: str
    requests: int
    limit: int
    tokens: int


async def usage_today(settings: Settings, usage: UsageTracker) -> tuple[list[ModelToday], int]:
    rows = []
    for tier in TIERS:
        model = settings.model_for_tier(tier)
        day = await usage.today(model)
        rows.append(
            ModelToday(tier, model, day.requests, settings.limits_for_tier(tier).rpd, day.tokens)
        )
    return rows, (await usage.today(TAVILY)).requests


def runs_left(rows: list[ModelToday]) -> dict[str, int]:
    left = sum(max(0, r.limit - r.requests) for r in rows)
    return {depth: left // sum(need.values()) for depth, need in ESTIMATED_CALLS_BY_DEPTH.items()}


def estimated_calls(depth: str) -> int:
    return sum(ESTIMATED_CALLS_BY_DEPTH[depth].values())
