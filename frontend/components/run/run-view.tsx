"use client";

// /run/[id]: clarify, plan review and the live run on one page (docs/09-frontend-ui.md). With
// ?replay=1 it plays a stored run's events instead (no API calls), for the pitch.

import { CircleStop, Play, RotateCcw, WifiOff } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useStore } from "zustand";

import { Logo } from "@/components/site/logo";
import { api, ApiError, resumeWithRetry } from "@/lib/api";
import { expectedPause, keptSources, pauseForm, type PauseKind } from "@/lib/run-state";
import { useRunStream } from "@/lib/sse";
import { createRunStore } from "@/lib/store";
import type { ResearchPlan, RunOut } from "@/lib/types";
import { cn } from "@/lib/utils";

import { AgentGraph } from "./agent-graph";
import { ClarifyForm } from "./clarify-form";
import { ActivityFeed, CostMeter, PhaseBar, ReportReady, SourcesPanel } from "./panels";
import { PlanReview } from "./plan-review";

function useTicker(on: boolean): number {
  // 0 until mounted: the server render must not read the clock (cacheComponents prerendering)
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!on) return;
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const t = setInterval(tick, 1000);
    return () => {
      clearTimeout(first);
      clearInterval(t);
    };
  }, [on]);
  return now;
}

function Panel({ title, aside, className, children }: { title: string; aside?: React.ReactNode; className?: string; children: React.ReactNode }) {
  return (
    <section className={cn("flex min-h-0 flex-col rounded-xl border border-hairline bg-panel", className)} aria-label={title}>
      <header className="flex h-9 shrink-0 items-center justify-between border-b border-hairline px-3">
        <h2 className="text-[11px] font-medium tracking-wide text-subtle uppercase">{title}</h2>
        {aside}
      </header>
      <div className="min-h-0 flex-1 p-2">{children}</div>
    </section>
  );
}

export function RunView({ runId, replaySpeed }: { runId: string; replaySpeed?: number }) {
  const replay = replaySpeed !== undefined;
  const store = useMemo(() => createRunStore(runId), [runId]);
  const s = useStore(store);
  const [run, setRun] = useState<RunOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [sent, setSent] = useState<PauseKind | null>(null);
  const [confirmStop, setConfirmStop] = useState(false);
  const [replayKey, setReplayKey] = useState(0);

  const load = useCallback(async () => {
    try {
      const r = await api.getRun(runId);
      setRun(r);
      setLoadError(null);
      if (!replay) store.getState().setPending(r.pending);
    } catch (err) {
      setLoadError(err instanceof ApiError && err.status === 404 ? "There is no run with this link." : err instanceof Error ? err.message : "Something went wrong.");
    }
  }, [runId, replay, store]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loading data from the API on mount
    void load();
  }, [load]);

  const stream = useRunStream(store, loadError ? null : runId, {
    replay: replay ? { speed: replaySpeed, maxGap: 2 } : undefined,
    enabled: replay || run !== null,
    restartKey: replayKey,
  });

  // The server saves a pause a moment after its event (clarify_needed, plan_ready) arrives: ask
  // for the run's state until the saved pause is the one the stream announced.
  const expected = replay ? null : expectedPause(s);
  const serverPause = run?.pending?.type ?? null;
  const waitingForServer = expected !== null && serverPause !== expected && sent !== expected;
  useEffect(() => {
    if (!waitingForServer) return;
    const t = setTimeout(() => void load(), 700);
    return () => clearTimeout(t);
  }, [waitingForServer, s.lastSeq, run, load]);

  const live = !replay && (s.status === "running" || s.status === "paused" || s.status === "connecting");
  const now = useTicker(live && s.status !== "connecting");
  const elapsed =
    s.durationS ??
    (s.startedAt ? Math.max(0, ((live && now ? now : (s.lastEventAt ?? s.startedAt)) - s.startedAt) / 1000) : 0);

  const pending = run?.pending ?? null;
  const form = replay ? null : pauseForm(s, serverPause, sent);
  const showClarify = form === "clarify";
  const showPlan = form === "plan_review";

  async function answer(answers: Record<string, string>) {
    setBusy(true);
    setActionError(null);
    try {
      const r = await resumeWithRetry(() => api.answer(runId, answers));
      setRun(r);
      setSent("clarify");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not send the answers.");
    } finally {
      setBusy(false);
    }
  }

  async function approve(plan: ResearchPlan | undefined) {
    setBusy(true);
    setActionError(null);
    try {
      const r = await resumeWithRetry(() => api.approvePlan(runId, plan));
      setRun(r);
      setSent("plan_review");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not start the research.");
    } finally {
      setBusy(false);
    }
  }

  async function stop() {
    if (!confirmStop) {
      setConfirmStop(true);
      setTimeout(() => setConfirmStop(false), 3000);
      return;
    }
    try {
      setRun(await api.cancel(runId));
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not stop the run.");
    }
  }

  if (loadError) {
    return (
      <main className="grid flex-1 place-items-center px-6">
        <div className="max-w-sm text-center">
          <WifiOff className="mx-auto size-6 text-subtle" aria-hidden />
          <p className="mt-3 text-foreground">{loadError}</p>
          <div className="mt-4 flex justify-center gap-2">
            <button onClick={() => void load()} className="rounded-lg border border-hairline px-3 py-1.5 text-sm hover:bg-raised">
              Try again
            </button>
            <Link href="/new" className="rounded-lg bg-lamp px-3 py-1.5 text-sm font-medium text-primary-foreground">
              New research
            </Link>
          </div>
        </div>
      </main>
    );
  }

  const question = s.question || run?.question || "";
  const pausedView = showClarify || showPlan;

  return (
    <main className="flex h-dvh min-h-[640px] flex-col gap-3 overflow-hidden p-3">
      {/* top bar */}
      <div className="flex shrink-0 items-center gap-4 px-1">
        <Logo className="shrink-0" />
        <p className="min-w-0 flex-1 truncate text-[15px] text-foreground" title={question}>
          {question || <span className="text-subtle">Loading…</span>}
        </p>
        {stream === "reconnecting" && (
          <span className="text-[12px] text-warn" role="status">
            Reconnecting…
          </span>
        )}
        {stream === "closed" && !["done", "failed", "cancelled"].includes(s.status) && (
          <span className="flex items-center gap-2 text-[12px] text-warn" role="status">
            Lost the connection to the server.
            <button onClick={() => window.location.reload()} className="underline underline-offset-2 hover:text-foreground">
              Reload
            </button>
          </span>
        )}
        {replay ? (
          <span className="flex items-center gap-2">
            <span className="rounded-full border border-hairline px-2.5 py-1 text-[12px] text-muted-foreground">
              <Play className="mr-1 inline size-3" aria-hidden />
              Replay of a recorded run, no API calls
            </span>
            {s.status === "done" && (
              <button
                onClick={() => {
                  store.getState().reset();
                  setReplayKey((k) => k + 1);
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-hairline px-2.5 py-1 text-[12px] hover:bg-raised"
              >
                <RotateCcw className="size-3" aria-hidden /> Play again
              </button>
            )}
          </span>
        ) : (
          live && (
            <button
              onClick={() => void stop()}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[12px] transition-colors",
                confirmStop ? "border-bad text-bad" : "border-hairline text-muted-foreground hover:text-foreground",
              )}
            >
              <CircleStop className="size-3.5" aria-hidden /> {confirmStop ? "Stop this run?" : "Stop"}
            </button>
          )
        )}
      </div>

      <div className="shrink-0 px-1">
        <PhaseBar phase={s.phase} done={s.status === "done"} />
      </div>

      {pausedView ? (
        <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-3">
          <Panel title="Agents">
            <AgentGraph nodes={s.nodes} loops={s.loops} />
          </Panel>
          <section className="min-h-0 rounded-xl border border-hairline bg-panel p-5" aria-live="polite">
            {showClarify && pending?.type === "clarify" && (
              <ClarifyForm questions={pending.questions} onSubmit={(a) => void answer(a)} busy={busy} error={actionError} />
            )}
            {showPlan && pending?.type === "plan_review" && (
              <PlanReview plan={pending.plan} onApprove={(p) => void approve(p)} busy={busy} error={actionError} />
            )}
          </section>
        </div>
      ) : (
        <div key={replayKey} className="grid min-h-0 flex-1 grid-cols-[minmax(0,43fr)_minmax(0,33fr)_minmax(0,24fr)] gap-3">
          <Panel title="Agents">
            <AgentGraph nodes={s.nodes} loops={s.loops} />
          </Panel>
          <Panel title="Activity">
            <ActivityFeed feed={s.feed} startedAt={s.startedAt} />
          </Panel>
          <Panel title="Sources">
            <SourcesPanel sources={s.sources} order={s.sourceOrder} />
          </Panel>
        </div>
      )}

      <div className="shrink-0 space-y-3">
        {s.status === "done" && s.reportId && (
          <ReportReady reportId={s.reportId} score={s.review?.overall ?? null} sources={keptSources(s)} seconds={elapsed} replay={replay} />
        )}
        {(s.status === "failed" || s.status === "cancelled") && (
          <div className="flex items-center gap-3 rounded-xl border border-bad/40 bg-bad/10 px-4 py-3" role="alert">
            <p className="flex-1 text-sm text-foreground">
              {s.status === "cancelled" ? "The run was stopped." : `The run stopped: ${s.error}`}
            </p>
            <Link href={`/new?q=${encodeURIComponent(question)}`} className="rounded-lg border border-hairline px-3 py-1.5 text-sm hover:bg-raised">
              Try again
            </Link>
          </div>
        )}
        <div className="rounded-xl border border-hairline bg-panel px-4 py-2.5">
          <CostMeter nodes={s.nodes} calls={s.calls} tokens={s.tokens} seconds={elapsed} estimatedCalls={s.estimatedCalls} />
        </div>
      </div>
    </main>
  );
}
