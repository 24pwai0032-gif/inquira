// Every agent's name, icon, colour and fixed place in the live graph, defined once and used by
// the graph, the activity feed and the cost meter (docs/09-frontend-ui.md). Positions never
// change during a run: no auto-layout, nothing jumps around on the projector.

import {
  BadgeCheck,
  BookOpenText,
  ClipboardCheck,
  Compass,
  FileText,
  Globe,
  Lightbulb,
  ListTree,
  type LucideIcon,
  MessageCircleQuestionMark,
  PenLine,
  Quote,
  Scale,
} from "lucide-react";

export type Phase = "plan" | "research" | "analyse" | "write" | "review";

export const PHASES: { id: Phase; label: string }[] = [
  { id: "plan", label: "Plan" },
  { id: "research", label: "Research" },
  { id: "analyse", label: "Analyse" },
  { id: "write", label: "Write" },
  { id: "review", label: "Review" },
];

export type NodeId =
  | "clarifier"
  | "planner"
  | "web_researcher"
  | "paper_researcher"
  | "source_evaluator"
  | "analyst"
  | "supervisor_research"
  | "fact_checker"
  | "writer"
  | "citation"
  | "reviewer"
  | "supervisor_review"
  | "publish";

export interface AgentInfo {
  id: NodeId;
  /** The backend agent name in events ("supervisor" covers two nodes). */
  agent: string;
  name: string;
  /** What it does, in a few words (node subtitle when idle). */
  role: string;
  icon: LucideIcon;
  color: string;
  phase: Phase;
  x: number;
  y: number;
  width: number;
  decision?: boolean;
}

// Two columns. The researchers sit side by side and column A is centred over them; the gap
// between the columns carries the Supervisor's edge to the Fact-Checker (GAP_X).
const W = 196;
const RESEARCHER_W = 186;
const PAIR = RESEARCHER_W * 2 + 10;
const COL_A = (PAIR - W) / 2;
const COL_B = PAIR + 60;
const ROW = 106;
export const NODE_HEIGHT = 60;
export const GAP_X = PAIR + 30;
export const LOOP_OFFSET = 24;

export const AGENTS: AgentInfo[] = [
  { id: "clarifier", agent: "clarifier", name: "Clarifier", role: "Asks what you mean", icon: MessageCircleQuestionMark, color: "#9aa8bd", phase: "plan", x: COL_A, y: 0, width: W },
  { id: "planner", agent: "planner", name: "Planner", role: "Splits the question", icon: ListTree, color: "#8ea6e6", phase: "plan", x: COL_A, y: ROW, width: W },
  { id: "web_researcher", agent: "web_researcher", name: "Web Researcher", role: "Searches the web", icon: Globe, color: "#6fb4c6", phase: "research", x: 0, y: ROW * 2, width: RESEARCHER_W },
  { id: "paper_researcher", agent: "paper_researcher", name: "Paper Researcher", role: "Reads abstracts", icon: BookOpenText, color: "#a593d6", phase: "research", x: RESEARCHER_W + 10, y: ROW * 2, width: RESEARCHER_W },
  { id: "source_evaluator", agent: "source_evaluator", name: "Source Evaluator", role: "Scores every source", icon: Scale, color: "#d39c6e", phase: "research", x: COL_A, y: ROW * 3, width: W },
  { id: "analyst", agent: "analyst", name: "Analyst", role: "Finds themes and gaps", icon: Lightbulb, color: "#86c09d", phase: "analyse", x: COL_A, y: ROW * 4, width: W },
  { id: "supervisor_research", agent: "supervisor", name: "Supervisor", role: "More research?", icon: Compass, color: "#b9c0cc", phase: "analyse", x: COL_A, y: ROW * 5, width: W, decision: true },
  { id: "fact_checker", agent: "fact_checker", name: "Fact-Checker", role: "Checks each claim", icon: BadgeCheck, color: "#cf8fab", phase: "analyse", x: COL_B, y: 0, width: W },
  { id: "writer", agent: "writer", name: "Writer", role: "Drafts the report", icon: PenLine, color: "#d8c47e", phase: "write", x: COL_B, y: ROW, width: W },
  { id: "citation", agent: "citation", name: "Citation Agent", role: "Cites every claim", icon: Quote, color: "#8ec8b7", phase: "write", x: COL_B, y: ROW * 2, width: W },
  { id: "reviewer", agent: "reviewer", name: "Reviewer", role: "Scores the draft", icon: ClipboardCheck, color: "#e3a093", phase: "review", x: COL_B, y: ROW * 3, width: W },
  { id: "supervisor_review", agent: "supervisor", name: "Supervisor", role: "Revise or publish?", icon: Compass, color: "#b9c0cc", phase: "review", x: COL_B, y: ROW * 4, width: W, decision: true },
  { id: "publish", agent: "publish", name: "Publish", role: "Markdown, PDF, DOCX", icon: FileText, color: "#f2b544", phase: "review", x: COL_B, y: ROW * 5, width: W },
];

/** Invisible points just outside both loop edges and their labels, so fitting never clips them. */
export const GRAPH_BOUNDS = { left: -LOOP_OFFSET - 44, right: COL_B + W + LOOP_OFFSET + 30 };

export const AGENT_BY_ID: Record<NodeId, AgentInfo> = Object.fromEntries(
  AGENTS.map((a) => [a.id, a]),
) as Record<NodeId, AgentInfo>;

/** The graph node an event belongs to. The Supervisor's two nodes differ by instance. */
export function nodeFor(agent?: string | null, instance?: string | null): NodeId | null {
  if (!agent) return null;
  if (agent === "supervisor") return instance === "review" ? "supervisor_review" : "supervisor_research";
  return agent in AGENT_BY_ID ? (agent as NodeId) : null;
}

export interface FlowLink {
  id: string;
  source: NodeId;
  target: NodeId;
  sourceHandle?: string;
  targetHandle?: string;
  /** A loop edge, drawn dashed and animated backwards when its loop fires. */
  loop?: "research_more" | "revise";
  label?: string;
}

export const LINKS: FlowLink[] = [
  { id: "clarifier-planner", source: "clarifier", target: "planner" },
  { id: "planner-web", source: "planner", target: "web_researcher" },
  { id: "planner-paper", source: "planner", target: "paper_researcher" },
  { id: "web-eval", source: "web_researcher", target: "source_evaluator" },
  { id: "paper-eval", source: "paper_researcher", target: "source_evaluator" },
  { id: "eval-analyst", source: "source_evaluator", target: "analyst" },
  { id: "analyst-sup", source: "analyst", target: "supervisor_research" },
  { id: "sup-fact", source: "supervisor_research", target: "fact_checker", sourceHandle: "right", targetHandle: "left" },
  { id: "fact-writer", source: "fact_checker", target: "writer" },
  { id: "writer-citation", source: "writer", target: "citation" },
  { id: "citation-reviewer", source: "citation", target: "reviewer" },
  { id: "reviewer-sup", source: "reviewer", target: "supervisor_review" },
  { id: "sup-publish", source: "supervisor_review", target: "publish" },
  { id: "loop-research", source: "supervisor_research", target: "web_researcher", sourceHandle: "loop-left-out", targetHandle: "loop-left-in", loop: "research_more", label: "research more" },
  { id: "loop-revise", source: "supervisor_review", target: "writer", sourceHandle: "loop-right-out", targetHandle: "loop-right-in", loop: "revise", label: "revise" },
];

export function agentName(agent?: string | null, instance?: string | null): string {
  const node = nodeFor(agent, instance);
  return node ? AGENT_BY_ID[node].name : "Inquira";
}
