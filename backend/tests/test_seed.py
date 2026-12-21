"""Demo runs survive a round trip: export from one database, load into an empty one."""

from pathlib import Path

import pytest

from app.db.models import AgentEvent, ClaimRow, ReportRow, Run, SourceRow
from app.db.seed import EMAIL_REMOVED, export_runs, import_runs, scrub_emails, seed_from_file
from app.db.session import init_db, make_engine, make_session_factory
from app.db.store import RunStore


async def _db(path: Path):  # noqa: ANN202
    engine = make_engine(path)
    await init_db(engine)
    return engine, make_session_factory(engine)


async def test_export_then_import_into_an_empty_database(tmp_path: Path) -> None:
    src_engine, src = await _db(tmp_path / "a.db")
    dst_engine, dst = await _db(tmp_path / "b.db")
    try:
        async with src() as db:
            db.add(Run(id="r_1", question="Why?", depth="quick", status="done", report_id="rep_1"))
            db.add(Run(id="r_2", question="Half done", depth="quick", status="running"))
            await db.flush()
            db.add(SourceRow(run_id="r_1", id="S1", url="https://a.org", title="A", kind="web"))
            db.add(ClaimRow(run_id="r_1", text="c", source_ids=["S1"], status="supported"))
            db.add(ReportRow(id="rep_1", run_id="r_1", title="T", summary="s", markdown="m [S1]"))
            for seq in (1, 2):
                db.add(AgentEvent(run_id="r_1", seq=seq, type="agent_log", data={"n": seq}))
            await db.commit()

        data = await export_runs(src, ["r_1"])
        with pytest.raises(ValueError, match="not a finished run"):
            await export_runs(src, ["r_2"])

        assert await import_runs(dst, data) == 1
        assert await import_runs(dst, data) == 0  # already there: nothing is duplicated
        store = RunStore(dst)
        assert (await store.get_run("r_1")).status == "done"
        assert [e.seq for e in await store.events_after("r_1")] == [1, 2]
        report = await store.get_report("rep_1")
        assert report is not None
        assert (await store.latest_done_run("quick")).id == "r_1"
    finally:
        await src_engine.dispose()
        await dst_engine.dispose()


async def test_missing_file_seeds_nothing(tmp_path: Path) -> None:
    engine, sessions = await _db(tmp_path / "c.db")
    try:
        assert await seed_from_file(sessions, tmp_path / "none.json") == 0
        with pytest.raises(ValueError, match="format"):
            await import_runs(sessions, {"format": 99, "runs": []})
    finally:
        await engine.dispose()


def test_email_addresses_are_removed_but_urls_stay() -> None:
    data = {
        "excerpt": "Email: a.writer99@gmail.com The questionnaire was used.",
        "list": ["contact x_y@uni.edu.pk today", "https://medium.com/@someone/post"],
        "n": 3,
    }
    clean = scrub_emails(data)
    assert clean["excerpt"] == f"Email: {EMAIL_REMOVED} The questionnaire was used."
    assert clean["list"] == [f"contact {EMAIL_REMOVED} today", "https://medium.com/@someone/post"]
    assert clean["n"] == 3
