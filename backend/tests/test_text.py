from app.core.text import plural


def test_plural_counts_read_naturally() -> None:
    assert plural(1, "sentence") == "1 sentence"
    assert plural(0, "sentence") == "0 sentences"
    assert plural(3, "batch") == "3 batches"
    assert plural(2, "fix") == "2 fixes"
    assert plural(2, "key claim") == "2 key claims"
    assert plural(4, "person", "people") == "4 people"


def test_source_titles_lose_html_tags() -> None:
    from app.schemas.agents import Source

    s = Source(
        id="tmp-1",
        url="https://x.org",
        title="Close Gaps<sup>1</sup>  <b>now</b>",
        kind="web",
        snippet="",
    )
    assert s.title == "Close Gaps1 now"
    assert (
        Source(id="t", url="u", title="a < b and c > d", kind="web", snippet="").title
        == "a < b and c > d"
    )


def test_pdf_text_keeps_latin_names_readable() -> None:
    from app.services.export import pdf_safe

    assert (
        pdf_safe("Valan\u010dius, R. and \u0141ukasz W\u00f3jcik")
        == "Valancius, R. and Lukasz W\u00f3jcik"
    )
    assert pdf_safe("CO\u2082 \u2248 400 ppm, caf\u00e9") == "CO2 ~ 400 ppm, caf\u00e9"
    assert (
        pdf_safe("\u0627\u0644\u0639\u0631\u0628\u064a\u0629")
        == "\u0627\u0644\u0639\u0631\u0628\u064a\u0629"
    )  # other scripts untouched
