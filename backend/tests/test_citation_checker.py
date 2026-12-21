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
