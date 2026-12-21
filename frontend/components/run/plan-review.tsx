"use client";

import { ArrowDown, ArrowRight, ArrowUp, BookOpenText, ListTree, Plus, Trash } from "lucide-react";
import { useMemo, useState } from "react";

import type { ResearchPlan, SubQuestion } from "@/lib/types";
import { cn } from "@/lib/utils";

const MIN_QUESTIONS = 3;
const MAX_QUESTIONS = 6;
const STOPWORDS = new Set(
  "a an the of in on for to and or is are was were be what how why which who does do did can could should with by from about at as into than that this these those their its it".split(" "),
);

/** The backend wants 2 to 4 search queries per sub-question: the text, then its key words. */
export function toQueries(text: string): string[] {
  const clean = text.replace(/[?!.]+$/, "").trim();
  const keywords = clean
    .toLowerCase()
    .split(/[^a-z0-9-]+/)
    .filter((w) => w && !STOPWORDS.has(w))
    .join(" ");
  return keywords && keywords !== clean.toLowerCase() ? [clean, keywords] : [clean, `${clean} study`];
}

function nextId(questions: SubQuestion[]): string {
  const used = new Set(questions.map((q) => q.id));
  for (let i = 1; ; i++) if (!used.has(`Q${i}`)) return `Q${i}`;
}

export function PlanReview({
  plan,
  onApprove,
  busy,
  error,
}: {
  plan: ResearchPlan;
  onApprove: (edited: ResearchPlan | undefined) => void;
  busy: boolean;
  error: string | null;
}) {
  const [draft, setDraft] = useState<ResearchPlan>(plan);
  const changed = useMemo(() => JSON.stringify(draft) !== JSON.stringify(plan), [draft, plan]);
  const tooFew = draft.sub_questions.length < MIN_QUESTIONS;
  const empty = draft.sub_questions.some((q) => !q.text.trim());

  const updateQuestion = (id: string, patch: Partial<SubQuestion>) =>
    setDraft((d) => ({
      ...d,
      sub_questions: d.sub_questions.map((q) =>
        q.id === id ? { ...q, ...patch, ...(patch.text !== undefined ? { search_queries: toQueries(patch.text) } : {}) } : q,
      ),
    }));
  const removeQuestion = (id: string) =>
    setDraft((d) => ({
      ...d,
      sub_questions: d.sub_questions.filter((q) => q.id !== id),
      outline: d.outline.map((s) => ({ ...s, sub_question_ids: s.sub_question_ids.filter((x) => x !== id) })),
    }));
  const addQuestion = () =>
    setDraft((d) => ({
      ...d,
      sub_questions: [...d.sub_questions, { id: nextId(d.sub_questions), text: "", search_queries: [], needs_papers: false }],
    }));
  const moveSection = (i: number, by: -1 | 1) =>
    setDraft((d) => {
      const outline = [...d.outline];
      const j = i + by;
      if (j < 0 || j >= outline.length) return d;
      [outline[i], outline[j]] = [outline[j], outline[i]];
      return { ...d, outline };
    });

  return (
    <form
      className="flex h-full min-h-0 flex-col"
      onSubmit={(e) => {
        e.preventDefault();
        if (tooFew || empty) return;
        onApprove(changed ? draft : undefined);
      }}
    >
      <div className="mb-4 flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-[#8ea6e6]/15 text-[#8ea6e6]">
          <ListTree className="size-4.5" aria-hidden />
        </span>
        <div>
          <h2 className="text-lg font-semibold text-foreground">Check the plan</h2>
          <p className="text-sm text-muted-foreground">{draft.brief}</p>
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto pr-1">
        <section aria-labelledby="subq-title">
          <h3 id="subq-title" className="mb-2 text-[11px] font-medium tracking-wide text-subtle uppercase">
            Sub-questions, researched in parallel
          </h3>
          <ul className="space-y-2">
            {draft.sub_questions.map((q) => (
              <li key={q.id} className="group rounded-xl border border-hairline bg-raised/60 p-3">
                <div className="flex items-start gap-2">
                  <span className="mt-1.5 font-mono text-[11px] text-subtle">{q.id}</span>
                  <textarea
                    value={q.text}
                    onChange={(e) => updateQuestion(q.id, { text: e.target.value })}
                    rows={2}
                    aria-label={`Sub-question ${q.id}`}
                    placeholder="What should the agents find out?"
                    className="min-h-0 flex-1 resize-none rounded-md border border-transparent bg-transparent px-1.5 py-1 text-[14px] leading-snug text-foreground placeholder:text-subtle hover:border-hairline focus:border-lamp focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => removeQuestion(q.id)}
                    disabled={draft.sub_questions.length <= MIN_QUESTIONS}
                    className="rounded-md p-1.5 text-subtle hover:bg-panel hover:text-bad disabled:pointer-events-none disabled:opacity-30"
                    aria-label={`Remove ${q.id}`}
                    title={draft.sub_questions.length <= MIN_QUESTIONS ? "A plan needs at least 3 sub-questions" : "Remove"}
                  >
                    <Trash className="size-4" aria-hidden />
                  </button>
                </div>
                <label className="mt-1 ml-7 inline-flex cursor-pointer items-center gap-2 text-[12px] text-muted-foreground">
                  <input
                    type="checkbox"
                    checked={q.needs_papers}
                    onChange={(e) => updateQuestion(q.id, { needs_papers: e.target.checked })}
                    className="size-3.5 accent-[var(--lamp)]"
                  />
                  <BookOpenText className="size-3.5" aria-hidden /> Also search academic papers
                </label>
              </li>
            ))}
          </ul>
          <button
            type="button"
            onClick={addQuestion}
            disabled={draft.sub_questions.length >= MAX_QUESTIONS}
            className="mt-2 inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm text-muted-foreground hover:bg-raised hover:text-foreground disabled:opacity-40"
          >
            <Plus className="size-4" aria-hidden /> Add a sub-question
          </button>
        </section>

        <section aria-labelledby="outline-title">
          <h3 id="outline-title" className="mb-2 text-[11px] font-medium tracking-wide text-subtle uppercase">
            Report outline
          </h3>
          <ol className="space-y-1">
            {draft.outline.map((s, i) => (
              <li key={`${s.title}-${i}`} className="flex items-center gap-2 rounded-lg border border-hairline bg-raised/40 px-3 py-2">
                <span className="w-4 font-mono text-[11px] text-subtle">{i + 1}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] text-foreground">{s.title}</span>
                  <span className="block truncate text-[12px] text-subtle">{s.purpose}</span>
                </span>
                <span className="flex">
                  <button type="button" onClick={() => moveSection(i, -1)} disabled={i === 0} className="rounded p-1 text-subtle hover:text-foreground disabled:opacity-25" aria-label={`Move ${s.title} up`}>
                    <ArrowUp className="size-3.5" aria-hidden />
                  </button>
                  <button type="button" onClick={() => moveSection(i, 1)} disabled={i === draft.outline.length - 1} className="rounded p-1 text-subtle hover:text-foreground disabled:opacity-25" aria-label={`Move ${s.title} down`}>
                    <ArrowDown className="size-3.5" aria-hidden />
                  </button>
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>

      <div className="mt-4 flex items-center justify-between gap-4">
        <p className={cn("text-sm", error ? "text-bad" : "text-subtle")} role={error ? "alert" : undefined}>
          {error ?? (empty ? "Fill in or remove the empty sub-question." : changed ? "Your edits replace the Planner's plan." : "")}
        </p>
        <button
          type="submit"
          disabled={busy || tooFew || empty}
          className="inline-flex h-10 shrink-0 items-center gap-2 rounded-lg bg-lamp px-4 font-medium text-primary-foreground hover:bg-lamp/85 disabled:opacity-60"
        >
          {busy ? "Starting…" : "Approve and start research"} <ArrowRight className="size-4" aria-hidden />
        </button>
      </div>
    </form>
  );
}
