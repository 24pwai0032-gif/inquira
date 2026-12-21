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
    assert clean_text(text) == "AI-driven tutors (like Maya) help 86% of users"
    assert clean_text("Gains are real \u2014 but small.") == "Gains are real, but small."
    assert clean_text("2019\u20132023") == "2019\u20132023"  # en dash in ranges stays


def test_clean_text_keeps_line_breaks_and_percent_signs() -> None:
    from app.agents.base import clean_text

    assert clean_text("first \u2014\n\nsecond") == "first,\n\nsecond"
    assert clean_text("below 5\u202f%") == "below 5%"


def test_a_pair_of_dashes_never_spans_two_sentences() -> None:
    from app.agents.base import clean_text

    assert clean_text("Pay rose\u2014a lot. Hours fell\u2014a little.") == (
        "Pay rose, a lot. Hours fell, a little."
    )
    assert clean_text("Key gaps\u2014rural, long-term\u2014remain.") == (
        "Key gaps (rural, long-term) remain."
    )
    assert clean_text("It ends here\u2014quietly\u2014.") == "It ends here (quietly)."


def test_clean_model_cleans_every_string() -> None:
    from app.agents.base import clean_model
    from app.schemas.agents import OutlineSection

    sec = clean_model(
        OutlineSection(title="AI\u2011led", purpose="a \u2014 b", sub_question_ids=["Q1"])
    )
    assert (sec.title, sec.purpose, sec.sub_question_ids) == ("AI-led", "a, b", ["Q1"])


def test_writer_splits_a_bullet_list_written_on_one_line() -> None:
    from app.agents.writer import tidy_markdown

    text = (
        "Intro.\n\n- Choose **RAG** when data changes [S3]. - Choose **tuning** when static [S1]."
    )
    assert tidy_markdown(text).splitlines()[-2:] == [
        "- Choose **RAG** when data changes [S3].",
        "- Choose **tuning** when static [S1].",
    ]
    assert tidy_markdown("Costs - like GPUs - add up.") == "Costs - like GPUs - add up."
