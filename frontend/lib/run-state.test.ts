import { describe, expect, it } from "vitest";

import fixture from "../tests/fixtures/run-heat-pumps.json";
import { applyEvent, initialRunState, keptSources, pauseForm, type RunState } from "./run-state";
import type { RunEvent } from "./types";

const RUN = "r_6f92189b09b0";
const real = fixture as { seq: number; event: RunEvent }[];

function fold(events: { seq: number; event: RunEvent }[], start = initialRunState(RUN)): RunState {
  return events.reduce((s, { seq, event }) => applyEvent(s, seq, event), start);
}

let n = 0;
function ev(type: string, extra: Record<string, unknown> = {}): { seq: number; event: RunEvent } {
  n += 1;
  return {
    seq: n,
    event: { type, run_id: RUN, ts: new Date(Date.UTC(2026, 11, 21, 12, 0, n)).toISOString(), ...extra } as RunEvent,
  };
}

describe("a real run (gate run 3, 202 events)", () => {
  const state = fold(real);

  it("ends done with the report id and the run's counters", () => {
    expect(state.status).toBe("done");
    expect(state.reportId).toBe("rep_6f92189b09b0");
    expect(state.lastSeq).toBe(202);
    expect(state.calls).toBe(16);
    expect(state.review?.overall).toBeCloseTo(0.87, 2);
  });

  it("leaves no node pulsing and marks every agent that ran as done", () => {
    const statuses = Object.values(state.nodes).map((n) => n.status);
    expect(statuses).not.toContain("working");
    expect(statuses).not.toContain("waiting");
    for (const id of ["clarifier", "planner", "web_researcher", "paper_researcher", "analyst", "writer", "publish"] as const) {
      expect(state.nodes[id].status).toBe("done");
    }
    expect(state.nodes.supervisor_research.runs).toBe(2);
    expect(state.nodes.supervisor_review.runs).toBe(1);
  });

  it("links every ranked source to its card and keeps the evaluator's choice", () => {
    const ranked = state.sourceOrder.filter((u) => state.sources[u].id);
    expect(ranked.length).toBe(49);
    expect(state.sourceOrder.length).toBe(49); // 50 found, one URL found twice
    expect(keptSources(state)).toBe(23);
    expect(ranked.every((u) => /^S\d+$/.test(state.sources[u].id!))).toBe(true);
  });

  it("records the research loop and the sections", () => {
    expect(state.loops).toEqual([expect.objectContaining({ kind: "research_more", round: 2 })]);
    expect(state.sectionsWritten).toHaveLength(5);
  });

  it("ignores events it has already seen", () => {
    expect(fold(real, state)).toBe(state);
    const half = fold(real.slice(0, 100));
    expect(fold(real, half)).toEqual(state);
  });
});

describe("single events", () => {
  it("keeps a parallel node working until its last instance finishes", () => {
    n = 0;
    const s = fold([
      ev("agent_started", { agent: "web_researcher", instance: "Q1" }),
      ev("agent_started", { agent: "web_researcher", instance: "Q2" }),
      ev("agent_finished", { agent: "web_researcher", instance: "Q1", tokens: 100, llm_calls: 1 }),
    ]);
    expect(s.nodes.web_researcher).toMatchObject({ status: "working", active: ["Q2"], tokens: 100 });
    const done = applyEvent(s, 99, { ...ev("agent_finished", { agent: "web_researcher", instance: "Q2", tokens: 50, llm_calls: 1 }).event });
    expect(done.nodes.web_researcher).toMatchObject({ status: "done", active: [], tokens: 150, calls: 2 });
    expect(done.calls).toBe(2);
  });

  it("puts the Supervisor's review decision on its own node", () => {
    n = 0;
    const s = fold([ev("agent_started", { agent: "supervisor", instance: "review" })]);
    expect(s.nodes.supervisor_review.status).toBe("working");
    expect(s.nodes.supervisor_research.status).toBe("idle");
    expect(s.phase).toBe("review");
  });

  it("shows a rate-limit wait on the agent and in the feed", () => {
    n = 0;
    const s = fold([
      ev("agent_started", { agent: "citation" }),
      ev("rate_limited", { agent: "citation", model: "openai/gpt-oss-20b", wait_s: 12.4 }),
    ]);
    expect(s.nodes.citation.status).toBe("waiting");
    expect(s.nodes.citation.waitUntil).toBe(Date.UTC(2026, 11, 21, 12, 0, 2) + 12_400);
    expect(s.feed.at(-1)).toMatchObject({ kind: "wait", node: "citation", text: "Waiting 12s for the Groq rate limit (gpt-oss-20b)" });
  });

  it("pauses on questions and on the plan, and resumes when the next agent starts", () => {
    n = 0;
    const plan = { brief: "b", sub_questions: [], outline: [] };
    let s = fold([ev("run_started", { question: "q", depth: "quick", estimated_llm_calls: 25 }), ev("clarify_needed", { agent: "clarifier", questions: ["Which region?"] })]);
    expect(s).toMatchObject({ status: "paused", clarifyQuestions: ["Which region?"] });
    s = fold([ev("plan_ready", { agent: "planner", plan })], s);
    expect(s).toMatchObject({ status: "paused", clarifyQuestions: null, plan });
    s = fold([ev("agent_started", { agent: "web_researcher", instance: "Q1" })], s);
    expect(s.status).toBe("running");
  });

  it("shows the plan form after the questions, never the answered questions again", () => {
    // Regression (Phase 4 gate run 1): the answer call returned the run while it still held the
    // clarify pause, so the questions came back instead of the plan review.
    n = 0;
    const plan = { brief: "b", sub_questions: [], outline: [] };
    let s = fold([ev("run_started", { question: "q", depth: "quick", estimated_llm_calls: 25 }), ev("clarify_needed", { agent: "clarifier", questions: ["Which region?"] })]);
    expect(pauseForm(s, null, null)).toBeNull(); // the server has not saved the pause yet
    expect(pauseForm(s, "clarify", null)).toBe("clarify");
    expect(pauseForm(s, "clarify", "clarify")).toBeNull(); // answers sent
    s = fold([ev("agent_started", { agent: "planner" })], s);
    expect(pauseForm(s, "clarify", "clarify")).toBeNull();
    s = fold([ev("agent_finished", { agent: "planner" }), ev("plan_ready", { agent: "planner", plan })], s);
    expect(pauseForm(s, "clarify", "clarify")).toBeNull(); // stale server pause: keep asking
    expect(pauseForm(s, "plan_review", "clarify")).toBe("plan_review");
    expect(pauseForm(s, "plan_review", "plan_review")).toBeNull();
  });

  it("ends a cancelled run without any node pulsing", () => {
    n = 0;
    const s = fold([
      ev("agent_started", { agent: "web_researcher", instance: "Q1" }),
      ev("agent_started", { agent: "paper_researcher" }),
      ev("run_error", { message: "The run was cancelled.", agent: null, cancelled: true }),
    ]);
    expect(s.status).toBe("cancelled");
    expect(s.nodes.web_researcher.status).toBe("idle");
    expect(s.nodes.paper_researcher.status).toBe("idle");
    expect(s.feed.at(-1)?.kind).toBe("error");
  });

  it("marks the failing agent", () => {
    n = 0;
    const s = fold([ev("agent_started", { agent: "writer" }), ev("run_error", { message: "Groq is down", agent: "writer" })]);
    expect(s.status).toBe("failed");
    expect(s.nodes.writer.status).toBe("error");
    expect(s.error).toBe("Groq is down");
  });
});
