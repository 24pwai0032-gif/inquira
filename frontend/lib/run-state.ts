// The live run as state: one pure function folds each SSE event into it. lib/store.ts wraps it
// in a Zustand store; tests feed it events directly (lib/run-state.test.ts).

import { AGENTS, type NodeId, type Phase, nodeFor } from "./agents";
import { plainText, untruncate } from "./format";
import type { Depth, ResearchPlan, RubricScores, RunEvent } from "./types";

export type NodeStatus = "idle" | "working" | "waiting" | "done" | "error";

export interface NodeState {
  status: NodeStatus;
  /** Instances working right now ("Q1", "F2"), for the parallel researchers. */
  active: string[];
  runs: number;
  tokens: number;
  calls: number;
  lastMessage: string | null;
  /** Epoch ms until which a rate-limit wait lasts. */
  waitUntil: number | null;
}

export type FeedKind = "log" | "warning" | "wait" | "loop" | "milestone" | "error" | "done";

export interface FeedLine {
  seq: number;
  at: number;
  node: NodeId | null;
  instance: string | null;
  kind: FeedKind;
  text: string;
}

export interface SourceCard {
  url: string;
  title: string;
  domain: string;
  kind: "web" | "paper";
  foundBy: string | null;
  /** S# once the Source Evaluator ranked it. */
  id: string | null;
  credibility: number | null;
  keep: boolean | null;
  reason: string | null;
  seq: number;
}

export interface LoopFlash {
  kind: "research_more" | "revise";
  round: number;
  seq: number;
}

export interface RunState {
  runId: string;
  question: string;
  depth: Depth | null;
  status: "connecting" | "running" | "paused" | "done" | "failed" | "cancelled";
  lastSeq: number;
  startedAt: number | null;
  lastEventAt: number | null;
  nodes: Record<NodeId, NodeState>;
  feed: FeedLine[];
  sources: Record<string, SourceCard>;
  sourceOrder: string[];
  clarifyQuestions: string[] | null;
  plan: ResearchPlan | null;
  loops: LoopFlash[];
  sectionsWritten: string[];
  review: { overall: number; passed: boolean; scores: RubricScores } | null;
  tokens: number;
  calls: number;
  estimatedCalls: number | null;
  phase: Phase | null;
  reportId: string | null;
  durationS: number | null;
  error: string | null;
  replay: boolean;
}

const FEED_LIMIT = 400;

export function emptyNode(): NodeState {
  return { status: "idle", active: [], runs: 0, tokens: 0, calls: 0, lastMessage: null, waitUntil: null };
}

export function initialRunState(runId: string): RunState {
  return {
    runId,
    question: "",
    depth: null,
    status: "connecting",
    lastSeq: 0,
    startedAt: null,
    lastEventAt: null,
    nodes: Object.fromEntries(AGENTS.map((a) => [a.id, emptyNode()])) as Record<NodeId, NodeState>,
    feed: [],
    sources: {},
    sourceOrder: [],
    clarifyQuestions: null,
    plan: null,
    loops: [],
    sectionsWritten: [],
    review: null,
    tokens: 0,
    calls: 0,
    estimatedCalls: null,
    phase: null,
    reportId: null,
    durationS: null,
    error: null,
    replay: false,
  };
}

export function domainOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

const PHASE_ORDER: Phase[] = ["plan", "research", "analyse", "write", "review"];

export function phaseIndex(phase: Phase | null): number {
  return phase ? PHASE_ORDER.indexOf(phase) : -1;
}

function withFeed(state: RunState, line: FeedLine): FeedLine[] {
  const feed = [...state.feed, line];
  return feed.length > FEED_LIMIT ? feed.slice(feed.length - FEED_LIMIT) : feed;
}

function patchNode(state: RunState, node: NodeId, patch: Partial<NodeState>): RunState["nodes"] {
  return { ...state.nodes, [node]: { ...state.nodes[node], ...patch } };
}

/** At the end of a run no node keeps pulsing. */
function settle(nodes: RunState["nodes"], to: NodeStatus): RunState["nodes"] {
  const out = { ...nodes };
  for (const id of Object.keys(out) as NodeId[]) {
    if (out[id].status === "working" || out[id].status === "waiting") {
      out[id] = { ...out[id], status: to, active: [], waitUntil: null };
    }
  }
  return out;
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

/** "openai/gpt-oss-20b" reads as "gpt-oss-20b" in the feed. */
export function shortModel(model: string): string {
  return model.slice(model.lastIndexOf("/") + 1);
}

/**
 * Fold one event into the run. Events at or below lastSeq were seen already and are ignored.
 * receivedAt (browser clock) times rate-limit countdowns, so they work in replays and do not
 * depend on the server's clock; feed times use the event's own timestamp.
 */
export function applyEvent(state: RunState, seq: number, event: RunEvent, receivedAt?: number): RunState {
  if (seq <= state.lastSeq) return state;
  const at = Date.parse(event.ts) || receivedAt || 0;
  const node = nodeFor(event.agent, event.instance);
  const instance = event.instance ?? null;
  const next: RunState = {
    ...state,
    lastSeq: seq,
    lastEventAt: at,
    replay: state.replay || Boolean(event.replay),
  };
  const line = (kind: FeedKind, text: string): FeedLine => ({ seq, at, node, instance, kind, text: untruncate(text) });

  switch (event.type) {
    case "run_started":
      return {
        ...next,
        question: event.question,
        depth: event.depth,
        status: "running",
        startedAt: at,
        estimatedCalls: event.estimated_llm_calls,
      };

    case "agent_started": {
      if (!node) return next;
      const current = next.nodes[node];
      const active = instance ? [...current.active.filter((i) => i !== instance), instance] : current.active;
      const info = AGENTS.find((a) => a.id === node)!;
      return {
        ...next,
        status: next.status === "paused" || next.status === "connecting" ? "running" : next.status,
        phase: info.phase, // loops move the bar back: it shows where the run is now
        nodes: patchNode(next, node, {
          status: "working",
          active: active.length ? active : current.active,
          runs: current.runs + 1,
          waitUntil: null,
        }),
      };
    }

    case "agent_finished": {
      if (!node) return next;
      const current = next.nodes[node];
      const active = instance ? current.active.filter((i) => i !== instance) : [];
      return {
        ...next,
        tokens: next.tokens + (event.tokens ?? 0),
        calls: next.calls + (event.llm_calls ?? 0),
        nodes: patchNode(next, node, {
          status: active.length ? "working" : "done",
          active,
          tokens: current.tokens + (event.tokens ?? 0),
          calls: current.calls + (event.llm_calls ?? 0),
          waitUntil: active.length ? current.waitUntil : null,
        }),
      };
    }

    case "agent_log":
      return {
        ...next,
        feed: withFeed(next, line("log", event.message)),
        nodes: node ? patchNode(next, node, { lastMessage: event.message }) : next.nodes,
      };

    case "warning": {
      // Spill-over to another model is normal rate-limit handling, not a problem.
      const spill = /^Used fallback model (\S+): (\S+) is busy/.exec(event.message);
      if (spill) {
        const text = `Switched to ${shortModel(spill[1])} while ${shortModel(spill[2])} is busy`;
        return { ...next, feed: withFeed(next, line("wait", text)) };
      }
      return { ...next, feed: withFeed(next, line("warning", event.message)) };
    }

    case "rate_limited": {
      const text = `Waiting ${Math.round(event.wait_s)}s for the Groq rate limit (${shortModel(event.model)})`;
      return {
        ...next,
        feed: withFeed(next, line("wait", text)),
        nodes: node
          ? patchNode(next, node, { status: "waiting", waitUntil: (receivedAt ?? at) + event.wait_s * 1000 })
          : next.nodes,
      };
    }

    case "source_found": {
      const { url, title, kind, domain } = event.source;
      if (next.sources[url]) return next;
      const card: SourceCard = {
        url,
        title: plainText(title),
        kind,
        domain: domain && kind === "web" ? domain : domainOf(url),
        foundBy: instance,
        id: null,
        credibility: null,
        keep: null,
        reason: null,
        seq,
      };
      return { ...next, sources: { ...next.sources, [url]: card }, sourceOrder: [...next.sourceOrder, url] };
    }

    case "source_ranked": {
      if (!event.url) return next; // events stored before url was added cannot be linked
      const existing = next.sources[event.url];
      const card: SourceCard = existing
        ? { ...existing }
        : {
            url: event.url,
            title: event.title,
            kind: "web",
            domain: domainOf(event.url),
            foundBy: null,
            id: null,
            credibility: null,
            keep: null,
            reason: null,
            seq,
          };
      card.id = event.id;
      card.credibility = event.credibility;
      card.keep = event.keep;
      card.reason = event.reason;
      return {
        ...next,
        sources: { ...next.sources, [event.url]: card },
        sourceOrder: existing ? next.sourceOrder : [...next.sourceOrder, event.url],
      };
    }

    case "clarify_needed":
      return {
        ...next,
        status: "paused",
        clarifyQuestions: event.questions,
        feed: withFeed(next, line("milestone", `Asked ${plural(event.questions.length, "question")} before planning`)),
      };

    case "plan_ready":
      return {
        ...next,
        status: "paused", // waits for approval; the next agent_started means it was approved
        plan: event.plan,
        clarifyQuestions: null,
        feed: withFeed(
          next,
          line("milestone", `Plan ready: ${plural(event.plan.sub_questions.length, "sub-question")}, ${plural(event.plan.outline.length, "section")}`),
        ),
      };

    case "loop": {
      const what = event.kind === "research_more" ? `Research round ${event.round}` : `Revision ${event.round}`;
      return {
        ...next,
        loops: [...next.loops, { kind: event.kind, round: event.round, seq }],
        feed: withFeed(next, line("loop", `${what}: ${event.reason}`)),
      };
    }

    case "section_written":
      return { ...next, sectionsWritten: [...next.sectionsWritten, event.title] };

    case "review_scored":
      return {
        ...next,
        review: { overall: event.overall, passed: event.passed, scores: event.scores },
        feed: withFeed(
          next,
          line("milestone", `Review score ${event.overall.toFixed(2)}, ${event.passed ? "passed" : "needs work"}`),
        ),
      };

    case "run_done":
      return {
        ...next,
        nodes: settle(next.nodes, "done"),
        status: "done",
        reportId: event.report_id,
        tokens: event.total_tokens || next.tokens,
        calls: event.llm_calls || next.calls,
        durationS: event.duration_s,
        phase: "review",
        feed: withFeed(next, line("done", "Report ready")),
      };

    case "run_error":
      return {
        ...next,
        status: event.cancelled ? "cancelled" : "failed",
        error: event.message,
        feed: withFeed(next, line("error", event.message)),
        nodes: node
          ? { ...settle(next.nodes, "idle"), [node]: { ...next.nodes[node], status: "error", active: [] } }
          : settle(next.nodes, "idle"),
      };

    default:
      return next;
  }
}

/** The plan review and clarify cards come from GET /runs/{id}; the stream may join later. */
export function withPending(state: RunState, pending: { type: string; questions?: string[]; plan?: ResearchPlan } | null): RunState {
  if (!pending) return state;
  if (pending.type === "clarify") return { ...state, status: "paused", clarifyQuestions: pending.questions ?? [] };
  if (pending.type === "plan_review") return { ...state, status: "paused", clarifyQuestions: null, plan: pending.plan ?? state.plan };
  return state;
}

export type PauseKind = "clarify" | "plan_review";

/** The form the stream says the run is waiting on, or null when it is not paused. */
export function expectedPause(state: RunState): PauseKind | null {
  if (state.status !== "paused") return null;
  if (state.clarifyQuestions) return "clarify";
  if (state.plan) return "plan_review";
  return null;
}

/**
 * Which form to show. The stream tells which pause the run is in; the server's saved pause
 * (GET /runs, pending) must match it, so an older pause is never shown again. A form already
 * sent for this pause stays hidden until the run moves on.
 */
export function pauseForm(state: RunState, serverPause: string | null, sent: PauseKind | null): PauseKind | null {
  const expected = expectedPause(state);
  if (!expected || serverPause !== expected || sent === expected) return null;
  return expected;
}

export function keptSources(state: RunState): number {
  return state.sourceOrder.filter((u) => state.sources[u]?.keep).length;
}
