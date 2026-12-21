"""8. Writer: title, summary and one section per outline item, from verified claims only.

- Uses only claims marked supported or weak (weak ones are worded with care by the prompt).
- Long outlines are written in two calls to stay under the tokens/min cap.
- Revision mode: when the review failed, rewrite only the sections the fixes name.
Writes draft (title, summary, sections: D22), draft_sections and revision.
"""

import re

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentSpan, clean_text, get_deps, plural, render_prompt, truncate
from app.graph.state import ResearchState
from app.schemas.agents import DraftSection, OutlineSection, Review, VerifiedClaim, WriterOutput
from app.services.llm import estimate_tokens

AGENT = "writer"
SPLIT_AFTER_SECTIONS = 4
CLAIM_CHARS = 350


_INLINE_BULLET = re.compile(r"(?<=[.!?\])]) - (?=\S)")


def tidy_markdown(text: str) -> str:
    """House style, plus a backstop for a bullet list the model wrote on a single line."""
    lines = []
    for line in clean_text(text).split("\n"):
        if line.lstrip().startswith("- "):
            line = _INLINE_BULLET.sub("\n- ", line)
        lines.append(line)
    return "\n".join(lines)


def outline_text(outline: list[OutlineSection]) -> str:
    return "\n".join(
        f"- {s.title}: {s.purpose} (sub-questions: {', '.join(s.sub_question_ids) or 'none'})"
        for s in outline
    )


def claims_text(claims: list[VerifiedClaim]) -> str:
    lines = []
    for c in claims:
        line = f"- [{', '.join(c.source_ids)}] ({c.status}) {truncate(c.claim, CLAIM_CHARS)}"
        if c.status == "weak" and c.note:
            line += f" Note: {truncate(c.note, 150)}"
        lines.append(line)
    return "\n".join(lines) or "(no verified claims)"


def sections_named_in(fixes: list[str], outline: list[OutlineSection]) -> list[str]:
    text = " ".join(fixes).lower()
    return [s.title for s in outline if s.title.lower() in text]


def merge_sections(
    outline: list[OutlineSection], old: list[DraftSection], new: list[DraftSection]
) -> list[DraftSection]:
    by_title = {s.title.strip().lower(): s for s in old}
    by_title.update({s.title.strip().lower(): s for s in new})
    ordered = [
        by_title.pop(o.title.strip().lower())
        for o in outline
        if o.title.strip().lower() in by_title
    ]
    return ordered + list(by_title.values())


def fit_claims(variables: dict, claims: list[VerifiedClaim], max_tokens: int) -> tuple[str, int]:
    """Drop claims from the end until the prompt fits. Returns the text and the number dropped."""
    kept = list(claims)
    while True:
        text = claims_text(kept)
        prompt = render_prompt(AGENT, {**variables, "verified_claims": text})
        if estimate_tokens(prompt) <= max_tokens - 300 or not kept:
            return text, len(claims) - len(kept)
        kept = kept[: max(0, len(kept) - max(1, len(kept) // 10))]


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    plan = state["plan"]
    goal = state["clarified_goal"]
    claims = [c for c in state.get("verified_claims", []) if c.status in ("supported", "weak")]
    review: Review | None = state.get("review")
    old_draft: WriterOutput | None = state.get("draft")
    if (report := state.get("report")) is not None:
        # Revise the cited text, so the Citation Agent's fixes survive a revision (D30).
        old_draft = WriterOutput(
            title=report.title, summary=report.summary, sections=report.sections
        )
    revising = review is not None and not review.passed and old_draft is not None
    revision = state.get("revision", 0)
    settings = get_deps(config).settings

    base = {
        "goal": goal.goal,
        "audience": state.get("audience") or goal.audience,
        "outline": outline_text(plan.outline),
        "review_fixes": "\n".join(f"- {f}" for f in review.fixes) if revising else "",
        "sections_to_rewrite": "",
    }
    async with AgentSpan(AGENT, config) as span:
        claims_block, dropped = fit_claims(base, claims, settings.max_prompt_tokens)
        if dropped:
            span.warn(f"Left out {dropped} claims to fit the prompt budget")
        base["verified_claims"] = claims_block

        if revising:
            targets = sections_named_in(review.fixes, plan.outline)
            out = await span.llm(WriterOutput, {**base, "sections_to_rewrite": "; ".join(targets)})
            rewrite_summary = "summary" in " ".join(review.fixes).lower()
            draft = WriterOutput(
                title=old_draft.title,
                summary=out.summary if rewrite_summary else old_draft.summary,
                sections=merge_sections(plan.outline, old_draft.sections, out.sections),
            )
            revision += 1
            span.log(f"Revised {len(targets) or 'all'} sections (revision {revision})")
        elif len(plan.outline) > SPLIT_AFTER_SECTIONS:
            half = (len(plan.outline) + 1) // 2
            first, second = plan.outline[:half], plan.outline[half:]
            a = await span.llm(
                WriterOutput, {**base, "sections_to_rewrite": "; ".join(s.title for s in first)}
            )
            span.log(f"Wrote the first {len(first)} sections")
            b = await span.llm(
                WriterOutput, {**base, "sections_to_rewrite": "; ".join(s.title for s in second)}
            )
            draft = WriterOutput(
                title=a.title,
                summary=a.summary,
                sections=merge_sections(plan.outline, a.sections, b.sections),
            )
        else:
            draft = await span.llm(WriterOutput, base)

        draft = WriterOutput(
            title=clean_text(draft.title),
            summary=clean_text(draft.summary),
            sections=[
                DraftSection(title=clean_text(s.title), markdown=tidy_markdown(s.markdown))
                for s in draft.sections
            ],
        )
        for section in draft.sections:
            span.event("section_written", title=section.title)
        span.log(f"Draft has {plural(len(draft.sections), 'section')}")
    return {
        "draft": draft,
        "draft_sections": draft.sections,
        "revision": revision,
        **span.bookkeeping(),
    }
