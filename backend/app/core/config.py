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
}

FALLBACK_TIER: dict[Tier, Tier] = {"large": "medium", "medium": "small", "small": "medium"}


class ModelLimits(BaseModel):
    """Free-tier limits for one Groq model, copied from the Groq console."""

    rpm: int
    rpd: int
    tpm: int
    tpd: int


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
    max_prompt_tokens: PositiveInt = 5000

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

    # ---- Storage ----
    database_url: str = "sqlite+aiosqlite:///./inquira.db"
    checkpoint_db: str = "./checkpoints.db"

    # ---- App ----
    cors_origins: str = "http://localhost:3000"

    # ---- Optional tracing ----
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_tracing: bool = False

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
        )

    def tier_for_agent(self, agent: str) -> Tier:
        try:
            return AGENT_TIER[agent]
        except KeyError as exc:
            raise ValueError(f"Unknown agent '{agent}'. Add it to AGENT_TIER.") from exc

    def model_for_agent(self, agent: str) -> str:
        return self.model_for_tier(self.tier_for_agent(agent))


@lru_cache
def get_settings() -> Settings:
    return Settings()
