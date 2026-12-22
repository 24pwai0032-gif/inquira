"""The Phase 3 API end to end: a run driven only over HTTP, with the fake team (no network).

Covers both pauses, the SSE stream (and reconnecting with Last-Event-ID), the three export
formats, replay, the quota check, cancel, conflicts, a failing run and a server restart.
"""

import asyncio
import io
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docx
import httpx
import pytest
from fastapi import FastAPI
from pypdf import PdfReader

from app.agents.citation import marker_ids
from app.core.config import Settings
from app.main import create_app
from tests.fakes import FakeLLMClient, FakePapers, FakeTavily, make_services, make_settings
from tests.test_graph import QUESTION, FakeTeam, search_results

POLL_S = 0.02
WAIT_S = 15.0


@dataclass
class Api:
    client: httpx.AsyncClient
    app: FastAPI
    team: FakeTeam
    llm: FakeLLMClient

    async def start(self, **body: Any) -> dict:
        response = await self.client.post("/api/runs", json={"question": QUESTION, **body})
        assert response.status_code == 201, response.text
        return response.json()

    async def run(self, run_id: str) -> dict:
        response = await self.client.get(f"/api/runs/{run_id}")
        assert response.status_code == 200, response.text
        return response.json()

    async def wait_for(self, run_id: str, *statuses: str) -> dict:
        async def poll() -> dict:
            while True:
                run = await self.run(run_id)
                if run["status"] in statuses:
                    return run
                await asyncio.sleep(POLL_S)

        return await asyncio.wait_for(poll(), WAIT_S)

    async def events(self, path: str, **headers: str) -> list[tuple[int, str, dict]]:
        response = await self.client.get(path, headers=headers)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        return parse_sse(response.text)


def parse_sse(body: str) -> list[tuple[int, str, dict]]:
    events = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.split("\n"):
            if line and not line.startswith(":"):
                key, _, value = line.partition(":")
                fields[key] = value.removeprefix(" ")
        if "data" in fields:
            events.append((int(fields["id"]), fields["event"], json.loads(fields["data"])))
    return events


@asynccontextmanager
async def serve(settings: Settings, team: FakeTeam) -> AsyncIterator[Api]:
    llm = FakeLLMClient(team)

    async def services(s: Settings):  # noqa: ANN202
        return await make_services(
            s, llm, tavily=FakeTavily(search_results), papers=FakePapers(), cache=False
        )

    app = create_app(settings, services_factory=services)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield Api(client, app, team, llm)


def api_settings(tmp_path: Path, **overrides: Any) -> Settings:
    return make_settings(
        tmp_path, checkpoint_db=str(tmp_path / "checkpoints.db"), max_research_rounds=1, **overrides
    )


@pytest.fixture
async def api(tmp_path: Path) -> AsyncIterator[Api]:
    async with serve(api_settings(tmp_path), FakeTeam(clarify=True)) as a:
        yield a


async def finish(api: Api, **body: Any) -> dict:
    """Start a run, answer the Clarifier, approve the plan, wait for the report."""
    run_id = (await api.start(**body))["run_id"]
    await api.wait_for(run_id, "awaiting_answers")
    response = await api.client.post(
        f"/api/runs/{run_id}/answers", json={"answers": {"0": "Pakistan", "1": "2020 to 2025"}}
    )
    assert response.status_code == 200, response.text
    await api.wait_for(run_id, "awaiting_plan")
    response = await api.client.post(f"/api/runs/{run_id}/plan", json={"approved": True})
    assert response.status_code == 200, response.text
    return await api.wait_for(run_id, "done", "failed")


# --------------------------------------------------------------------------- the happy path


async def test_a_full_run_driven_only_through_the_api(api: Api) -> None:
    created = await api.start()
    assert created["status"] == "running"
    assert created["estimated_llm_calls"] > 0
    run_id = created["run_id"]

    paused = await api.wait_for(run_id, "awaiting_answers")
    assert paused["pending"] == {"type": "clarify", "questions": ["Which region?", "Which years?"]}

    await api.client.post(
        f"/api/runs/{run_id}/answers", json={"answers": {"0": "Pakistan", "1": "2020 to 2025"}}
    )
    paused = await api.wait_for(run_id, "awaiting_plan")
    assert paused["pending"]["type"] == "plan_review"
    assert paused["plan"]["sub_questions"]

    await api.client.post(f"/api/runs/{run_id}/plan", json={"approved": True})
    done = await api.wait_for(run_id, "done", "failed")
    assert done["status"] == "done", done["error"]
    assert done["report_id"] == run_id.replace("r_", "rep_", 1)
    assert done["llm_calls"] > 0 and done["total_tokens"] > 0
    assert done["pending"] is None


async def test_a_stream_opened_as_the_run_ends_still_gets_run_done(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run finishes between the stream reading the stored events and checking the status."""
    done = await finish(api)
    runs = api.app.state.runs
    read = runs.store.events_after
    calls = 0

    async def first_read_just_before_run_done(run_id: str, seq: int = 0) -> list:
        nonlocal calls
        calls += 1
        rows = await read(run_id, seq)
        return rows[:-1] if calls == 1 else rows

    monkeypatch.setattr(runs.store, "events_after", first_read_just_before_run_done)
    events = await api.events(f"/api/runs/{done['id']}/stream")

    assert events[-1][1] == "run_done"
    assert [seq for seq, _, _ in events] == list(range(1, len(events) + 1))


async def test_the_stream_shows_every_step_in_order(tmp_path: Path) -> None:
    team = FakeTeam(clarify=True, more_research=True, review_scores=[0.5, 0.9])
    async with serve(make_settings(tmp_path, checkpoint_db=str(tmp_path / "cp.db")), team) as api:
        done = await finish(api)
        events = await api.events(f"/api/runs/{done['id']}/stream")

        seqs = [seq for seq, _, _ in events]
        assert seqs == list(range(1, len(events) + 1))
        types = [kind for _, kind, _ in events]
        assert types[0] == "run_started" and types[-1] == "run_done"
        for kind in ("clarify_needed", "plan_ready", "source_ranked", "review_scored", "loop"):
            assert kind in types
        started = {data["agent"] for _, kind, data in events if kind == "agent_started"}
        assert {"clarifier", "planner", "web_researcher", "source_evaluator", "analyst"} <= started
        assert {"fact_checker", "writer", "citation", "reviewer"} <= started
        assert all(data["run_id"] == done["id"] and data["ts"] for _, _, data in events)
        assert events[-1][2]["report_id"] == done["report_id"]
        found = {d["source"]["url"] for _, k, d in events if k == "source_found"}
        ranked = [d for _, k, d in events if k == "source_ranked"]
        assert ranked and all(d["url"] in found and d["id"].startswith("S") for d in ranked)


async def test_a_client_that_connects_early_gets_live_events_through_both_pauses(api: Api) -> None:
    run_id = (await api.start())["run_id"]
    listening = asyncio.create_task(api.events(f"/api/runs/{run_id}/stream"))
    await api.wait_for(run_id, "awaiting_answers")
    assert not listening.done()  # a pause keeps the stream open

    await api.client.post(f"/api/runs/{run_id}/answers", json={"answers": ["Pakistan"]})
    await api.wait_for(run_id, "awaiting_plan")
    await api.client.post(f"/api/runs/{run_id}/plan", json={"approved": True})
    events = await asyncio.wait_for(listening, WAIT_S)

    assert [seq for seq, _, _ in events] == list(range(1, len(events) + 1))
    assert events[-1][1] == "run_done"
    stored = await api.events(f"/api/runs/{run_id}/stream")
    assert events == stored


async def test_reconnecting_with_last_event_id_skips_what_the_client_has(api: Api) -> None:
    done = await finish(api)
    events = await api.events(f"/api/runs/{done['id']}/stream", **{"Last-Event-ID": "5"})
    assert events[0][0] == 6
    assert events[-1][1] == "run_done"


async def test_every_citation_in_the_report_points_to_a_stored_source(api: Api) -> None:
    done = await finish(api)
    listed = (await api.client.get("/api/reports")).json()
    assert [r["id"] for r in listed] == [done["report_id"]]
    assert listed[0]["question"] == QUESTION and listed[0]["sources"] > 0

    report = (await api.client.get(f"/api/reports/{done['report_id']}")).json()
    kept = {s["id"] for s in report["sources"] if s["keep"]}
    cited = set(marker_ids(report["markdown"]))
    assert cited and cited <= kept
    assert {r["id"] for r in report["references"]} == cited
    assert all(c["status"] in {"supported", "weak", "unsupported"} for c in report["claims"])


async def test_the_three_export_formats_open(api: Api) -> None:
    done = await finish(api)
    url = f"/api/reports/{done['report_id']}/export"

    md = await api.client.get(url, params={"format": "md"})
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert 'filename="ai-tutors-in-pakistan.md"' in md.headers["content-disposition"]
    assert md.text.startswith("# AI tutors in Pakistan") and "## References" in md.text

    pdf = await api.client.get(url, params={"format": "pdf"})
    assert pdf.headers["content-type"] == "application/pdf"
    text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "AI tutors in Pakistan" in text and "References" in text

    word = await api.client.get(url, params={"format": "docx"})
    assert word.headers["content-disposition"].endswith('.docx"')
    paragraphs = [p.text for p in docx.Document(io.BytesIO(word.content)).paragraphs]
    assert "AI tutors in Pakistan" in paragraphs and "References" in paragraphs

    bad = await api.client.get(url, params={"format": "html"})
    assert bad.status_code == 422


async def test_an_edited_plan_replaces_the_original(api: Api) -> None:
    run_id = (await api.start())["run_id"]
    await api.wait_for(run_id, "awaiting_answers")
    await api.client.post(f"/api/runs/{run_id}/answers", json={"answers": ["Pakistan", "Recent"]})
    plan = (await api.wait_for(run_id, "awaiting_plan"))["plan"]
    plan["sub_questions"] = plan["sub_questions"][:2] + [
        {
            "id": "Q9",
            "text": "How do rural schools use AI tutors?",
            "search_queries": ["rural schools ai tutors", "rural pakistan ai tutor"],
            "needs_papers": False,
        }
    ]
    response = await api.client.post(f"/api/runs/{run_id}/plan", json={"plan": plan})
    assert response.status_code == 200, response.text
    done = await api.wait_for(run_id, "done", "failed")
    texts = [q["text"] for q in done["plan"]["sub_questions"]]
    assert "How do rural schools use AI tutors?" in texts


async def test_auto_approve_runs_without_pauses(tmp_path: Path) -> None:
    async with serve(api_settings(tmp_path), FakeTeam(clarify=True)) as api:
        run_id = (await api.start(auto_approve=True))["run_id"]
        done = await api.wait_for(run_id, "done", "failed")
        assert done["status"] == "done", done["error"]


# --------------------------------------------------------------------------- replay


async def test_replay_streams_a_stored_run_without_any_llm_call(api: Api) -> None:
    done = await finish(api)
    live = await api.events(f"/api/runs/{done['id']}/stream")
    calls = len(api.llm.requests)

    replay = await api.events(f"/api/replay/{done['id']}/stream?speed=20&max_gap=0")
    assert [kind for _, kind, _ in replay] == [kind for _, kind, _ in live]
    assert all(data["replay"] is True for _, _, data in replay)

    response = await api.client.post("/api/runs", json={"question": QUESTION, "replay": True})
    assert response.status_code == 201
    assert response.json() == {
        "run_id": done["id"],
        "status": "replay",
        "estimated_llm_calls": 0,
        "replay": True,
    }
    assert len(api.llm.requests) == calls


async def test_replay_mode_never_starts_a_real_run(tmp_path: Path) -> None:
    async with serve(api_settings(tmp_path), FakeTeam(clarify=True)) as api:
        done = await finish(api)
        api.app.state.settings.replay_mode = True
        calls = len(api.llm.requests)
        response = await api.client.post("/api/runs", json={"question": "Something else entirely"})
        assert response.json()["run_id"] == done["id"]
        assert len(api.llm.requests) == calls


async def test_replay_without_a_finished_run_is_a_404(api: Api) -> None:
    response = await api.client.post("/api/runs", json={"question": QUESTION, "replay": True})
    assert response.status_code == 404
    assert (await api.client.get("/api/replay/r_nothing/stream")).status_code == 404


# --------------------------------------------------------------------------- quota and usage


async def test_usage_shows_requests_and_runs_left(api: Api) -> None:
    await api.app.state.runs.deps.usage.record("openai/gpt-oss-120b", requests=10, tokens=500)
    usage = (await api.client.get("/api/usage")).json()
    large = next(m for m in usage["models"] if m["tier"] == "large")
    assert large == {
        "tier": "large",
        "model": "openai/gpt-oss-120b",
        "requests": 10,
        "limit": 100,
        "tokens": 500,
    }
    assert usage["runs_left"] == {"quick": 290 // 25, "standard": 290 // 35, "deep": 290 // 48}
    assert usage["replay_mode"] is False


async def test_a_run_is_refused_when_the_quota_is_spent(tmp_path: Path) -> None:
    settings = api_settings(tmp_path, rpd_large=8, rpd_medium=8, rpd_small=8)
    async with serve(settings, FakeTeam()) as api:
        response = await api.client.post("/api/runs", json={"question": QUESTION})
        assert response.status_code == 429
        body = response.json()
        assert body["error"] == "quota"
        assert body["runs_left"] == {"quick": 0, "standard": 0, "deep": 0}
        assert "replay mode" in body["message"]
        assert api.llm.requests == []


# --------------------------------------------------------------------------- errors


async def test_cancel_a_paused_run(api: Api) -> None:
    run_id = (await api.start())["run_id"]
    await api.wait_for(run_id, "awaiting_answers")
    response = await api.client.post(f"/api/runs/{run_id}/cancel")
    assert response.json()["status"] == "cancelled"

    events = await api.events(f"/api/runs/{run_id}/stream")
    assert events[-1][1] == "run_error" and events[-1][2]["cancelled"] is True
    assert (await api.client.post(f"/api/runs/{run_id}/cancel")).status_code == 409
    answers = await api.client.post(f"/api/runs/{run_id}/answers", json={"answers": ["x"]})
    assert answers.status_code == 409


async def test_wrong_step_and_unknown_runs(api: Api) -> None:
    run_id = (await api.start())["run_id"]
    await api.wait_for(run_id, "awaiting_answers")
    plan = await api.client.post(f"/api/runs/{run_id}/plan", json={"approved": True})
    assert plan.status_code == 409
    refuse = await api.client.post(f"/api/runs/{run_id}/plan", json={"approved": False})
    assert refuse.status_code == 422

    for method, path in [
        ("GET", "/api/runs/r_missing"),
        ("GET", "/api/runs/r_missing/stream"),
        ("POST", "/api/runs/r_missing/cancel"),
        ("GET", "/api/reports/rep_missing"),
        ("GET", "/api/reports/rep_missing/export"),
    ]:
        assert (await api.client.request(method, path)).status_code == 404, path
    short = await api.client.post("/api/runs", json={"question": "Why?"})
    assert short.status_code == 422


class BrokenPlanner(FakeTeam):
    def ResearchPlan(self, text: str) -> dict:  # noqa: N802
        raise RuntimeError("planner exploded")


async def test_a_failing_run_ends_with_a_clear_error(tmp_path: Path) -> None:
    async with serve(api_settings(tmp_path), BrokenPlanner()) as api:
        run_id = (await api.start(auto_approve=True))["run_id"]
        failed = await api.wait_for(run_id, "done", "failed")
        assert failed["status"] == "failed"
        assert "Unexpected error (RuntimeError)" in failed["error"]
        events = await api.events(f"/api/runs/{run_id}/stream")
        assert events[-1][1] == "run_error"
        assert events[-1][2]["message"] == failed["error"]


async def test_a_paused_run_survives_a_server_restart(tmp_path: Path) -> None:
    settings = api_settings(tmp_path)
    async with serve(settings, FakeTeam(clarify=True)) as api:
        run_id = (await api.start())["run_id"]
        await api.wait_for(run_id, "awaiting_answers")
        busy = (await api.start(auto_approve=True))["run_id"]

    async with serve(settings, FakeTeam(clarify=True)) as api:
        orphan = await api.run(busy)
        if orphan["status"] != "done":  # it was still working when the server stopped
            assert orphan["status"] in {"failed", "cancelled"}
        paused = await api.run(run_id)
        assert paused["status"] == "awaiting_answers"
        assert paused["pending"]["type"] == "clarify"
        await api.client.post(f"/api/runs/{run_id}/answers", json={"answers": ["Pakistan"]})
        await api.wait_for(run_id, "awaiting_plan")
        await api.client.post(f"/api/runs/{run_id}/plan", json={"approved": True})
        done = await api.wait_for(run_id, "done", "failed")
        assert done["status"] == "done", done["error"]
        events = await api.events(f"/api/runs/{run_id}/stream")
        assert [seq for seq, _, _ in events] == list(range(1, len(events) + 1))
