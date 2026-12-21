"use client";

import { ArrowRight, Play } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { api, ApiError } from "@/lib/api";
import type { CitationStyle, Depth, Usage } from "@/lib/types";
import { cn } from "@/lib/utils";

const DEPTHS: { id: Depth; label: string; time: string; detail: string }[] = [
  { id: "quick", label: "Quick", time: "about 3 min", detail: "3 sub-questions" },
  { id: "standard", label: "Standard", time: "about 6 min", detail: "5 sub-questions" },
  { id: "deep", label: "Deep", time: "about 10 min", detail: "6 sub-questions, 2 rounds" },
];

const AUDIENCES = ["General readers", "Students", "Researchers", "Policy makers", "Business leaders"];

export function NewResearchForm({ initialQuestion }: { initialQuestion: string }) {
  const router = useRouter();
  const [question, setQuestion] = useState(initialQuestion);
  const [depth, setDepth] = useState<Depth>("quick");
  const [audience, setAudience] = useState(AUDIENCES[0]);
  const [style, setStyle] = useState<CitationStyle>("apa");
  const [usage, setUsage] = useState<Usage | null>(null);
  const [usageError, setUsageError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [offerReplay, setOfferReplay] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    api.usage().then(setUsage, () => setUsageError(true));
  }, []);

  // grow the prompt box with its text
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 260)}px`;
  }, [question]);

  const left = usage?.runs_left[depth];
  const tooShort = question.trim().length < 8;

  async function start(replay = false) {
    setBusy(true);
    setError(null);
    try {
      const created = await api.createRun({ question: question.trim() || "Replay", depth, audience, citation_style: style, replay });
      router.push(created.replay ? `/run/${created.run_id}?replay=1` : `/run/${created.run_id}`);
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.status === 429) {
        setOfferReplay(true);
        setError(err.message);
      } else if (err instanceof ApiError && err.status === 404 && replay) {
        setError("There is no finished run to replay yet.");
      } else {
        setError(err instanceof Error ? err.message : "Could not start the run.");
      }
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!tooShort) void start();
      }}
      className="space-y-7"
    >
      <div>
        <label htmlFor="question" className="sr-only">
          Your research question
        </label>
        <textarea
          id="question"
          ref={box}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !tooShort) void start();
          }}
          rows={2}
          maxLength={500}
          autoFocus
          placeholder="What do you want to research?"
          className="w-full resize-none rounded-2xl border border-input bg-panel px-5 py-4 text-xl leading-snug text-foreground placeholder:text-subtle focus:border-lamp focus:outline-none"
        />
        <p className="mt-1.5 text-right text-[12px] text-subtle">{question.length} / 500</p>
      </div>

      <fieldset>
        <legend className="mb-2 text-[12px] font-medium tracking-wide text-subtle uppercase">Depth</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {DEPTHS.map((d) => {
            const runs = usage?.runs_left[d.id];
            return (
              <label
                key={d.id}
                className={cn(
                  "cursor-pointer rounded-xl border px-4 py-3 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-lamp",
                  depth === d.id ? "border-lamp bg-lamp-soft" : "border-hairline hover:border-subtle",
                )}
              >
                <input type="radio" name="depth" value={d.id} checked={depth === d.id} onChange={() => setDepth(d.id)} className="sr-only" />
                <span className="flex items-baseline justify-between">
                  <span className="font-medium text-foreground">{d.label}</span>
                  <span className="text-[12px] text-muted-foreground">{d.time}</span>
                </span>
                <span className="mt-0.5 block text-[12px] text-subtle">
                  {d.detail}
                  {runs !== undefined && ` · ${runs} left today`}
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>

      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label htmlFor="audience" className="mb-2 block text-[12px] font-medium tracking-wide text-subtle uppercase">
            Written for
          </label>
          <select
            id="audience"
            value={audience}
            onChange={(e) => setAudience(e.target.value)}
            className="h-10 w-full rounded-lg border border-input bg-panel px-3 text-sm text-foreground focus:border-lamp focus:outline-none"
          >
            {AUDIENCES.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </div>
        <fieldset>
          <legend className="mb-2 text-[12px] font-medium tracking-wide text-subtle uppercase">Citation style</legend>
          <div className="inline-flex rounded-lg border border-hairline p-0.5">
            {(["apa", "ieee"] as const).map((c) => (
              <label key={c} className={cn("cursor-pointer rounded-md px-4 py-1.5 text-sm has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-lamp", style === c ? "bg-raised text-foreground" : "text-muted-foreground")}>
                <input type="radio" name="style" value={c} checked={style === c} onChange={() => setStyle(c)} className="sr-only" />
                {c.toUpperCase()}
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-hairline pt-6">
        <p className="text-[13px] text-muted-foreground" aria-live="polite">
          {usage
            ? `Runs left today: Quick ${usage.runs_left.quick} · Standard ${usage.runs_left.standard} · Deep ${usage.runs_left.deep}`
            : usageError
              ? "Can't reach the server to check today's quota."
              : "Checking today's quota…"}
        </p>
        <div className="flex items-center gap-2">
          {(offerReplay || left === 0) && (
            <button
              type="button"
              onClick={() => void start(true)}
              disabled={busy}
              className="inline-flex h-11 items-center gap-2 rounded-lg border border-hairline px-4 text-sm text-foreground hover:bg-raised disabled:opacity-60"
            >
              <Play className="size-4" aria-hidden /> Watch a replay
            </button>
          )}
          <button
            type="submit"
            disabled={busy || tooShort || left === 0}
            className="inline-flex h-11 items-center gap-2 rounded-lg bg-lamp px-5 font-medium text-primary-foreground hover:bg-lamp/85 disabled:opacity-50"
          >
            {busy ? "Starting…" : "Start research"} <ArrowRight className="size-4" aria-hidden />
          </button>
        </div>
      </div>
      {left === 0 && !error && <p className="text-sm text-warn">Not enough Groq requests left today for a {depth} run. Try Quick, or watch a replay.</p>}
      {error && (
        <p className="text-sm text-bad" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
