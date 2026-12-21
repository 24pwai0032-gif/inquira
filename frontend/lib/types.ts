// Mirrors backend/app/schemas/api.py and the SSE events in docs/08-api-and-data.md.

export type Depth = "quick" | "standard" | "deep";
export type CitationStyle = "apa" | "ieee";
export type RunStatus =
  | "running"
  | "awaiting_answers"
  | "awaiting_plan"
  | "writing"
  | "reviewing"
  | "done"
  | "failed"
  | "cancelled";

export interface SubQuestion {
  id: string;
  text: string;
  search_queries: string[];
  needs_papers: boolean;
}

export interface OutlineSection {
  title: string;
  purpose: string;
  sub_question_ids: string[];
}

export interface ResearchPlan {
  brief: string;
  sub_questions: SubQuestion[];
  outline: OutlineSection[];
}

export type Pending =
  | { type: "clarify"; questions: string[] }
  | { type: "plan_review"; plan: ResearchPlan };

export interface RunOut {
  id: string;
  question: string;
  depth: Depth;
  audience: string;
  citation_style: CitationStyle;
  status: RunStatus;
  created_at: string;
  finished_at: string | null;
  total_tokens: number;
  llm_calls: number;
  duration_s: number;
  error: string | null;
  report_id: string | null;
  pending: Pending | null;
  plan: ResearchPlan | null;
  research_round: number;
  revision: number;
  warnings: string[];
}

export interface RunCreate {
  question: string;
  depth: Depth;
  audience: string;
  citation_style: CitationStyle;
  replay?: boolean;
}

export interface RunCreated {
  run_id: string;
  status: string;
  estimated_llm_calls: number;
  replay: boolean;
}

export interface RubricScores {
  factual_accuracy: number;
  citation_accuracy: number;
  completeness: number;
  source_quality: number;
  clarity: number;
}

export interface Review {
  scores: RubricScores;
  overall: number;
  passed: boolean;
  fixes: string[];
}

export interface ReportSection {
  title: string;
  markdown: string;
}

export interface Reference {
  id: string;
  formatted: string;
}

export interface SourceOut {
  id: string;
  url: string;
  title: string;
  kind: "web" | "paper";
  authors: string[];
  year: number | null;
  publisher: string | null;
  snippet: string;
  credibility: number;
  relevance: number;
  keep: boolean;
  reason: string;
}

export interface ClaimOut {
  text: string;
  source_ids: string[];
  status: "supported" | "weak" | "unsupported";
  note: string;
}

export interface ReportSummary {
  id: string;
  run_id: string;
  title: string;
  question: string;
  depth: Depth;
  created_at: string;
  review_score: number | null;
  sources: number;
}

export interface ReportOut {
  id: string;
  run_id: string;
  title: string;
  question: string;
  depth: Depth;
  created_at: string;
  summary: string;
  markdown: string;
  sections: ReportSection[];
  references: Reference[];
  review: Review | null;
  removed_claims: string[];
  warnings: string[];
  sources: SourceOut[];
  claims: ClaimOut[];
}

export interface ModelUsage {
  tier: "large" | "medium" | "small";
  model: string;
  requests: number;
  limit: number;
  tokens: number;
}

export interface Usage {
  date: string;
  models: ModelUsage[];
  tavily_credits_today: number;
  runs_left: Record<Depth, number>;
  replay_mode: boolean;
}

// ---------------------------------------------------------------- SSE events

interface Base {
  run_id: string;
  ts: string;
  agent?: string | null;
  instance?: string | null;
  replay?: boolean;
}

export type RunEvent = Base &
  (
    | { type: "run_started"; question: string; depth: Depth; estimated_llm_calls: number }
    | { type: "agent_started" }
    | {
        type: "agent_finished";
        tokens: number;
        llm_calls: number;
        latency_ms: number;
        model: string | null;
        cached: boolean;
      }
    | { type: "agent_log"; message: string }
    | {
        type: "source_found";
        source: { id: string; title: string; url: string; kind: "web" | "paper"; domain: string | null };
      }
    | {
        type: "source_ranked";
        id: string;
        url: string;
        title: string;
        credibility: number;
        relevance: number;
        keep: boolean;
        reason: string;
      }
    | { type: "clarify_needed"; questions: string[] }
    | { type: "plan_ready"; plan: ResearchPlan }
    | { type: "loop"; kind: "research_more" | "revise"; round: number; reason: string }
    | { type: "section_written"; title: string }
    | { type: "review_scored"; overall: number; passed: boolean; scores: RubricScores }
    | { type: "warning"; message: string }
    | { type: "rate_limited"; model: string; wait_s: number }
    | {
        type: "run_done";
        report_id: string;
        total_tokens: number;
        llm_calls: number;
        duration_s: number;
      }
    | { type: "run_error"; message: string; cancelled?: boolean }
  );

export type RunEventType = RunEvent["type"];

export const EVENT_TYPES: RunEventType[] = [
  "run_started",
  "agent_started",
  "agent_finished",
  "agent_log",
  "source_found",
  "source_ranked",
  "clarify_needed",
  "plan_ready",
  "loop",
  "section_written",
  "review_scored",
  "warning",
  "rate_limited",
  "run_done",
  "run_error",
];
