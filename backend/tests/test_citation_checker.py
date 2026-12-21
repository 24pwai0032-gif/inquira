"""Source ids and citation markers: the core of 'every citation points to a stored source'."""

from app.agents.citation import check_markers, marker_ids
from app.agents.source_evaluator import assign_ids, remap_findings
from app.schemas.agents import Finding, Source
from app.tools.urls import normalize_url, temp_source_id


def src(url: str, title: str = "t") -> Source:
    return Source(id=temp_source_id(url), url=url, title=title, kind="web", snippet="s")


def test_normalize_url_ignores_scheme_www_tracking_and_trailing_slash() -> None:
    a = normalize_url("http://www.Example.org/report/?utm_source=x&id=3#top")
    b = normalize_url("https://example.org/report?id=3")
    assert a == b


def test_ids_are_assigned_in_order_and_duplicates_merge() -> None:
    sources = [
        src("https://a.org/1"),
        src("https://b.org/2"),
        src("http://www.a.org/1/"),  # same page as the first
    ]
    ranked, id_map = assign_ids([], sources)
    assert [s.id for s in ranked] == ["S1", "S2"]
    assert id_map[sources[2].id] == "S1"


def test_one_paper_from_several_sites_is_one_source() -> None:
    title = "AI in Pakistani Schools: Adoption, Usage, and Perceived Impact"
    sources = [
        src("https://arxiv.org/abs/2509.25293v1", title),
        src("https://ar5iv.labs.arxiv.org/html/2509.25293", f"[2509.25293] {title}"),
        src("https://arxiv.org/pdf/2509.25293", "AI in Pakistani Schools"),
        src("https://www.semanticscholar.org/paper/abc", title.upper() + "."),
        src("https://a.org/home", "Home"),
        src("https://b.org/home", "Home"),  # short titles never merge
    ]
    ranked, id_map = assign_ids([], sources)
    assert [s.id for s in ranked] == ["S1", "S2", "S3"]
    assert {id_map[s.id] for s in sources[:4]} == {"S1"}


def test_ids_are_stable_across_research_rounds() -> None:
    round1, _ = assign_ids([], [src("https://a.org"), src("https://b.org")])
    round2, id_map = assign_ids(round1, [src("https://c.org"), src("https://a.org")])
    assert [s.id for s in round2] == ["S1", "S2", "S3"]
    assert round2[2].url == "https://c.org"
    assert id_map[temp_source_id("https://a.org")] == "S1"


def test_findings_are_remapped_and_unknown_ids_dropped() -> None:
    a, b = src("https://a.org"), src("https://b.org")
    _, id_map = assign_ids([], [a, b])
    findings = [
        Finding(sub_question_id="Q1", claim="c1", source_ids=[a.id, b.id, a.id], quote="q"),
        Finding(sub_question_id="Q1", claim="c2", source_ids=["tmp-unknown"], quote="q"),
    ]
    out = remap_findings(findings, id_map)
    assert len(out) == 1
    assert out[0].source_ids == ["S1", "S2"]


def test_marker_ids_reads_single_and_grouped_markers() -> None:
    text = "Uptake rose [S3]. Costs fell [S3, S7]. Not a marker [3] or [Q1]."
    assert marker_ids(text) == ["S3", "S3", "S7"]


def test_check_markers_flags_ids_that_are_not_stored() -> None:
    check = check_markers(["Fine [S1].", "Invented [S9, S1]."], {"S1", "S2"})
    assert check.total == 3
    assert check.unknown == ["S9"]
    assert not check.ok


# ------------------------------------------------------------------ Phase 2 citation agent

import datetime as dt  # noqa: E402

from app.agents.citation import (  # noqa: E402
    answered,
    apply_fixes,
    build_references,
    find_uncited,
    format_reference,
    insert_markers,
    normalise_markers,
    remove_unaccounted,
    sentences,
    strip_unknown,
)
from app.schemas.agents import (  # noqa: E402
    CitationFixes,
    DraftSection,
    FixedSentence,
    RankedSource,
)

TODAY = dt.date(2026, 12, 21)


def test_marker_after_the_full_stop_moves_inside() -> None:
    assert normalise_markers("A rose. [S1] B fell.[S2, S3]") == "A rose [S1]. B fell [S2, S3]."


def test_unknown_ids_are_stripped_and_empty_markers_disappear() -> None:
    text, removed = strip_unknown("One [S1, S9]. Two [S8]. Three [S2].", {"S1", "S2"})
    assert text == "One [S1]. Two. Three [S2]."
    assert removed == ["S9", "S8"]


def test_insert_markers_keeps_the_words() -> None:
    assert insert_markers("Costs fell by 20%.", ["S3", "S4"]) == "Costs fell by 20% [S3, S4]."
    assert insert_markers("No full stop", ["S1"]) == "No full stop [S1]"


def test_sentences_skip_headings_and_strip_bullets() -> None:
    md = "### Sub\nFirst one here. Second one there.\n\n- A bullet point line.\n| a | b |"
    assert sentences(md) == ["First one here.", "Second one there.", "A bullet point line."]


def test_uncited_ignores_short_lines_list_intros_and_cited_sentences() -> None:
    secs = [
        DraftSection(
            title="A",
            markdown="Cited fact about the topic here [S1]. In short:\n"
            "- Key points to note in this list:\n"
            "This one is an uncited factual sentence about costs. Overall, yes.",
        )
    ]
    assert find_uncited(secs) == [(0, "This one is an uncited factual sentence about costs.")]


def test_fixes_only_touch_sentences_code_listed() -> None:
    sec = DraftSection(
        title="A",
        markdown="Costs rose by a third over five years. Prices fell in most cities last year.\n\n"
        "- Wages stayed flat across the region in 2024.",
    )
    uncited = find_uncited([sec])
    fixes = CitationFixes(
        fixed_sentences=[
            FixedSentence(
                section_title="A",
                original="Costs rose by a third over five years.",
                fixed="Costs rose sharply over five years [S2, S77].",  # reworded: words ignored
            ),
            FixedSentence(section_title="A", original="Not in the report.", fixed="x [S2]."),
        ],
        removed_sentences=["Wages stayed flat across the region in 2024.", "Some other text."],
    )
    out, added, removed = apply_fixes([sec], uncited, fixes, {"S2"})
    assert out[0].markdown == (
        "Costs rose by a third over five years [S2]. Prices fell in most cities last year."
    )
    assert added == 1 and removed == ["Wages stayed flat across the region in 2024."]


def source(**kw) -> RankedSource:
    base = dict(
        id="S1",
        url="https://www.example.org/page",
        title="AI tutors in schools.",
        kind="web",
        snippet="s",
        credibility=0.7,
        relevance=0.7,
        reason="r",
        keep=True,
    )
    return RankedSource(**{**base, **kw})


def test_apa_and_ieee_references_for_web_pages_and_papers() -> None:
    web = source(publisher="example.org", year=2024)
    assert format_reference(web, "apa", TODAY) == (
        "example.org. (2024). *AI tutors in schools*. Retrieved December 21, 2026, "
        "from https://www.example.org/page"
    )
    assert format_reference(web, "ieee", TODAY) == (
        'example.org, "AI tutors in schools," example.org. Accessed: Dec. 21, 2026. '
        "[Online]. Available: https://www.example.org/page"
    )
    pap = source(
        kind="paper",
        authors=["Ayesha Khan", "John Q. Smith"],
        year=2023,
        publisher="arXiv",
        url="https://arxiv.org/abs/1",
    )
    assert format_reference(pap, "apa", TODAY) == (
        "Khan, A., & Smith, J. Q. (2023). AI tutors in schools. *arXiv*. https://arxiv.org/abs/1"
    )
    assert format_reference(pap, "ieee", TODAY) == (
        'A. Khan and J. Q. Smith, "AI tutors in schools," *arXiv*, 2023. [Online]. '
        "Available: https://arxiv.org/abs/1"
    )


def test_a_title_ending_in_a_question_mark_gets_no_extra_stop() -> None:
    web = source(title="Could a four-day week work?", publisher="eures.europa.eu")
    assert "*Could a four-day week work?* Retrieved" in format_reference(web, "apa", TODAY)
    assert '"Could a four-day week work?" eures' in format_reference(web, "ieee", TODAY)
    pap = source(title="Does it help?", kind="paper", year=2020, publisher="arXiv")
    assert "Does it help? *arXiv*." in format_reference(pap, "apa", TODAY)


def test_markers_are_sorted_and_deduplicated() -> None:
    text = "Gains vary. [S32, S4, S27, S4] Fine [S2]."
    assert normalise_markers(text) == "Gains vary [S4, S27, S32]. Fine [S2]."


def test_references_list_only_cited_known_sources_in_id_order() -> None:
    sources = {i: source(id=i) for i in ("S1", "S2", "S10")}
    refs = build_references(["B [S10, S2].", "A [S2] and [S5]."], sources, "apa", TODAY)
    assert [r.id for r in refs] == ["S2", "S10"]


# ------------------------------------------------------- D59: every sentence gets a verdict

FRAMING = "These trends suggest both promise and real challenges ahead."
UNBACKED = "Pricing models vary from free access to paid premium plans."
FIXED_BAD_ID = "Enrolment grew by half in two provinces last year."
BACKED = "Test scores rose by a fifth in the pilot schools."


def _draft_section() -> DraftSection:
    return DraftSection(title="A", markdown=f"{BACKED} {FIXED_BAD_ID}\n\n- {UNBACKED}\n\n{FRAMING}")


def test_sentences_without_a_verdict_or_a_backed_marker_are_removed() -> None:
    sec = _draft_section()
    uncited = find_uncited([sec])
    fixes = CitationFixes(
        fixed_sentences=[
            FixedSentence(section_title="A", original=BACKED, fixed=f"{BACKED[:-1]} [S1]."),
            FixedSentence(section_title="A", original=FIXED_BAD_ID, fixed="x [S7]."),
        ],
        kept_sentences=[FRAMING],
    )  # UNBACKED is in no list
    out, added, removed = apply_fixes([sec], uncited, fixes, {"S1"})
    assert answered(fixes) and added == 1 and removed == []
    out, dropped = remove_unaccounted(out, fixes)
    assert out[0].markdown == f"Test scores rose by a fifth in the pilot schools [S1].\n\n{FRAMING}"
    assert dropped == [FIXED_BAD_ID, UNBACKED]


def test_an_empty_reply_is_not_a_verdict() -> None:
    assert not answered(CitationFixes(fixed_sentences=[]))


def _citation_state() -> dict:
    from app.schemas.agents import VerifiedClaim, WriterOutput

    return {
        "draft": WriterOutput(
            title="T", summary=f"{BACKED[:-1]} [S1].", sections=[_draft_section()]
        ),
        "ranked_sources": [source(id="S1")],
        "verified_claims": [
            VerifiedClaim(claim="scores rose", source_ids=["S1"], status="supported", note="")
        ],
        "citation_style": "apa",
    }


async def _run_citation(tmp_path, payload: dict):  # noqa: ANN202
    from app.agents import citation
    from tests.fakes import FakeLLMClient, make_services, make_settings, reply

    client = FakeLLMClient(lambda req: reply(payload))
    services = await make_services(make_settings(tmp_path), client)
    try:
        return await citation.run(_citation_state(), {"configurable": {"deps": services.deps}})
    finally:
        await services.close()


async def test_the_agent_drops_an_unbacked_fact_the_model_skipped(tmp_path) -> None:
    out = await _run_citation(
        tmp_path,
        {
            "fixed_sentences": [
                {"section_title": "A", "original": BACKED, "fixed": f"{BACKED[:-1]} [S1]."}
            ],
            "removed_sentences": [],
            "kept_sentences": [FRAMING],
        },
    )
    text = out["report"].sections[0].markdown
    assert UNBACKED not in text and FIXED_BAD_ID not in text and FRAMING in text
    assert out["report"].removed_claims == [FIXED_BAD_ID, UNBACKED]


async def test_the_agent_keeps_everything_when_the_model_returns_nothing(tmp_path) -> None:
    out = await _run_citation(
        tmp_path, {"fixed_sentences": [], "removed_sentences": [], "kept_sentences": []}
    )
    text = out["report"].sections[0].markdown
    assert UNBACKED in text and FIXED_BAD_ID in text and FRAMING in text
    assert out["report"].removed_claims == []
