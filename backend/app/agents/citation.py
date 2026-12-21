"""9. Citation Agent: every claim tied to a real source, and the reference list.

Code first:
- marker placement is normalised ("claim. [S1]" becomes "claim [S1].")
- every [S#] is checked against the kept sources; unknown ids are removed, never kept
- sentences with no marker are collected (short lines and list intros are skipped)
LLM (only when there are uncited sentences): add a marker where a verified claim supports the
sentence, or mark it for removal. Code applies the answer: it only inserts markers for ids behind
a verified claim (the sentence text itself never changes) and only removes sentences it listed
as uncited.
References are formatted by code from stored metadata, APA or IEEE (D30), so nothing can be
invented. Writes report (CitedReport).
"""

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from langchain_core.runnables import RunnableConfig

from app.agents.base import AgentError, AgentSpan, plural, truncate
from app.graph.state import ResearchState
from app.schemas.agents import (
    CitationFixes,
    CitedReport,
    DraftSection,
    RankedSource,
    Reference,
    VerifiedClaim,
)
from app.tools.urls import domain

AGENT = "citation"
MARKER = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")
MARKER_AFTER_STOP = re.compile(r"([.!?])\s*(\[S\d+(?:\s*,\s*S\d+)*\])")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(*])")
LIST_PREFIX = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
EMPTY_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])?\s*")
MIN_WORDS = 6
SUMMARY = "Summary"


def marker_ids(text: str) -> list[str]:
    """Every source id cited in text, in order, with repeats."""
    return [part.strip() for m in MARKER.finditer(text) for part in m.group(1).split(",")]


@dataclass
class MarkerCheck:
    total: int = 0
    unknown: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.unknown


def check_markers(texts: Iterable[str], known_ids: set[str]) -> MarkerCheck:
    check = MarkerCheck()
    for text in texts:
        for sid in marker_ids(text):
            check.total += 1
            if sid not in known_ids:
                check.unknown.append(sid)
    return check


# ------------------------------------------------------------------ markers in text


def _sorted_marker(m: re.Match[str]) -> str:
    ids = dict.fromkeys(p.strip() for p in m.group(1).split(","))
    return "[" + ", ".join(sorted(ids, key=lambda i: int(i[1:]))) + "]"


def normalise_markers(text: str) -> str:
    """Markers go before the full stop, with ids in order and no repeats: "[S2, S10]"."""
    return MARKER.sub(_sorted_marker, MARKER_AFTER_STOP.sub(r" \2\1", text))


def strip_unknown(text: str, known: set[str]) -> tuple[str, list[str]]:
    """Drop ids that are not known sources; a marker left empty disappears."""
    removed: list[str] = []

    def fix(m: re.Match[str]) -> str:
        ids = [p.strip() for p in m.group(1).split(",")]
        good = [i for i in ids if i in known]
        removed.extend(i for i in ids if i not in known)
        return f"[{', '.join(good)}]" if good else ""

    out = MARKER.sub(fix, text)
    out = re.sub(r"[ \t]+([.,;:!?])", r"\1", out) if removed else out
    return out, removed


def insert_markers(sentence: str, ids: list[str]) -> str:
    """'Text here.' -> 'Text here [S3].' (the words are never changed)."""
    body = sentence.rstrip()
    trail = sentence[len(body) :]
    m = re.match(r"^(.*?)([.!?:;]*)$", body, re.S)
    assert m is not None
    return f"{m.group(1).rstrip()} [{', '.join(ids)}]{m.group(2)}{trail}"


# ------------------------------------------------------------------ uncited sentences


def sentences(markdown: str) -> list[str]:
    out = []
    for line in markdown.splitlines():
        text = line.strip()
        if not text or text.startswith(("#", "|", "```", ">")):
            continue
        text = LIST_PREFIX.sub("", text)
        out += [s.strip() for s in SENTENCE_END.split(text) if s.strip()]
    return out


def needs_citation(sentence: str) -> bool:
    plain = re.sub(r"[*_`]", "", sentence).strip()
    return (
        not MARKER.search(sentence) and len(plain.split()) >= MIN_WORDS and not plain.endswith(":")
    )


def find_uncited(sections: list[DraftSection]) -> list[tuple[int, str]]:
    """(section index, sentence) for every sentence that needs a marker and has none."""
    return [
        (n, s)
        for n, sec in enumerate(sections)
        for s in sentences(sec.markdown)
        if needs_citation(s)
    ]


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def apply_fixes(
    sections: list[DraftSection],
    uncited: list[tuple[int, str]],
    fixes: CitationFixes,
    known: set[str],
) -> tuple[list[DraftSection], int, list[str]]:
    """Add markers and remove sentences, but only for sentences code listed as uncited.

    The same sentence can sit in two sections: a fix goes to the section it names, or to every
    copy when the name does not match.
    """
    places: dict[str, list[tuple[int, str]]] = {}
    for n, s in uncited:
        places.setdefault(_norm(s), []).append((n, s))
    texts = [sec.markdown for sec in sections]
    added, removed = 0, []
    for fix in fixes.fixed_sentences:
        hits = places.get(_norm(fix.original), [])
        ids = list(dict.fromkeys(i for i in marker_ids(fix.fixed) if i in known))
        named = [(n, s) for n, s in hits if sections[n].title == fix.section_title]
        for n, original in (named or hits) if ids else []:
            if original in texts[n]:
                texts[n] = texts[n].replace(original, insert_markers(original, ids), 1)
                added += 1
    for sentence in fixes.removed_sentences:
        for n, original in places.get(_norm(sentence), []):
            if original in texts[n]:
                texts[n] = remove_sentence(texts[n], original)
                if original not in removed:
                    removed.append(original)
    return (
        [
            DraftSection(title=sec.title, markdown=text)
            for sec, text in zip(sections, texts, strict=True)
        ],
        added,
        removed,
    )


def answered(fixes: CitationFixes) -> bool:
    return bool(fixes.fixed_sentences or fixes.removed_sentences or fixes.kept_sentences)


def remove_unaccounted(
    sections: list[DraftSection], fixes: CitationFixes
) -> tuple[list[DraftSection], list[str]]:
    """After `apply_fixes`: remove every sentence still without a marker that the model did not
    keep as framing. It has no source behind it: the model said nothing about it, or cited an id
    no verified claim backs (D59)."""
    kept = {_norm(s) for s in fixes.kept_sentences}
    texts = [sec.markdown for sec in sections]
    removed: list[str] = []
    for n, sentence in find_uncited(sections):
        if _norm(sentence) in kept or sentence not in texts[n]:
            continue
        texts[n] = remove_sentence(texts[n], sentence)
        if sentence not in removed:
            removed.append(sentence)
    return [
        DraftSection(title=sec.title, markdown=text)
        for sec, text in zip(sections, texts, strict=True)
    ], removed


def remove_sentence(markdown: str, sentence: str) -> str:
    lines = []
    for line in markdown.split("\n"):
        if sentence in line:
            line = line.replace(sentence, "", 1)
            line = re.sub(r"[ \t]{2,}", " ", line).rstrip()
            if EMPTY_ITEM.fullmatch(line):
                continue  # the sentence was the whole bullet or paragraph
        lines.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# ------------------------------------------------------------------ references

IEEE_MONTHS = [
    "Jan.",
    "Feb.",
    "Mar.",
    "Apr.",
    "May",
    "June",
    "July",
    "Aug.",
    "Sept.",
    "Oct.",
    "Nov.",
    "Dec.",
]


def _apa_name(name: str) -> str:
    parts = name.replace(",", " ").split()
    if len(parts) < 2:
        return name.strip()
    return f"{parts[-1]}, {' '.join(p[0] + '.' for p in parts[:-1])}"


def _ieee_name(name: str) -> str:
    parts = name.replace(",", " ").split()
    if len(parts) < 2:
        return name.strip()
    return f"{' '.join(p[0] + '.' for p in parts[:-1])} {parts[-1]}"


def _join(names: list[str], last_sep: str) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + f"{last_sep}{names[-1]}"


def format_reference(s: RankedSource, style: str, today: dt.date) -> str:
    site = s.publisher or domain(s.url)
    title = s.title.rstrip(". ")
    asks = title.endswith(("?", "!"))  # "Is it?" takes no extra full stop or comma
    if style == "ieee":
        names = [_ieee_name(a) for a in s.authors[:6]]
        last = " and " if len(names) == 2 else ", and "
        who = (_join(names, last) + (" et al." if len(s.authors) > 6 else "")) or site
        quoted = f'"{title}"' if asks else f'"{title},"'
        if s.kind == "paper":
            return f"{who}, {quoted} *{site}*, {s.year or 'n.d.'}. [Online]. Available: {s.url}"
        accessed = f"{IEEE_MONTHS[today.month - 1]} {today.day}, {today.year}"
        return f"{who}, {quoted} {site}. Accessed: {accessed}. [Online]. Available: {s.url}"

    names = [_apa_name(a) for a in s.authors[:20]]
    who = _join(names, ", & ") if names else site
    year = s.year or "n.d."
    stop = "" if asks else "."
    if s.kind == "paper":
        return f"{who} ({year}). {title}{stop} *{site}*. {s.url}"
    where = "" if who == site else f" {site}."
    when = f"{today:%B} {today.day}, {today.year}"
    return f"{who}. ({year}). *{title}*{stop}{where} Retrieved {when}, from {s.url}"


def build_references(
    texts: Iterable[str], sources: dict[str, RankedSource], style: str, today: dt.date
) -> list[Reference]:
    used = {i for t in texts for i in marker_ids(t) if i in sources}
    order = sorted(used, key=lambda i: int(i[1:]))
    return [Reference(id=i, formatted=format_reference(sources[i], style, today)) for i in order]


# ------------------------------------------------------------------ agent


def claims_text(claims: list[VerifiedClaim]) -> str:
    return "\n".join(f"- {truncate(c.claim, 260)} [{', '.join(c.source_ids)}]" for c in claims)


async def run(state: ResearchState, config: RunnableConfig) -> dict:
    draft = state["draft"]
    style = state.get("citation_style", "apa")
    sources = {s.id: s for s in state.get("ranked_sources", []) if s.keep}
    known = set(sources)
    claims = [c for c in state.get("verified_claims", []) if c.status in ("supported", "weak")]

    async with AgentSpan(AGENT, config) as span:
        sections, bad = [], []
        for sec in [DraftSection(title=SUMMARY, markdown=draft.summary), *draft.sections]:
            text, removed_ids = strip_unknown(normalise_markers(sec.markdown), known)
            bad += removed_ids
            sections.append(DraftSection(title=sec.title, markdown=text))
        if bad:
            span.warn(
                f"Removed markers for sources that do not exist: {', '.join(sorted(set(bad)))}"
            )

        removed: list[str] = []
        uncited = find_uncited(sections)
        if uncited:  # with no claims left, the model can only keep or remove sentences
            span.log(f"{plural(len(uncited), 'sentence')} without a citation; matching to claims")
            fixes = await span.llm(
                CitationFixes,
                {
                    "uncited_sentences": "\n".join(
                        f'- [{sections[n].title}] "{s}"' for n, s in uncited
                    ),
                    "verified_claims": claims_text(claims),
                },
            )
            # a marker the model adds must point to a source behind a verified claim
            backed = {i for c in claims for i in c.source_ids} & known
            sections, added, removed = apply_fixes(sections, uncited, fixes, backed)
            if answered(fixes):
                sections, dropped = remove_unaccounted(sections, fixes)
                removed += [s for s in dropped if s not in removed]
            else:  # an empty reply is a failed call, not a verdict on every sentence
                span.warn(
                    f"The model returned no decisions; {plural(len(uncited), 'sentence')} "
                    "stay without a citation"
                )
            span.log(f"Added markers to {plural(added, 'sentence')}, removed {len(removed)}")
            for sentence in removed:
                span.warn(f"Removed a sentence no source supports: {truncate(sentence, 140)}")

        texts = [sec.markdown for sec in sections]
        check = check_markers(texts, known)
        if not check.ok:  # cannot happen after strip_unknown; never let it through anyway
            raise AgentError(AGENT, f"unknown citation ids survived: {check.unknown}")
        references = build_references(texts, sources, style, dt.date.today())
        span.log(
            f"{plural(check.total, 'citation')}, {plural(len(references), 'reference')} "
            f"({style.upper()})"
        )
        report = CitedReport(
            title=draft.title,
            summary=sections[0].markdown,
            sections=sections[1:],
            references=references,
            removed_claims=removed,
        )
    return {"report": report, **span.bookkeeping()}
