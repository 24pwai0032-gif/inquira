"""Reports: list, read (with sources and claims), export as Markdown, PDF or DOCX."""

import asyncio
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from app.db.store import cited_report
from app.schemas.api import ClaimOut, ReportOut, ReportSummary, SourceOut
from app.services.export import ExportMeta, to_docx, to_markdown, to_pdf

router = APIRouter(prefix="/reports", tags=["reports"])

MEDIA = {
    "md": "text/markdown; charset=utf-8",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@router.get("", response_model=list[ReportSummary])
async def list_reports(
    request: Request, limit: int = Query(50, ge=1, le=200)
) -> list[ReportSummary]:
    rows = await request.app.state.store.list_reports(limit)
    return [
        ReportSummary(
            id=rep.id,
            run_id=run.id,
            title=rep.title,
            question=run.question,
            depth=run.depth,
            created_at=rep.created_at,
            review_score=(rep.review or {}).get("overall"),
            sources=count,
        )
        for rep, run, count in rows
    ]


async def load(request: Request, report_id: str):  # noqa: ANN201
    found = await request.app.state.store.get_report(report_id)
    if found is None:
        raise HTTPException(404, f"No report {report_id}.")
    return found


@router.get("/{report_id}", response_model=ReportOut)
async def get_report(report_id: str, request: Request) -> ReportOut:
    rep, run, sources, claims = await load(request, report_id)
    return ReportOut(
        **rep.model_dump(exclude={"created_at"}),
        created_at=rep.created_at,
        question=run.question,
        depth=run.depth,
        sources=[SourceOut(**s.model_dump(exclude={"run_id"})) for s in sources],
        claims=[ClaimOut(**c.model_dump(exclude={"id", "run_id"})) for c in claims],
    )


def file_name(title: str, ext: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "report"
    return f"{slug}.{ext}"


@router.get("/{report_id}/export")
async def export_report(
    report_id: str, request: Request, format: Literal["md", "pdf", "docx"] = "md"
) -> Response:
    rep, run, _, _ = await load(request, report_id)
    report = cited_report(rep)
    meta = ExportMeta(
        question=run.question,
        created=f"{rep.created_at.day} {rep.created_at:%B %Y}",
        review_score=(rep.review or {}).get("overall"),
    )
    # PDF and DOCX building is CPU work; a thread keeps live run streams flowing meanwhile.
    if format == "pdf":
        body = await asyncio.to_thread(to_pdf, report, meta)
    elif format == "docx":
        body = await asyncio.to_thread(to_docx, report, meta)
    else:
        body = to_markdown(report).encode("utf-8")
    disposition = f'attachment; filename="{file_name(rep.title, format)}"'
    return Response(body, media_type=MEDIA[format], headers={"Content-Disposition": disposition})
