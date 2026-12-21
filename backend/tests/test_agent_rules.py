"""Code rules inside agents: domain hints, the keep rule, claim alignment, tidy-ups, answers."""

import pytest

from app.agents.analyst import tidy_analysis
from app.agents.clarifier import answers_text, normalise_answers
from app.agents.fact_checker import align, batches, quotes_by_source
from app.agents.paper_researcher import pick_papers, rank_papers
from app.agents.reviewer import finish_review
from app.agents.source_evaluator import (
    apply_scores,
    keep_one_per_sub_question,
    kept_findings,
)
from app.core.domains import domain_hint
from app.schemas.agents import (
    Analysis,
    FactCheckOutput,
    Finding,
    RankedSource,
    Review,
    RubricScores,
    SourceScore,
    SubQuestion,
    VerifiedClaim,
)
from tests.fakes import paper


@pytest.mark.parametrize(
    ("url", "hint"),
    [
        ("https://www.cdc.gov/x", "trusted"),
        ("https://hec.gov.pk/report", "trusted"),
        ("https://www.ox.ac.uk/news", "trusted"),
        ("https://www.who.int/item", "trusted"),
        ("https://link.springer.com/article/1", "trusted"),
        ("https://www.dawn.com/news/1", "trusted"),
        ("https://seoul.go.kr/page", "neutral"),
        ("https://www.quora.com/q", "low"),
        ("https://someone.blogspot.com/post", "low"),
        ("https://best-coupon-codes.net/x", "low"),
        ("https://www.linkedin.com/posts/someone_ai-tutors", "low"),
        ("https://play.google.com/store/apps/details?id=x", "low"),
        ("https://press.example.com/post", "neutral"),
        ("not a url", "neutral"),
    ],
)
def test_domain_hints(url: str, hint: str) -> None:
    assert domain_hint(url) == hint


def ranked(i: int, keep: bool = True, cred: float = 0.5, rel: float = 0.5) -> RankedSource:
    return RankedSource(
        id=f"S{i}",
        url=f"https://s{i}.org",
        title="t",
        kind="web",
        snippet="s",
        credibility=cred,
        relevance=rel,
        reason="r",
        keep=keep,
    )


def finding(q: str, *ids: str, claim: str = "c") -> Finding:
    return Finding(sub_question_id=q, claim=claim, source_ids=list(ids), quote=f"quote {claim}")


def test_scores_are_copied_and_skipped_sources_fall_back_to_the_domain_hint() -> None:
    sources = [ranked(1), ranked(2), ranked(3)]
    scores = {"S2": SourceScore(id="S2", credibility=0.9, relevance=0.3, reason="ok", keep=False)}
    hints = {"S2": "neutral", "S3": "low"}  # S1 was scored in an earlier round
    out, skipped = apply_scores(sources, scores, hints)
    assert out[0] == sources[0]
    assert (out[1].credibility, out[1].keep) == (0.9, False)
    assert skipped == ["S3"] and out[2].keep is False and "domain rated low" in out[2].reason


def test_a_low_trust_domain_is_never_kept_on_the_models_word() -> None:
    scores = {
        "S1": SourceScore(id="S1", credibility=0.5, relevance=0.9, reason="A post.", keep=True),
        "S2": SourceScore(id="S2", credibility=0.8, relevance=0.9, reason="A study.", keep=True),
    }
    out, _ = apply_scores([ranked(1), ranked(2)], scores, {"S1": "low", "S2": "neutral"})
    assert (out[0].credibility, out[0].keep) == (0.4, False)
    assert out[0].reason == "A post. Dropped: low-trust domain."
    assert (out[1].credibility, out[1].keep) == (0.8, True)


def test_a_sub_question_never_loses_all_its_sources() -> None:
    sources = [ranked(1, keep=False, cred=0.2), ranked(2, keep=False, cred=0.6), ranked(3)]
    findings = [finding("Q1", "S1"), finding("Q1", "S2"), finding("Q2", "S3")]
    out, rescued = keep_one_per_sub_question(sources, findings)
    assert rescued == ["S2"]
    assert [s.keep for s in out] == [False, True, True]
    assert "best source for Q1" in out[1].reason
    kept = kept_findings([finding("Q1", "S1", "S2")], out)
    assert kept[0].source_ids == ["S2"]


def test_fact_check_keeps_the_analyst_wording_and_treats_skipped_claims_as_unsupported() -> None:
    claims = [finding("Q1", "S1", claim="A rose 10%"), finding("Q1", "S2", claim="B fell")]
    out = FactCheckOutput(
        claims=[
            VerifiedClaim(
                claim="A rose 10% (reworded)", source_ids=["S9"], status="supported", note="ok"
            ),
        ]
    )
    result = align(claims, out)
    assert [(v.claim, v.source_ids, v.status) for v in result] == [
        ("A rose 10%", ["S1"], "unsupported"),
        ("B fell", ["S2"], "unsupported"),
    ]
    out.claims.append(VerifiedClaim(claim="x", source_ids=[], status="weak", note="partly"))
    result = align(claims, out)  # same count: aligned by position
    assert [(v.claim, v.status) for v in result] == [
        ("A rose 10%", "supported"),
        ("B fell", "weak"),
    ]


def test_fact_check_splits_claims_when_evidence_is_large() -> None:
    sources = {f"S{i}": ranked(i).model_copy(update={"snippet": "x" * 2000}) for i in range(1, 31)}
    claims = [finding("Q1", f"S{i}", claim=f"claim {i}") for i in range(1, 31)]
    groups = batches(claims, sources, quotes_by_source(claims))
    assert len(groups) > 1 and sum(len(g) for g in groups) == 30


def test_analyst_tidy_filters_ids_renumbers_follow_ups_and_respects_the_cap() -> None:
    follow = SubQuestion(id="Q7", text="More?", search_queries=["a", "b"], needs_papers=False)
    out = Analysis(
        themes=["t"],
        key_claims=[finding("Q1", "S1", "S99"), finding("Q1", "S98")],
        contradictions=[],
        gaps=["g"],
        follow_up_questions=[follow, follow, follow, follow],
        needs_more_research=True,
    )
    tidy, dropped = tidy_analysis(out, {"S1"}, research_round=1, max_rounds=2)
    assert dropped == 1 and tidy.key_claims[0].source_ids == ["S1"]
    assert [q.id for q in tidy.follow_up_questions] == ["F1", "F2", "F3"]
    capped, _ = tidy_analysis(out, {"S1"}, research_round=2, max_rounds=2)
    assert capped.needs_more_research is False and capped.follow_up_questions == []


def test_reviewer_overall_and_passed_are_computed_in_code() -> None:
    s = RubricScores(
        factual_accuracy=1, citation_accuracy=0.5, completeness=0.5, source_quality=0.5, clarity=1
    )
    out = Review(scores=s, overall=0.1, passed=False, fixes=["a \u2014 b"] * 9)
    review = finish_review(out, 0.65)
    assert (review.overall, review.passed) == (0.7, True)
    assert len(review.fixes) == 6 and review.fixes[0] == "a, b"


def test_papers_are_ranked_and_deduplicated_across_sub_questions() -> None:
    cited = paper(9, citations=50_000)
    ranked_list = rank_papers([paper(1), paper(2), cited])
    # many citations lift the third hit above the second, but not above the first
    assert [p.title for p in ranked_list] == ["A study 1", "A study 9", "A study 2"]
    q1 = SubQuestion(id="Q1", text="a", search_queries=["a", "b"], needs_papers=True)
    q2 = SubQuestion(id="Q2", text="b", search_queries=["a", "b"], needs_papers=True)
    chosen = pick_papers(
        [(q1, [paper(1), paper(2), paper(3), paper(4)]), (q2, [paper(1), paper(5)])]
    )
    assert [p.title for p in chosen] == ["A study 1", "A study 2", "A study 3", "A study 5"]


def test_clarifier_answers_in_every_shape() -> None:
    qs = ["Which region?", "Which years?"]
    assert normalise_answers(["Pakistan", ""], qs) == {"Which region?": "Pakistan"}
    assert normalise_answers({"answers": {"Which region?": "Sindh"}}, qs) == {
        "Which region?": "Sindh"
    }
    assert normalise_answers("Only Punjab", qs) == {"Answer:": "Only Punjab"}
    assert normalise_answers(None, qs) == {}
    assert answers_text(None, auto=False) == "None yet."
    assert "Do not ask" in answers_text({}, auto=False)  # skipped questions: pick defaults
    assert "Do not ask" in answers_text(None, auto=True)
