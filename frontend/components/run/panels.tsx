"use client";

// The live run's panels around the graph: phase bar, activity feed, sources, cost meter.

import { ArrowRight, Clock3, FileText, Repeat2, TriangleExclamationPoint } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { AGENT_BY_ID, AGENTS, type NodeId, PHASES, type Phase } from "@/lib/agents";
import { type FeedLine, type NodeState, phaseIndex, type SourceCard } from "@/lib/run-state";
import { compactNumber, formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

// ------------------------------------------------------------------ phase bar

export function PhaseBar({ phase, done }: { phase: Phase | null; done: boolean }) {
  const current = done ? PHASES.length : phaseIndex(phase);
  return (
    <ol className="grid grid-cols-5 gap-1.5" aria-label="Run progress">
      {PHASES.map((p, i) => {
        const state = i < current ? "done" : i === current ? "now" : "next";
        return (
          <li key={p.id} className="min-w-0" aria-current={state === "now" ? "step" : undefined}>
            <div
              className={cn(
                "h-1 rounded-full transition-colors duration-500",
                state === "done" && "bg-lamp/70",
                state === "now" && "bg-lamp",
                state === "next" && "bg-hairline",
              )}
            />
            <span
              className={cn(
                "mt-1.5 block truncate text-[11px] font-medium tracking-wide uppercase",
                state === "next" ? "text-subtle" : "text-foreground",
              )}
            >
              {p.label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

// ------------------------------------------------------------------ activity feed

function clock(at: number, start: number | null): string {
  const s = Math.max(0, Math.round((at - (start ?? at)) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const KIND_STYLE: Record<FeedLine["kind"], string> = {
  log: "text-foreground/90",
  milestone: "text-foreground",
  warning: "text-warn",
  wait: "text-muted-foreground",
  loop: "text-lamp",
  error: "text-bad",
  done: "text-ok font-medium",
};

export function ActivityFeed({ feed, startedAt }: { feed: FeedLine[]; startedAt: number | null }) {
  const end = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [follow, setFollow] = useState(true);

  useEffect(() => {
    if (follow) end.current?.scrollIntoView({ block: "end" });
  }, [feed.length, follow]);

  return (
    <div
      ref={box}
      className="h-full overflow-y-auto pr-1"
      onScroll={(e) => {
        const el = e.currentTarget;
        setFollow(el.scrollHeight - el.scrollTop - el.clientHeight < 40);
      }}
    >
      {feed.length === 0 && <p className="px-1 py-6 text-sm text-subtle">Waiting for the first agent…</p>}
      <ul className="space-y-0.5" aria-live="polite" aria-relevant="additions">
        {feed.map((line) => {
          const info = line.node ? AGENT_BY_ID[line.node] : null;
          const Icon = line.kind === "loop" ? Repeat2 : line.kind === "wait" ? Clock3 : line.kind === "warning" || line.kind === "error" ? TriangleExclamationPoint : info?.icon;
          return (
            <li key={line.seq} className="animate-slide-in grid grid-cols-[1.25rem_1fr_auto] items-start gap-2 rounded-md px-1 py-1 text-[13px] leading-snug hover:bg-raised/60">
              <span className="mt-px grid size-5 place-items-center" style={{ color: info?.color ?? "var(--subtle)" }}>
                {Icon && <Icon className="size-3.5" aria-hidden />}
              </span>
              <span className="min-w-0">
                <span className="font-medium" style={{ color: info?.color }}>
                  {info?.name ?? "Inquira"}
                  {line.instance && line.node !== "supervisor_research" && line.node !== "supervisor_review" ? ` ${line.instance}` : ""}
                </span>
                <span className="text-subtle"> · </span>
                <span className={KIND_STYLE[line.kind]}>{line.text}</span>
              </span>
              <time className="mt-px font-mono text-[11px] text-subtle tabular-nums">{clock(line.at, startedAt)}</time>
            </li>
          );
        })}
      </ul>
      <div ref={end} />
    </div>
  );
}

// ------------------------------------------------------------------ sources

function initials(domain: string): string {
  const name = domain.split(".").filter((p) => !["www", "com", "org", "net", "gov", "edu", "co"].includes(p))[0] ?? domain;
  return name.slice(0, 2).toUpperCase();
}

function hue(text: string): number {
  let h = 0;
  for (const ch of text) h = (h * 31 + ch.charCodeAt(0)) % 360;
  return h;
}

/**
 * Newest first while searching. Once the Source Evaluator has scored them: kept sources by
 * credibility, then any not scored yet, then dropped ones (faded) at the bottom.
 */
function sortSources(sources: Record<string, SourceCard>, order: string[]): string[] {
  const newest = [...order].reverse();
  const rank = (u: string) => (sources[u].keep === true ? 0 : sources[u].keep === false ? 2 : 1);
  return newest
    .map((u, i) => ({ u, i }))
    .sort((a, b) => rank(a.u) - rank(b.u) || (sources[b.u].credibility ?? 0) - (sources[a.u].credibility ?? 0) || a.i - b.i)
    .map(({ u }) => u);
}

export function SourcesPanel({ sources, order }: { sources: Record<string, SourceCard>; order: string[] }) {
  const kept = order.filter((u) => sources[u].keep).length;
  const ranked = order.filter((u) => sources[u].id).length;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <p className="mb-2 px-1 text-[12px] text-muted-foreground">
        {order.length === 0 ? "No sources yet" : ranked ? `${kept} kept of ${order.length} found` : `${order.length} found`}
      </p>
      <ul className="min-h-0 flex-1 space-y-1.5 overflow-y-auto pr-1">
        {sortSources(sources, order).map((url) => {
          const s = sources[url];
          const dropped = s.keep === false;
          return (
            <li
              key={url}
              className={cn("animate-slide-in rounded-lg border border-hairline bg-raised/70 p-2 transition-opacity duration-500", dropped && "opacity-40")}
            >
              <div className="flex items-start gap-2">
                {/* a letter tile instead of a favicon: no third-party requests from the page */}
                <span
                  className="grid size-6 shrink-0 place-items-center rounded font-mono text-[9px] font-semibold"
                  style={{ backgroundColor: `hsl(${hue(s.domain)} 30% 26%)`, color: `hsl(${hue(s.domain)} 60% 82%)` }}
                  aria-hidden
                >
                  {s.kind === "paper" ? <FileText className="size-3" /> : initials(s.domain)}
                </span>
                <div className="min-w-0 flex-1">
                  <a href={url} target="_blank" rel="noreferrer" className="line-clamp-2 text-[12.5px] leading-snug text-foreground hover:text-lamp">
                    {s.title}
                  </a>
                  <div className="mt-1 flex items-center gap-1.5 text-[11px] text-subtle">
                    {s.id && <span className="font-mono text-muted-foreground">{s.id}</span>}
                    <span className="truncate">{s.domain}</span>
                    <span className={cn("ml-auto shrink-0 rounded px-1 text-[10px] uppercase", s.kind === "paper" ? "bg-[#a593d6]/15 text-[#c3b6ea]" : "bg-[#6fb4c6]/12 text-[#9fd0dc]")}>
                      {s.kind === "paper" ? "paper" : "web"}
                    </span>
                  </div>
                </div>
              </div>
              {s.credibility !== null && (
                <div className="mt-1.5 flex items-center gap-2" title={s.reason ?? undefined}>
                  <div className="h-1 flex-1 overflow-hidden rounded-full bg-hairline">
                    <div
                      className="h-full rounded-full transition-[width] duration-700"
                      style={{ width: `${Math.round(s.credibility * 100)}%`, backgroundColor: dropped ? "var(--subtle)" : "var(--ok)" }}
                    />
                  </div>
                  <span className="font-mono text-[10px] text-subtle tabular-nums">{s.credibility.toFixed(1)}</span>
                  {dropped && <span className="text-[10px] text-subtle">dropped</span>}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ cost meter


export function CostMeter({
  nodes,
  calls,
  tokens,
  seconds,
  estimatedCalls,
}: {
  nodes: Record<NodeId, NodeState>;
  calls: number;
  tokens: number;
  seconds: number;
  estimatedCalls: number | null;
}) {
  const max = Math.max(1, ...AGENTS.map((a) => nodes[a.id].tokens));
  return (
    <div className="flex items-center gap-6">
      <dl className="flex shrink-0 gap-6">
        <Stat label="LLM calls" value={estimatedCalls ? `${calls} / ~${estimatedCalls}` : String(calls)} />
        <Stat label="Tokens" value={compactNumber(tokens)} />
        <Stat label="Time" value={formatDuration(seconds)} />
      </dl>
      <div className="flex min-w-0 flex-1 items-end gap-1.5" aria-label="Tokens by agent">
        {AGENTS.filter((a) => a.id !== "publish").map((a) => {
          const n = nodes[a.id];
          return (
            <div key={a.id} className="min-w-0 flex-1" title={`${a.name}: ${n.tokens} tokens, ${n.calls} calls`}>
              <div className="flex h-8 items-end justify-center">
                <div
                  className="w-full max-w-6 rounded-t-sm transition-[height] duration-700"
                  style={{ height: `${Math.max(n.tokens ? 12 : 4, (n.tokens / max) * 100)}%`, backgroundColor: n.tokens ? a.color : "var(--hairline)" }}
                />
              </div>
              <a.icon className="mx-auto mt-1 size-3" style={{ color: n.tokens ? a.color : "var(--subtle)" }} aria-hidden />
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[10px] font-medium tracking-wide text-subtle uppercase">{label}</dt>
      <dd className="font-mono text-[15px] text-foreground tabular-nums">{value}</dd>
    </div>
  );
}

// ------------------------------------------------------------------ report ready

export function ReportReady({ reportId, score, sources, seconds, replay }: { reportId: string; score: number | null; sources: number; seconds: number; replay: boolean }) {
  return (
    <div className="animate-slide-in flex items-center gap-4 rounded-xl border border-lamp/50 bg-lamp-soft px-4 py-3">
      <span className="grid size-9 place-items-center rounded-lg bg-lamp text-primary-foreground">
        <FileText className="size-4.5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <p className="font-medium text-foreground">{replay ? "That's how the report was made" : "Report ready"}</p>
        <p className="text-[13px] text-muted-foreground">
          {score !== null && <>Review score {score.toFixed(2)} · </>}
          {sources} sources · {formatDuration(seconds)}
        </p>
      </div>
      <Link
        href={`/report/${reportId}`}
        className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-lamp px-3.5 text-sm font-medium text-primary-foreground hover:bg-lamp/85"
      >
        Open report <ArrowRight className="size-4" aria-hidden />
      </Link>
    </div>
  );
}
