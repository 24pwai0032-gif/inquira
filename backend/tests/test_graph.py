"""The full Phase 2 graph end to end with a fake LLM, fake search and fake papers (no network).

FakeTeam answers every agent's schema. Its knobs switch on the paths the gate needs to see:
clarifying questions, research-more requests, low review scores and invented citation ids.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents import writer
from app.agents.citation import check_markers, marker_ids
from app.graph.builder import build_graph, make_serializer, sqlite_checkpointer
from app.schemas.agents import (
    ClarifiedGoal,
    OutlineSection,
    ResearchPlan,
    SubQuestion,
    VerifiedClaim,
)
from tests.fakes import (
    FakeLLMClient,
    FakePapers,
    FakeTavily,
    make_services,
    make_settings,
    prompt_text,
    reply,
    result,
    schema_name,
)

SHARED_URL = "https://stats.gov.pk/ai-tutors"
UNCITED = "This sentence states a fact without any marker at all."
UNSUPPORTED = "Another unsupported claim appears here in the text."


def plan_payload(sections: int = 2) -> dict:
    subs = [
        {
            "id": f"Q{i}",
            "text": f"Sub-question {i}?",
            "search_queries": [f"broad {i}", f"narrow {i}"],
            "needs_papers": i == 1,
        }
        for i in (1, 2, 3)
    ]
    outline = [
        {"title": f"Section {n}", "purpose": "p", "sub_question_ids": [f"Q{n % 3 + 1}"]}
        for n in range(1, sections + 1)
    ]
    return {"brief": "Brief.", "sub_questions": subs, "outline": outline}


def goal_payload() -> dict:
    return {"goal": "Impact of AI tutors", "audience": "students", "scope_in": [], "scope_out": []}


def scores(x: float) -> dict:
    keys = ["factual_accuracy", "citation_accuracy", "completeness", "source_quality", "clarity"]
    return dict.fromkeys(keys, x)


@dataclass
class FakeTeam:
    clarify: bool = False
    more_research: bool = False
    review_scores: list[float] = field(default_factory=lambda: [0.9])
    invent_ids: bool = False
    supervisor_says: str = "research_more"
    reviews: int = 0
    empty_research: bool = False

    def __call__(self, request):
        name = schema_name(request)
        text = prompt_text(request)
        handler = getattr(self, name, None)
        if handler is None:
            raise AssertionError(f"unexpected schema {name}")
        return reply(handler(text))

    def ClarifierOutput(self, text: str) -> dict:  # noqa: N802 (named after the schema)
        if self.clarify and "None yet." in text:
            return {"needs_clarification": True, "questions": ["Which region?", "Which years?"]}
        return {"needs_clarification": False, "questions": [], "clarified_goal": goal_payload()}

    def ResearchPlan(self, text: str) -> dict:  # noqa: N802
        return plan_payload()

    def ResearcherOutput(self, text: str) -> dict:  # noqa: N802
        ids = re.findall(r"\[(tmp-[0-9a-f]{8})\]", text)
        if self.empty_research:
            return {"findings": []}
        if "You are the Paper Researcher" in text:
            subs = re.findall(r"^- (Q\d+): ", text, re.M)
            claims = [(subs[0], f"Paper claim from {i}", [i]) for i in ids]
        else:
            sq = re.search(r"Sub-question \((\w+)\)", text).group(1)
            claims = [(sq, f"Claim from {i}", [i]) for i in ids]
            claims.append((sq, "Made up", ["tmp-deadbeef"]))
        return {
            "findings": [
                {"sub_question_id": sq, "claim": c, "source_ids": s, "quote": f"quote for {c}"}
                for sq, c, s in claims
            ]
        }

    def SourceEvalOutput(self, text: str) -> dict:  # noqa: N802
        ids = re.findall(r"^\[(S\d+)\]", text, re.M)
        return {
            "scores": [
                {"id": i, "credibility": 0.7, "relevance": 0.8, "reason": "Fine.", "keep": True}
                for i in ids
            ]
        }

    def Analysis(self, text: str) -> dict:  # noqa: N802
        rows = re.findall(r"^- \[(\w+)\] (.*) \(([^)]*)\)$", text, re.M)
        claims = [
            {"sub_question_id": q, "claim": c, "source_ids": ids.split(", "), "quote": "q"}
            for q, c, ids in rows
        ]
        follow_up = {
            "id": "X9",
            "text": "What about rural schools?",
            "search_queries": ["rural ai tutors", "rural schools ai"],
            "needs_papers": False,
        }
        return {
            "themes": ["Access", "Outcomes", "Cost"],
            "key_claims": claims,
            "contradictions": [],
            "gaps": ["Rural schools"] if self.more_research else [],
            "follow_up_questions": [follow_up] if self.more_research else [],
            "needs_more_research": self.more_research,
        }

    def SupervisorDecision(self, text: str) -> dict:  # noqa: N802
        return {"next": self.supervisor_says, "reason": "The rural gap is central to the goal."}

    def FactCheckOutput(self, text: str) -> dict:  # noqa: N802
        claims = re.findall(r"^(\d+)\. (.*) \[([^\]]*)\]$", text, re.M)
        return {
            "claims": [
                {
                    "claim": c,
                    "source_ids": ids.split(", "),
                    "status": "unsupported" if n == "2" else "supported",
                    "note": "Checked.",
                }
                for n, c, ids in claims
            ]
        }

    def WriterOutput(self, text: str) -> dict:  # noqa: N802
        groups = re.findall(r"^- \[([S\d, ]+)\] \((?:supported|weak)\)", text, re.M)
        found = {i for g in groups for i in g.split(", ")}
        ids = sorted(found, key=lambda s: int(s[1:]))
        body = " ".join(f"A fact [{sid}]." for sid in ids)
        body += f" {UNCITED} {UNSUPPORTED}"
        if self.invent_ids:
            body += " Invented fact [S99]. Mixed fact [S1, S98]."
        sections = [
            {"title": "Section 1", "markdown": body},
            {"title": "Section 2", "markdown": body},
        ]
        return {
            "title": "AI tutors in Pakistan",
            "summary": f"Short answer [{ids[0]}]." if ids else "Little is known so far.",
            "sections": sections,
        }

    def CitationFixes(self, text: str) -> dict:  # noqa: N802
        fixed, removed = [], []
        for title, sentence in re.findall(r'^- \[([^\]]+)\] "(.*)"$', text, re.M):
            if sentence == UNCITED:
                fixed.append(
                    {
                        "section_title": title,
                        "original": sentence,
                        "fixed": f"{sentence[:-1]} [S1].",
                    }
                )
            else:
                removed.append(sentence)
        return {"fixed_sentences": fixed, "removed_sentences": removed}

    def Review(self, text: str) -> dict:  # noqa: N802
        x = self.review_scores.pop(0) if len(self.review_scores) > 1 else self.review_scores[0]
        self.reviews += 1
        fixes = [f"Section 1: more detail ({self.reviews})"]
        return {"scores": scores(x), "overall": 1.0, "passed": True, "fixes": fixes}


def search_results(query: str):
    n = query.split()[-1]
    return [
        result(f"https://site{n}.org/{query.replace(' ', '-')}", title=f"Page for {query}"),
        result(SHARED_URL, title="National statistics"),
    ]


QUESTION = "What is the impact of AI tutors on student learning in Pakistan?"


@pytest.fixture
async def run_graph(tmp_path: Path):
    created = []

    async def _run(
        client: FakeLLMClient,
        *,
        tavily: FakeTavily | None = None,
        auto: bool = True,
        resumes: list[Any] | None = None,
        question: str = QUESTION,
        thread: str = "r_test",
        cache: bool = False,
    ):
        services = await make_services(
            make_settings(tmp_path),
            client,
            tavily=tavily or FakeTavily(search_results),
            papers=FakePapers(),
            cache=cache,
        )
        created.append(services)
        graph = build_graph(checkpointer=InMemorySaver(serde=make_serializer()))
        config = {
            "configurable": {"thread_id": thread, "deps": services.deps},
            "max_concurrency": 2,
        }
        payload: Any = {
            "run_id": thread,
            "question": question,
            "depth": "quick",
            "audience": "students",
            "citation_style": "apa",
            "auto_approve": auto,
        }
        events, pauses = [], []
        queue = list(resumes or [])
        while True:
            async for chunk in graph.astream(payload, config, stream_mode="custom"):
                events.append(chunk)
            snapshot = await graph.aget_state(config)
            if not snapshot.interrupts:
                return snapshot.values, events, pauses
            pauses.append(snapshot.interrupts[0].value)
            payload = Command(resume=queue.pop(0))

    yield _run
    for s in created:
        await s.close()


def report_texts(final: dict) -> list[str]:
    report = final["report"]
    return [report.summary, *(s.markdown for s in report.sections)]


def calls(client: FakeLLMClient, name: str) -> int:
    return sum(schema_name(r) == name for r in client.requests)


async def test_full_team_with_both_pauses(run_graph) -> None:
    client = FakeLLMClient(FakeTeam(clarify=True))
    final, events, pauses = await run_graph(
        client, auto=False, resumes=[["Pakistan", "2020 to 2025"], {"approved": True}]
    )

    assert [p["type"] for p in pauses] == ["clarify", "plan_review"]
    assert pauses[0]["questions"] == ["Which region?", "Which years?"]
    assert final["user_answers"] == {"Which region?": "Pakistan", "Which years?": "2020 to 2025"}
    assert calls(client, "ClarifierOutput") == 2  # questions, then the goal after the answers
    assert calls(client, "ResearchPlan") == 1  # resuming never repeats an LLM call (D15)
    assert calls(client, "ResearcherOutput") == 4  # 3 web researchers + 1 paper researcher
    for name in ("SourceEvalOutput", "Analysis", "FactCheckOutput", "WriterOutput", "Review"):
        assert calls(client, name) == 1, name
    assert calls(client, "CitationFixes") == 1
    assert calls(client, "SupervisorDecision") == 0  # no research-more request

    ranked = final["ranked_sources"]
    assert [s.id for s in ranked] == [f"S{i}" for i in range(1, len(ranked) + 1)]
    assert sum(s.url == SHARED_URL for s in ranked) == 1  # deduped across researchers
    assert any(s.kind == "paper" for s in ranked)

    known = {s.id for s in ranked if s.keep}
    check = check_markers(report_texts(final), known)
    assert check.total > 0 and check.ok
    refs = [r.id for r in final["report"].references]
    assert refs == sorted(set(refs), key=lambda i: int(i[1:])) and set(refs) <= known

    body = "\n".join(report_texts(final))
    assert f"{UNCITED[:-1]} [S1]." in body  # the Citation Agent added the marker
    assert UNSUPPORTED not in body and UNSUPPORTED in final["report"].removed_claims
    assert sum(v.status == "unsupported" for v in final["verified_claims"]) == 1
    assert any("Dropped unsupported claim" in w for w in final["warnings"])

    types = [e["type"] for e in events]
    for t in ("clarify_needed", "plan_ready", "source_found", "source_ranked", "review_scored"):
        assert t in types, t
    assert "loop" not in types


async def test_empty_research_never_turns_into_invented_claims(run_graph) -> None:
    client = FakeLLMClient(FakeTeam(empty_research=True))
    final, _, _ = await run_graph(client)
    assert calls(client, "Analysis") == 0  # nothing to analyse: no LLM call
    assert final["analysis"].key_claims == [] and final["verified_claims"] == []
    assert any("found nothing usable" in w for w in final["warnings"])
    body = "\n".join(report_texts(final))
    assert UNSUPPORTED not in body
    assert f"{UNCITED[:-1]} [S1]" not in body  # no claim backs S1, so its marker is refused
    assert final["report"].references == []


async def test_edited_plan_replaces_the_original(run_graph) -> None:
    edited = plan_payload()
    edited["sub_questions"] = edited["sub_questions"][:2] + [
        {
            "id": "Q2",  # duplicate id: normalise_plan renumbers
            "text": "My own question?",
            "search_queries": ["mine broad", "mine narrow"],
            "needs_papers": False,
        }
    ]
    client = FakeLLMClient(FakeTeam())
    final, _, pauses = await run_graph(client, auto=False, resumes=[{"plan": edited}])
    assert [p["type"] for p in pauses] == ["plan_review"]
    assert [q.id for q in final["plan"].sub_questions] == ["Q1", "Q2", "Q3"]
    assert final["plan"].sub_questions[2].text == "My own question?"


async def test_research_loop_fires_once_and_stops_at_the_cap(run_graph) -> None:
    client = FakeLLMClient(FakeTeam(more_research=True))
    final, events, _ = await run_graph(client)

    assert final["research_round"] == 2  # MAX_RESEARCH_ROUNDS
    assert calls(client, "Analysis") == 2
    assert calls(client, "SupervisorDecision") == 1  # quick run: borderline, asked once
    assert calls(client, "ResearcherOutput") == 4 + 1  # round 2 researches the follow-up
    loops = [e for e in events if e["type"] == "loop"]
    assert [(e["kind"], e["round"]) for e in loops] == [("research_more", 2)]
    assert final["analysis"].needs_more_research is False  # capped in code at round 2
    started = {(e["agent"], e.get("instance")) for e in events if e["type"] == "agent_started"}
    assert ("web_researcher", "F1") in started  # follow-ups renumbered F1..
    assert check_markers(report_texts(final), {s.id for s in final["ranked_sources"]}).ok


async def test_supervisor_can_say_no_to_more_research(run_graph) -> None:
    client = FakeLLMClient(FakeTeam(more_research=True, supervisor_says="continue"))
    final, events, _ = await run_graph(client)
    assert final["research_round"] == 1
    assert calls(client, "Analysis") == 1
    assert not [e for e in events if e["type"] == "loop"]


async def test_revise_loop_stops_at_the_cap(run_graph) -> None:
    client = FakeLLMClient(FakeTeam(review_scores=[0.5]))
    final, events, _ = await run_graph(client)

    assert final["revision"] == 2  # MAX_REVISIONS
    assert calls(client, "WriterOutput") == 3
    assert calls(client, "Review") == 3
    loops = [(e["kind"], e["round"]) for e in events if e["type"] == "loop"]
    assert loops == [("revise", 1), ("revise", 2)]
    assert not final["review"].passed
    assert any("after 2 revisions" in w for w in final["warnings"])
    assert check_markers(report_texts(final), {s.id for s in final["ranked_sources"]}).ok


async def test_revise_loop_stops_when_the_review_passes(run_graph) -> None:
    client = FakeLLMClient(FakeTeam(review_scores=[0.5, 0.9]))
    final, events, _ = await run_graph(client)
    assert final["revision"] == 1
    assert final["review"].passed and final["review"].overall == 0.9
    assert [e["kind"] for e in events if e["type"] == "loop"] == ["revise"]


@pytest.mark.parametrize(
    "question",
    [QUESTION, "How does retrieval-augmented generation compare with fine-tuning?"],
)
async def test_invented_citation_ids_never_reach_the_report(run_graph, question) -> None:
    client = FakeLLMClient(FakeTeam(invent_ids=True))
    final, _, _ = await run_graph(client, question=question)
    known = {s.id for s in final["ranked_sources"] if s.keep}
    texts = report_texts(final)
    check = check_markers(texts, known)
    assert check.ok, f"citations to sources that are not stored: {check.unknown}"
    assert not {"S98", "S99"} & {i for t in texts for i in marker_ids(t)}
    assert "Mixed fact [S1]." in "\n".join(texts)  # the known id stays, the invented one goes
    assert any("S98, S99" in w for w in final["warnings"])
    assert {r.id for r in final["report"].references} <= known


async def test_rerun_of_the_same_question_is_served_from_cache(run_graph) -> None:
    client = FakeLLMClient(FakeTeam())
    tavily = FakeTavily(search_results)
    await run_graph(client, tavily=tavily, thread="r_one", cache=True)
    calls_after_first = (len(client.requests), len(tavily.calls))
    final, _, _ = await run_graph(client, tavily=tavily, thread="r_two", cache=True)
    assert (len(client.requests), len(tavily.calls)) == calls_after_first
    assert final["llm_calls"] == 0


async def test_sqlite_checkpoint_survives_a_restart(tmp_path: Path) -> None:
    client = FakeLLMClient(FakeTeam(clarify=True))
    services = await make_services(
        make_settings(tmp_path), client, tavily=FakeTavily(search_results)
    )
    config = {"configurable": {"thread_id": "r_sql", "deps": services.deps}}
    start = {"run_id": "r_sql", "question": QUESTION, "depth": "quick", "auto_approve": False}
    path = tmp_path / "checkpoints.db"
    try:
        async with sqlite_checkpointer(path) as saver:
            graph = build_graph(checkpointer=saver)
            async for _ in graph.astream(start, config, stream_mode="custom"):
                pass
            assert (await graph.aget_state(config)).interrupts[0].value["type"] == "clarify"

        # a new process: new connection, new graph, same thread id
        async with sqlite_checkpointer(path) as saver:
            graph = build_graph(checkpointer=saver)
            await graph.ainvoke(Command(resume=["Pakistan", "recent"]), config)
            state = await graph.aget_state(config)
            assert state.interrupts[0].value["type"] == "plan_review"
            assert isinstance(state.values["clarified_goal"], ClarifiedGoal)
            assert isinstance(state.values["plan"], ResearchPlan)
            final = await graph.ainvoke(Command(resume=True), config)
    finally:
        await services.close()
    assert final["report"].references
    assert calls(client, "ClarifierOutput") == 2 and calls(client, "ResearchPlan") == 1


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
