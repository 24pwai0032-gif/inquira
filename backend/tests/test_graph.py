"""The Phase 1 graph end to end with a fake LLM and fake search (no network)."""

import re
from pathlib import Path

import pytest

from app.agents import writer
from app.agents.citation import check_markers
from app.graph.builder import build_graph
from app.schemas.agents import (
    ClarifiedGoal,
    OutlineSection,
    ResearchPlan,
    SubQuestion,
    VerifiedClaim,
)
from tests.fakes import (
    FakeLLMClient,
    FakeTavily,
    make_services,
    make_settings,
    prompt_text,
    reply,
    result,
    schema_name,
)

SHARED_URL = "https://stats.gov.pk/ai-tutors"


def plan_payload(sections: int = 2) -> dict:
    subs = [
        {
            "id": f"Q{i}",
            "text": f"Sub-question {i}?",
            "search_queries": [f"broad {i}", f"narrow {i}"],
            "needs_papers": False,
        }
        for i in (1, 2, 3)
    ]
    outline = [
        {"title": f"Section {n}", "purpose": "p", "sub_question_ids": [f"Q{n % 3 + 1}"]}
        for n in range(1, sections + 1)
    ]
    return {"brief": "Brief.", "sub_questions": subs, "outline": outline}


def fake_llm(request):
    name = schema_name(request)
    text = prompt_text(request)
    if name == "ResearchPlan":
        return reply(plan_payload())
    if name == "ResearcherOutput":
        ids = re.findall(r"\[(tmp-[0-9a-f]{8})\]", text)
        sq = re.search(r"Sub-question \((Q\d)\)", text).group(1)
        findings = [
            {"sub_question_id": sq, "claim": f"Claim from {i}", "source_ids": [i], "quote": "q"}
            for i in ids
        ]
        findings.append(
            {
                "sub_question_id": sq,
                "claim": "Made up",
                "source_ids": ["tmp-deadbeef"],
                "quote": "q",
            }
        )
        return reply({"findings": findings})
    if name == "WriterOutput":
        ids = sorted(set(re.findall(r"S\d+", text)), key=lambda s: int(s[1:]))
        body = " ".join(f"A fact [{sid}]." for sid in ids)
        return reply(
            {
                "title": "AI tutors in Pakistan",
                "summary": f"Short answer [{ids[0]}].",
                "sections": [{"title": "Section 1", "markdown": body}],
            }
        )
    raise AssertionError(f"unexpected schema {name}")


def search_results(query: str):
    n = query.split()[-1]
    return [
        result(f"https://site{n}.org/{query.replace(' ', '-')}", title=f"Page for {query}"),
        result(SHARED_URL, title="National statistics"),
    ]


@pytest.fixture
async def run_graph(tmp_path: Path):
    created = []

    async def _run(client: FakeLLMClient, tavily: FakeTavily):
        services = await make_services(make_settings(tmp_path), client, tavily=tavily)
        created.append(services)
        initial = {
            "run_id": "r_test",
            "question": "What is the impact of AI tutors on student learning in Pakistan?",
            "depth": "quick",
            "audience": "students",
            "clarified_goal": ClarifiedGoal(
                goal="Impact of AI tutors", audience="students", scope_in=[], scope_out=[]
            ),
            "research_round": 0,
            "revision": 0,
        }
        config = {
            "configurable": {"thread_id": "r_test", "deps": services.deps},
            "max_concurrency": 2,
        }
        events, final = [], {}
        async for mode, chunk in build_graph().astream(
            initial, config, stream_mode=["custom", "values"]
        ):
            if mode == "custom":
                events.append(chunk)
            else:
                final = chunk
        return final, events

    yield _run
    for s in created:
        await s.close()


async def test_full_minimal_pipeline(run_graph) -> None:
    client = FakeLLMClient(fake_llm)
    final, events = await run_graph(client, FakeTavily(search_results))

    names = [schema_name(r) for r in client.requests]
    assert names.count("ResearchPlan") == 1
    assert names.count("ResearcherOutput") == 3  # one per sub-question, in parallel
    assert names.count("WriterOutput") == 1
    assert final["llm_calls"] == 5

    ranked = final["ranked_sources"]
    assert [s.id for s in ranked] == [f"S{i}" for i in range(1, len(ranked) + 1)]
    assert sum(s.url == SHARED_URL for s in ranked) == 1  # deduped across researchers

    known = {s.id for s in ranked}
    for f in final["ranked_findings"]:
        assert set(f.source_ids) <= known
    assert all(f.claim != "Made up" for f in final["ranked_findings"])
    assert sum("Dropped 1 findings" in w for w in final["warnings"]) == 3

    draft = final["draft"]
    check = check_markers([draft.summary, *(s.markdown for s in draft.sections)], known)
    assert check.total > 0
    assert check.ok, f"citations to sources that are not stored: {check.unknown}"

    started = {(e["agent"], e.get("instance")) for e in events if e["type"] == "agent_started"}
    assert {("web_researcher", q) for q in ("Q1", "Q2", "Q3")} <= started
    assert any(e["type"] == "source_found" for e in events)
    finished = [e for e in events if e["type"] == "agent_finished" and e["agent"] == "planner"]
    assert finished and finished[0]["llm_calls"] == 1


async def test_rerun_of_the_same_question_is_served_from_cache(run_graph) -> None:
    client = FakeLLMClient(fake_llm)
    tavily = FakeTavily(search_results)
    await run_graph(client, tavily)
    calls_after_first = (len(client.requests), len(tavily.calls))
    final, _ = await run_graph(client, tavily)
    assert (len(client.requests), len(tavily.calls)) == calls_after_first
    assert final["llm_calls"] == 0


async def test_writer_splits_long_outlines_into_two_calls(tmp_path: Path) -> None:
    def handler(request):
        titles = re.search(r"Sections to rewrite[^:]*: (.*)", prompt_text(request)).group(1)
        sections = [{"title": t.strip(), "markdown": "Text [S1]."} for t in titles.split(";")]
        return reply({"title": "T", "summary": "S [S1].", "sections": sections})

    client = FakeLLMClient(handler)
    services = await make_services(make_settings(tmp_path), client)
    try:
        outline = [
            OutlineSection(title=f"Part {i}", purpose="p", sub_question_ids=[]) for i in range(5)
        ]
        state = {
            "plan": ResearchPlan(
                brief="b",
                sub_questions=[
                    SubQuestion(id=f"Q{i}", text="t", search_queries=["a", "b"], needs_papers=False)
                    for i in range(3)
                ],
                outline=outline,
            ),
            "clarified_goal": ClarifiedGoal(goal="g", audience="a", scope_in=[], scope_out=[]),
            "verified_claims": [
                VerifiedClaim(claim="c", source_ids=["S1"], status="supported", note=""),
                VerifiedClaim(claim="x", source_ids=["S2"], status="unsupported", note="no"),
            ],
        }
        out = await writer.run(state, {"configurable": {"deps": services.deps}})
    finally:
        await services.close()

    assert len(client.requests) == 2
    assert [s.title for s in out["draft"].sections] == [o.title for o in outline]
    assert "S2" not in prompt_text(client.requests[0])  # unsupported claims never reach the Writer
