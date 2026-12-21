import pytest

from app.agents.base import AgentError, prompt_placeholders, render_prompt
from app.core.config import AGENT_TIER
from app.schemas.agents import ClarifiedGoal


@pytest.mark.parametrize("agent", sorted(AGENT_TIER))
def test_every_agent_has_a_prompt_file(agent: str) -> None:
    assert prompt_placeholders(agent), f"{agent}.md has no input placeholders"


def test_missing_variable_is_an_error_not_an_empty_section() -> None:
    with pytest.raises(AgentError, match="clarified_goal"):
        render_prompt("planner", {"depth": "quick"})


def test_values_are_filled_and_models_become_json() -> None:
    goal = ClarifiedGoal(goal="Effect of X", audience="students", scope_in=[], scope_out=[])
    text = render_prompt("planner", {"clarified_goal": goal, "depth": "quick"})
    assert '"goal":"Effect of X"' in text
    assert "{depth}" not in text and "Depth: quick" in text


def test_clean_text_removes_em_dashes_and_odd_spaces() -> None:
    from app.agents.base import clean_text

    text = "AI\u2011driven tutors \u2014 like Maya\u2014help 86\u202f% of users"
    assert clean_text(text) == "AI-driven tutors, like Maya, help 86 % of users"
    assert clean_text("2019\u20132023") == "2019\u20132023"  # en dash in ranges stays
