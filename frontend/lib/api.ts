// The backend API (docs/08-api-and-data.md). NEXT_PUBLIC_API_URL is the only setting; no keys
// ever live in the frontend.

import type {
  Pending,
  ReportOut,
  ReportSummary,
  ResearchPlan,
  RunCreate,
  RunCreated,
  RunOut,
  Usage,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body: unknown = null,
  ) {
    super(message);
  }
}

function detail(body: unknown, fallback: string): string {
  if (body && typeof body === "object") {
    const b = body as { detail?: unknown; message?: unknown };
    if (typeof b.message === "string") return b.message;
    if (typeof b.detail === "string") return b.detail;
    if (Array.isArray(b.detail) && b.detail[0]?.msg) return String(b.detail[0].msg);
  }
  return fallback;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "content-type": "application/json", ...init?.headers },
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Can't reach the Inquira server. Is the backend running?", 0);
  }
  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(detail(body, `The server answered ${response.status}.`), response.status, body);
  }
  return body as T;
}

export const api = {
  createRun: (body: RunCreate) => call<RunCreated>("/runs", { method: "POST", body: JSON.stringify(body) }),
  getRun: (id: string) => call<RunOut>(`/runs/${id}`),
  answer: (id: string, answers: Record<string, string>) =>
    call<RunOut>(`/runs/${id}/answers`, { method: "POST", body: JSON.stringify({ answers }) }),
  approvePlan: (id: string, plan?: ResearchPlan) =>
    call<RunOut>(`/runs/${id}/plan`, {
      method: "POST",
      body: JSON.stringify(plan ? { approved: true, plan } : { approved: true }),
    }),
  cancel: (id: string) => call<RunOut>(`/runs/${id}/cancel`, { method: "POST" }),
  reports: () => call<ReportSummary[]>("/reports"),
  report: (id: string) => call<ReportOut>(`/reports/${id}`),
  usage: () => call<Usage>("/usage"),
};

export function exportUrl(reportId: string, format: "md" | "pdf" | "docx"): string {
  return `${API_URL}/reports/${reportId}/export?format=${format}`;
}

export function streamUrl(runId: string, replay?: { speed: number; maxGap?: number }): string {
  if (!replay) return `${API_URL}/runs/${runId}/stream`;
  const params = new URLSearchParams({ speed: String(replay.speed) });
  if (replay.maxGap !== undefined) params.set("max_gap", String(replay.maxGap));
  return `${API_URL}/replay/${runId}/stream?${params}`;
}

/** A resume right after a pause can race the run saving that pause: retry a 409 briefly. */
export async function resumeWithRetry(fn: () => Promise<RunOut>, tries = 4): Promise<RunOut> {
  for (let i = 0; ; i++) {
    try {
      return await fn();
    } catch (err) {
      if (!(err instanceof ApiError) || err.status !== 409 || i >= tries - 1) throw err;
      await new Promise((r) => setTimeout(r, 800));
    }
  }
}

export type { Pending };
