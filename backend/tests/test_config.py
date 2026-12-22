import socket
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import AGENT_TIER, BACKEND_DIR, FALLBACK_TIERS, TIERS, Settings

ENV_EXAMPLE = BACKEND_DIR / ".env.example"
SPEC_AGENTS = {
    "clarifier",
    "planner",
    "web_researcher",
    "paper_researcher",
    "source_evaluator",
    "analyst",
    "fact_checker",
    "writer",
    "citation",
    "reviewer",
    "supervisor",
}


def _env_lines(path: Path) -> list[tuple[str, str]]:
    pairs = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        pairs.append((key.strip(), value))
    return pairs


def test_every_env_example_variable_is_a_setting() -> None:
    fields = set(Settings.model_fields)
    missing = [key for key, _ in _env_lines(ENV_EXAMPLE) if key.lower() not in fields]
    assert missing == []


def test_env_example_has_no_inline_comments() -> None:
    # VS Code's envFile parser would read "# ..." as part of the value.
    offenders = [key for key, value in _env_lines(ENV_EXAMPLE) if "#" in value]
    assert offenders == []


def test_env_example_loads_with_spec_defaults() -> None:
    s = Settings(_env_file=ENV_EXAMPLE)
    assert not s.has_groq_key
    assert not s.has_tavily_key
    assert s.model_for_tier("large") == "openai/gpt-oss-120b"
    assert s.model_for_tier("small") == "qwen/qwen3.8-27b"
    assert s.max_research_rounds == 2
    assert s.max_revisions == 2
    assert s.review_pass_score == 0.75
    assert s.max_parallel_agents == 2
    assert s.cache_llm_responses is True
    assert s.replay_mode is False
    assert s.cors_origin_list == ["http://localhost:3000"]


def test_reads_values_from_env_file(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "GROQ_API_KEY=gsk_secret_value\n"
        "MODEL_LARGE=some/large-model\n"
        "RPM_LARGE=30\n"
        "RPD_LARGE=1000\n"
        "CORS_ORIGINS=http://localhost:3000, https://inquira.example\n"
        "REPLAY_MODE=true\n",
        encoding="utf-8",
    )
    s = Settings(_env_file=env)
    assert s.has_groq_key
    assert s.model_for_agent("planner") == "some/large-model"
    assert s.limits_for_tier("large").rpm == 30
    assert s.limits_for_tier("large").rpd == 1000
    assert s.cors_origin_list == ["http://localhost:3000", "https://inquira.example"]
    assert s.replay_mode is True


def test_keys_never_show_in_repr(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("GROQ_API_KEY=gsk_secret_value\nTAVILY_API_KEY=tvly-secret\n", encoding="utf-8")
    s = Settings(_env_file=env)
    assert "gsk_secret_value" not in repr(s)
    assert "tvly-secret" not in repr(s)


def test_agent_tier_covers_every_agent() -> None:
    assert set(AGENT_TIER) == SPEC_AGENTS | {"judge"}  # judge: evals only
    assert set(AGENT_TIER.values()) <= set(TIERS)


def test_every_tier_falls_back_to_both_other_tiers_large_last() -> None:
    assert set(FALLBACK_TIERS) == set(TIERS)
    for tier, chain in FALLBACK_TIERS.items():
        assert set(chain) == set(TIERS) - {tier} and len(chain) == 2
        if tier != "large":
            assert chain[-1] == "large"


def test_empty_model_gives_clear_error(settings: Settings) -> None:
    s = settings.model_copy(update={"model_small": ""})
    with pytest.raises(ValueError, match="MODEL_SMALL"):
        s.model_for_agent("web_researcher")


def test_unknown_agent_gives_clear_error(settings: Settings) -> None:
    with pytest.raises(ValueError, match="AGENT_TIER"):
        settings.tier_for_agent("poet")


@pytest.mark.parametrize("field", ["max_research_rounds", "max_revisions"])
def test_loop_caps_cannot_exceed_two(field: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: 3})


def test_unit_tests_cannot_reach_real_hosts() -> None:
    with pytest.raises(RuntimeError, match="must not call real APIs"):
        socket.getaddrinfo("api.groq.com", 443)
