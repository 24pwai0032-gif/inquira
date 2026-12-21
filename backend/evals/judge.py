"""LLM-as-judge for one finished report (docs/12-evals.md).

One large-tier call per report. The model gives five scores with a reason each; the mean and the
pass mark are computed here, not by the model. Code checks that need no LLM sit next to it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.agents.base import render_prompt
from app.agents.citation import marker_ids
from app.services.llm import LLMService, estimate_tokens

PASS_MARK = 0.75
CRITERIA = (
    "factual_accuracy",
    "citation_accuracy",
    "completeness",
    "source_quality",
    "tool_efficiency",
)
# Excerpt lengths tried in turn until the prompt fits MAX_PROMPT_TOKENS.
EXCERPT_STEPS = (220, 140, 80, 0)


class Criterion(BaseModel):
    score: float = Field(ge=0, le=1)
    reason: str = Field(description="One plain sentence")


class Judgement(BaseModel):
    factual_accuracy: Criterion
    citation_accuracy: Criterion
    completeness: Criterion
    source_quality: Criterion
    tool_efficiency: Criterion


@dataclass
class EvalItem:
    id: str
    question: str
    depth: str = "quick"
    type: str = ""
    must_cover: list[str] = field(default_factory=list)


@dataclass
class CodeChecks:
    markers: int
    markers_valid: int
    markers_valid_pct: float
    sources_kept: int
    sources_dropped: int
    must_cover_found: list[str]
    must_cover_missing: list[str]
    llm_calls: int
    tokens: int
    seconds: float


@dataclass
class JudgeResult:
    scores: dict[str, float]
    reasons: dict[str, str]
    mean: float
    passed: bool
    model: str
    cached: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.") or url


def code_checks(item: EvalItem, run: dict[str, Any], report: dict[str, Any]) -> CodeChecks:
    """Checks that need no model: markers, sources, must-cover words, cost."""
    text = report["markdown"]
    stored = {s["id"] for s in report["sources"]}
    ids = marker_ids(text)
    valid = sum(1 for i in ids if i in stored)
    lower = text.lower()
    found = [p for p in item.must_cover if p.lower() in lower]
    kept = sum(1 for s in report["sources"] if s["keep"])
    return CodeChecks(
        markers=len(ids),
        markers_valid=valid,
        markers_valid_pct=round(100 * valid / len(ids), 1) if ids else 0.0,
        sources_kept=kept,
        sources_dropped=len(report["sources"]) - kept,
        must_cover_found=found,
        must_cover_missing=[p for p in item.must_cover if p not in found],
        llm_calls=int(run.get("llm_calls") or 0),
        tokens=int(run.get("total_tokens") or 0),
        seconds=round(float(run.get("duration_s") or 0), 1),
    )


def _sources_text(report: dict[str, Any], excerpt: int) -> str:
    cited = set(marker_ids(report["markdown"]))
    lines = []
    for s in report["sources"]:
        # every cited source with its excerpt; uncited ones as one short line
        status = "kept" if s["keep"] else "dropped"
        line = f"{s['id']} | {status} | {domain(s['url'])} | {s['title'][:120]}"
        if excerpt and s["id"] in cited and s.get("snippet"):
            line += f" | {' '.join(s['snippet'].split())[:excerpt]}"
        lines.append(line)
    return "\n".join(lines)


def build_prompt(
    item: EvalItem, run: dict[str, Any], report: dict[str, Any], max_tokens: int
) -> str:
    """The judge prompt, with source excerpts shortened until it fits max_tokens."""
    checks = code_checks(item, run, report)
    stats = (
        f"{checks.llm_calls} LLM calls, {checks.tokens} tokens, {checks.seconds:.0f} s, "
        f"{checks.sources_kept} sources kept and {checks.sources_dropped} dropped, "
        f"research rounds {run.get('research_round', 0)}, revisions {run.get('revision', 0)}"
    )
    variables = {
        "question": item.question,
        "depth": item.depth,
        "must_cover": ", ".join(item.must_cover) or "(none given)",
        "stats": stats,
        "report": report["markdown"],
    }
    prompt = ""
    for excerpt in EXCERPT_STEPS:
        prompt = render_prompt("judge", {**variables, "sources": _sources_text(report, excerpt)})
        if estimate_tokens(prompt) <= max_tokens:
            return prompt
    # still too long: keep the start of the report, which holds the summary and most claims
    over = estimate_tokens(prompt) - max_tokens
    cut = max(2000, len(report["markdown"]) - over * 4 - 200)
    variables["report"] = report["markdown"][:cut] + "\n\n[report cut here to fit the judge]"
    return render_prompt("judge", {**variables, "sources": _sources_text(report, 0)})


async def judge(
    llm: LLMService, item: EvalItem, run: dict[str, Any], report: dict[str, Any]
) -> JudgeResult:
    user = build_prompt(item, run, report, llm.settings.max_prompt_tokens - 200)
    system = "You are a strict, fair judge of research reports. Reply with JSON only."
    out = await llm.structured(agent="judge", schema=Judgement, system=system, user=user)
    scores = {c: round(getattr(out.value, c).score, 2) for c in CRITERIA}
    mean = round(sum(scores.values()) / len(scores), 3)
    return JudgeResult(
        scores=scores,
        reasons={c: getattr(out.value, c).reason for c in CRITERIA},
        mean=mean,
        passed=mean >= PASS_MARK,
        model=out.model,
        cached=out.cached,
    )
