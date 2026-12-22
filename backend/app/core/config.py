"""Settings from backend/.env: keys, model tiers, per-model limits and loop caps.

Every model ID, limit and cap the app uses comes from here. Agent files never hard-code them.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"

Tier = Literal["large", "medium", "small"]
TIERS: tuple[Tier, ...] = ("large", "medium", "small")

AGENT_TIER: dict[str, Tier] = {
    "clarifier": "medium",
    "planner": "large",
    "web_researcher": "small",
    "paper_researcher": "small",
    "source_evaluator": "small",
    "analyst": "large",
    "fact_checker": "medium",
    "writer": "large",
    "citation": "medium",
    "reviewer": "large",
    "supervisor": "medium",
    # not part of the team: the eval judge (docs/12-evals.md), one call per finished report
    "judge": "large",
}

# Where a call goes when the agent's own model cannot serve it, in order (D60). Medium and small
# work reaches the large model only as a last resort: the Writer and Reviewer need its requests.
FALLBACK_TIERS: dict[Tier, tuple[Tier, ...]] = {
    "large": ("medium", "small"),
    "medium": ("small", "large"),
    "small": ("medium", "large"),
}

Depth = Literal["quick", "standard", "deep"]

# Sub-questions per depth (docs/04-agents.md: quick = 3, standard = 4 to 5, deep = 6).
SUB_QUESTIONS_BY_DEPTH: dict[str, int] = {"quick": 3, "standard": 5, "deep": 6}

# Temperature: 0.2 for every agent except the Writer (docs/05-free-tier-groq.md).
DEFAULT_TEMPERATURE = 0.2
AGENT_TEMPERATURE: dict[str, float] = {"writer": 0.4}

# Output token caps. Groq counts prompt + max output against tokens/min, so a request must fit
# inside TPM. Reasoning tokens (gpt-oss) count as output.
DEFAULT_MAX_OUTPUT_TOKENS = 1500
AGENT_MAX_OUTPUT_TOKENS: dict[str, int] = {
    "planner": 1800,
    "web_researcher": 1400,
    "paper_researcher": 1600,
    "writer": 3000,
    "citation": 1500,
    "clarifier": 900,
    "source_evaluator": 1500,
    "analyst": 2800,
    "fact_checker": 1800,
    "reviewer": 1200,
    "supervisor": 400,
    "judge": 1400,
}

# Search and context limits.
SNIPPET_CHARS = 600
SEARCH_MAX_RESULTS = 5
RESULTS_PER_SUB_QUESTION = 6
PAPERS_PER_SUB_QUESTION = 3

# Context budgets (prompt tokens, estimated as chars / 4) for agents that read many items.
SOURCES_PER_EVAL_CALL = 15
ANALYST_MAX_FINDINGS = 40
FACT_CHECK_PROMPT_TOKENS = 3000

# Supervisor: LLM call budget per run. When the next loop round would not fit (with the calls
# still needed to finish the report), the loop stops and a warning says why.
CALL_BUDGET_BY_DEPTH: dict[str, int] = {"quick": 28, "standard": 40, "deep": 55}
# Groq requests a run may need per tier, for the quota check before a run starts. Quick is the
# worst case measured in Phase 2 (both loops); the medium tier also takes spill-over calls.
ESTIMATED_CALLS_BY_DEPTH: dict[str, dict[str, int]] = {
    "quick": {"large": 7, "medium": 11, "small": 7},
    "standard": {"large": 9, "medium": 15, "small": 11},
    "deep": {"large": 12, "medium": 20, "small": 16},
}
CALLS_TO_FINISH = 5  # fact-check, write, cite, review, with one spare
CALLS_PER_REVISION = 3  # writer, citation, reviewer

# 429 handling (docs/05-free-tier-groq.md): retry 3 times, then the fallback tier once.
RATE_LIMIT_RETRIES = 3
# If the agent's own model would make it wait longer than this, and the fallback tier's model
# is free right now, use the fallback instead of waiting (D24).
SPILL_OVER_WAIT_S = 15.0


class ModelLimits(BaseModel):
    """Free-tier limits for one Groq model, copied from the Groq console."""

    rpm: int
    rpd: int
    tpm: int
    tpd: int
    otpm: int = 0  # output tokens/min; 0 = no separate output limit


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- LLM: Groq free tier ----
    groq_api_key: SecretStr = SecretStr("")
    model_large: str = "openai/gpt-oss-120b"
    model_medium: str = "openai/gpt-oss-20b"
    model_small: str = ""

    rpm_large: PositiveInt = 10
    rpd_large: PositiveInt = 100
    tpm_large: PositiveInt = 8000
    tpd_large: PositiveInt = 200_000
    rpm_medium: PositiveInt = 10
    rpd_medium: PositiveInt = 100
    tpm_medium: PositiveInt = 8000
    tpd_medium: PositiveInt = 200_000
    rpm_small: PositiveInt = 10
    rpd_small: PositiveInt = 100
    tpm_small: PositiveInt = 8000
    tpd_small: PositiveInt = 200_000
    # Output tokens/min. Some Groq models have one (qwen/qwen3.8-27b: 1000). 0 = none.
    otpm_large: int = Field(default=0, ge=0)
    otpm_medium: int = Field(default=0, ge=0)
    otpm_small: int = Field(default=0, ge=0)
    max_prompt_tokens: PositiveInt = 5000
    # gpt-oss models only: low keeps reasoning tokens inside the tokens/min budget.
    reasoning_effort: Literal["low", "medium", "high"] = "low"
    # Models that get json_object (schema in the prompt) instead of json_schema. Under
    # json_schema, qwen answers with the shortest valid object ({"findings": []}) (D39).
    json_object_models: str = "qwen/qwen3.8-27b"

    # ---- Search ----
    tavily_api_key: SecretStr = SecretStr("")
    semantic_scholar_api_key: SecretStr = SecretStr("")
    use_duckduckgo_fallback: bool = True

    # ---- Pipeline ----
    max_parallel_agents: PositiveInt = 2
    max_research_rounds: int = Field(default=2, ge=0, le=2)
    max_revisions: int = Field(default=2, ge=0, le=2)
    review_pass_score: float = Field(default=0.75, ge=0, le=1)
    cache_llm_responses: bool = True
    replay_mode: bool = False
    # load recorded demo runs missing from the database at startup (app/db/seed.py)
    seed_demo_runs: bool = False
    demo_runs_file: str = "demo/demo-runs.json"

    # ---- Storage ----
    database_url: str = "sqlite+aiosqlite:///./inquira.db"
    checkpoint_db: str = "./checkpoints.db"

    # ---- App ----
    cors_origins: str = "http://localhost:3000"

    # ---- Optional tracing ----
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_tracing: bool = False

    @property
    def json_object_model_list(self) -> set[str]:
        return {m.strip() for m in self.json_object_models.split(",") if m.strip()}

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key.get_secret_value().strip())

    @property
    def has_tavily_key(self) -> bool:
        return bool(self.tavily_api_key.get_secret_value().strip())

    def model_for_tier(self, tier: Tier) -> str:
        model = getattr(self, f"model_{tier}").strip()
        if not model:
            raise ValueError(
                f"MODEL_{tier.upper()} is empty in backend/.env. "
                "Copy a model ID from your Groq console."
            )
        return model

    def limits_for_tier(self, tier: Tier) -> ModelLimits:
        return ModelLimits(
            rpm=getattr(self, f"rpm_{tier}"),
            rpd=getattr(self, f"rpd_{tier}"),
            tpm=getattr(self, f"tpm_{tier}"),
            tpd=getattr(self, f"tpd_{tier}"),
            otpm=getattr(self, f"otpm_{tier}"),
        )

    def tier_for_agent(self, agent: str) -> Tier:
        try:
            return AGENT_TIER[agent]
        except KeyError as exc:
            raise ValueError(f"Unknown agent '{agent}'. Add it to AGENT_TIER.") from exc

    def model_for_agent(self, agent: str) -> str:
        return self.model_for_tier(self.tier_for_agent(agent))

    def resolve_path(self, value: str) -> Path:
        """Relative paths in .env are relative to backend/, whatever the working directory."""
        path = Path(value)
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()

    @property
    def database_path(self) -> Path:
        prefix = "sqlite+aiosqlite:///"
        if not self.database_url.startswith(prefix):
            raise ValueError("DATABASE_URL must start with sqlite+aiosqlite:/// for the MVP")
        return self.resolve_path(self.database_url.removeprefix(prefix))


@lru_cache
def get_settings() -> Settings:
    return Settings()
