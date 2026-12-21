"""Export a report. Markdown now (used by the CLI and the Reviewer); PDF and DOCX in Phase 3."""

from app.schemas.agents import CitedReport


def to_markdown(report: CitedReport, *, references: bool = True) -> str:
    lines = [f"# {report.title}", "", "## Summary", "", report.summary.strip(), ""]
    for sec in report.sections:
        lines += [f"## {sec.title}", "", sec.markdown.strip(), ""]
    if references and report.references:
        lines += ["## References", ""]
        lines += [f"- [{r.id}] {r.formatted}" for r in report.references]
        lines.append("")
    return "\n".join(lines)
