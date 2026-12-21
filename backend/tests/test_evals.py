"""The eval judge and runner, with a fake API and a fake LLM (no network, no quota)."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.services.llm import estimate_tokens
from evals import run as eval_run
from evals.judge import EvalItem, build_prompt, code_checks, judge
from tests.fakes import FakeLLMClient, make_services, make_settings, prompt_text, reply

ITEM = EvalItem(
    id="e05",
    question="How effective are heat pumps in cold climates?",
    type="technical",
    must_cover=["COP", "cost", "noise"],
)


def source(
    n: int, keep: bool = True, snippet: str = "Heat pumps keep a COP of 2 at -15 C."
) -> dict:
    return {
        "id": f"S{n}",
        "url": f"https://www.example{n}.org/page",
        "title": f"Study {n}",
        "kind": "web",
        "authors": [],
        "year": 2024,
        "publisher": None,
        "snippet": snippet,
        "credibility": 0.8,
        "relevance": 0.8,
        "keep": keep,
        "reason": "",
    }


REPORT = {
    "id": "rep_1",
    "run_id": "r_1",
    "question": ITEM.question,
    "depth": "quick",
    "markdown": "# Heat pumps\n\nThey keep a COP of 2 at -15 C [S1]. "
    "Cost falls over time [S1, S2]. One more claim [S9].",
    "review": {"overall": 0.86},
    "sources": [source(1), source(2), source(3, keep=False)],
}
RUN = {
    "id": "r_1",
    "status": "done",
    "report_id": "rep_1",
    "llm_calls": 18,
    "total_tokens": 40000,
    "duration_s": 150.2,
    "research_round": 1,
    "revision": 0,
}


def judgement(score: float = 0.8) -> dict:
    c = {"score": score, "reason": "Fine."}
    return {
        "factual_accuracy": c,
        "citation_accuracy": {"score": 0.6, "reason": "One marker points to a missing source."},
        "completeness": c,
        "source_quality": c,
        "tool_efficiency": {"score": 1.0, "reason": "18 calls is within budget."},
    }


def test_code_checks_count_markers_sources_and_must_cover() -> None:
    c = code_checks(ITEM, RUN, REPORT)
    assert (c.markers, c.markers_valid, c.markers_valid_pct) == (4, 3, 75.0)
    assert (c.sources_kept, c.sources_dropped) == (2, 1)
    assert c.must_cover_found == ["COP", "cost"] and c.must_cover_missing == ["noise"]
    assert (c.llm_calls, c.tokens, c.seconds) == (18, 40000, 150.2)


def test_prompt_holds_the_report_stats_and_cited_excerpts() -> None:
    text = build_prompt(ITEM, RUN, REPORT, max_tokens=5000)
    assert REPORT["markdown"] in text
    assert "18 LLM calls" in text and "2 sources kept and 1 dropped" in text
    assert "S1 | kept | example1.org | Study 1 | Heat pumps keep a COP" in text
    assert "S3 | dropped | example3.org | Study 3" in text
    assert "Study 3 | Heat pumps" not in text  # uncited sources get no excerpt
    assert "COP, cost, noise" in text


def test_prompt_shrinks_excerpts_then_the_report_to_fit() -> None:
    long = dict(REPORT, sources=[source(i, snippet="word " * 200) for i in range(1, 40)])
    long["markdown"] = REPORT["markdown"] + " ".join(f"[S{i}]" for i in range(1, 40))
    roomy = build_prompt(ITEM, RUN, long, max_tokens=20_000)
    tight = build_prompt(ITEM, RUN, long, max_tokens=2500)
    assert estimate_tokens(tight) <= 2500 < estimate_tokens(roomy)
    huge = dict(long, markdown="Claim [S1]. " * 3000)
    cut = build_prompt(ITEM, RUN, huge, max_tokens=4000)
    assert "[report cut here to fit the judge]" in cut
    assert estimate_tokens(cut) <= 4500


async def test_judge_computes_mean_and_pass_in_code(tmp_path: Path) -> None:
    client = FakeLLMClient(lambda req: reply(judgement(0.8)))
    services = await make_services(make_settings(tmp_path), client)
    try:
        out = await judge(services.deps.llm, ITEM, RUN, REPORT)
    finally:
        await services.close()
    assert out.scores["citation_accuracy"] == 0.6
    assert out.mean == pytest.approx((0.8 * 3 + 0.6 + 1.0) / 5, abs=1e-3)
    assert out.passed is True
    assert out.model == "openai/gpt-oss-120b"  # the large tier
    assert "18 LLM calls" in prompt_text(client.requests[0])


def fake_api(started: list[dict[str, Any]]) -> httpx.MockTransport:
    """A finished run for e05; a new run for anything else finishes on the first poll."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api")
        if path == "/reports":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "rep_1",
                        "run_id": "r_1",
                        "question": ITEM.question,
                        "depth": "quick",
                        "created_at": "2026-12-21T10:00:00Z",
                        "title": "t",
                        "review_score": 0.86,
                        "sources": 2,
                    },
                ],
            )
        if path == "/usage":
            return httpx.Response(200, json={"runs_left": {"quick": 1}})
        if path == "/runs" and request.method == "POST":
            started.append(json.loads(request.content))
            return httpx.Response(201, json={"run_id": "r_2", "status": "queued"})
        if path.startswith("/runs/"):
            run_id = path.split("/")[2]
            return httpx.Response(200, json=dict(RUN, id=run_id, report_id=f"rep_{run_id[2:]}"))
        if path.startswith("/reports/"):
            return httpx.Response(200, json=dict(REPORT, id=path.split("/")[2]))
        return httpx.Response(404, json={"detail": "not found"})

    return httpx.MockTransport(handler)


async def test_runner_reuses_finished_runs_starts_new_ones_and_writes_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[dict[str, Any]] = []
    transport = fake_api(started)
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        eval_run.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw)
    )
    monkeypatch.setattr(eval_run.asyncio, "sleep", _no_sleep)
    client = FakeLLMClient(lambda req: reply(judgement(0.9)))
    services = await make_services(make_settings(tmp_path), client)
    try:
        await eval_run.main(
            ["--ids", "e05,e06", "--api", "http://test/api", "--out", str(tmp_path)],
            llm=services.deps.llm,
        )
    finally:
        await services.close()

    assert [s["question"] for s in started] == [
        "How does retrieval-augmented generation reduce hallucinations in language models?"
    ]
    assert started[0]["auto_approve"] is True
    body = read_results(tmp_path)
    assert {i["id"]: i["run_id"] for i in body["items"]} == {"e05": "r_1", "e06": "r_2"}
    assert body["summary"]["n"] == 2 and body["summary"]["markers_valid_pct"] == 75.0
    assert body["summary"]["gate_met"] is True


async def test_a_failed_status_check_is_retried_not_counted_as_a_failed_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[dict[str, Any]] = []
    inner = fake_api(started)
    polls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/runs/r_2":
            polls["n"] += 1
            if polls["n"] <= 2:
                raise httpx.ReadTimeout("", request=request)
        return inner.handle_request(request)

    monkeypatch.setattr(eval_run.asyncio, "sleep", _no_sleep)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(flaky), base_url="http://test/api"
    ) as api:
        run_id = await eval_run.start_run(api, ITEM)
    assert run_id == "r_2" and polls["n"] == 3


def test_describe_names_errors_that_have_no_message() -> None:
    assert eval_run.describe(httpx.ReadTimeout("")) == "ReadTimeout"
    assert eval_run.describe(RuntimeError("r_1 ended failed")) == "RuntimeError: r_1 ended failed"


async def test_judge_only_starts_nothing_and_quota_stops_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    started: list[dict[str, Any]] = []
    transport = fake_api(started)
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        eval_run.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw)
    )
    services = await make_services(
        make_settings(tmp_path), FakeLLMClient(lambda req: reply(judgement()))
    )
    try:
        await eval_run.main(
            ["--judge-only", "--limit", "6", "--api", "http://test/api", "--out", str(tmp_path)],
            llm=services.deps.llm,
        )
    finally:
        await services.close()
    assert started == []
    out = capsys.readouterr().out
    assert "1 judged" in out and "not judged this time: e01, e02, e03, e04, e06" in out


def test_eval_set_has_twenty_questions_four_of_each_type() -> None:
    items = eval_run.load_items()
    assert len(items) == 20 and len({i.id for i in items}) == 20
    types = [i.type for i in items]
    assert {t: types.count(t) for t in set(types)} == {
        "regional": 4,
        "technical": 4,
        "comparison": 4,
        "fact_check": 4,
        "recent": 4,
    }
    assert all(i.must_cover for i in items)


async def _no_sleep(_s: float) -> None:
    return None


def read_results(folder: Path) -> dict[str, Any]:
    return json.loads(next(folder.glob("*.json")).read_text(encoding="utf-8"))
