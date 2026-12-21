"""10. Reviewer: scores the cited report on the rubric and lists concrete fixes.

The model gives the five rubric scores and the fixes. overall (the mean) and passed
(overall >= REVIEW_PASS_SCORE) are computed in code (D17), so the loop rule cannot drift.
Writes review.
"""

from statistics import fmean

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, clean_text, get_deps, plural, truncate
from app.graph.state import ResearchState
from app.schemas.agents import Review
from app.services.export import to_markdown

AGENT = "reviewer"
MAX_FIXES = 6
REPORT_CHARS = 14_000


def finish_review(out: Review, pass_score: float) -> Review:
    overall = round(fmean(out.scores.model_dump().values()), 3)
    return Review(
        scores=out.scores,
        overall=overall,
        passed=overall >= pass_score,
        fixes=[clean_text(f) for f in out.fixes[:MAX_FIXES]],
    )


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    report = state["report"]
    settings = get_deps(config).settings
    sources = {s.id: s for s in state.get("ranked_sources", [])}
    used = [sources[r.id] for r in report.references if r.id in sources]
    async with AgentSpan(AGENT, config) as span:
        out = await span.llm(
            Review,
            {
                "goal": state["clarified_goal"].goal,
                "outline": "\n".join(f"- {s.title}: {s.purpose}" for s in state["plan"].outline),
                "report": truncate(to_markdown(report, references=False), REPORT_CHARS),
                "sources": "\n".join(
                    f"- {s.id}: {truncate(s.title, 100)} (credibility {s.credibility:.1f})"
                    for s in used
                ),
                "pass_score": settings.review_pass_score,
            },
        )
        review = finish_review(out, settings.review_pass_score)
        span.event(
            "review_scored",
            overall=review.overall,
            passed=review.passed,
            scores=review.scores.model_dump(),
        )
        verdict = "passed" if review.passed else "needs work"
        span.log(f"Score {review.overall:.2f} ({verdict}), {plural(len(review.fixes), 'fix')}")
    return {"review": review, **span.bookkeeping()}
