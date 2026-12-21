"use client";

import { ArrowRight, MessageCircleQuestionMark } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";

const NO_PREFERENCE = "No preference";

/** Quick replies by what the question is about. The Clarifier sends questions only. */
export function suggestions(question: string): string[] {
  const q = question.toLowerCase();
  if (/audience|who (is|will)|reader/.test(q)) return ["General readers", "Students", "Policy makers", "Professionals"];
  if (/region|country|geograph|where|location/.test(q)) return ["Global", "Europe", "North America", "South Asia"];
  if (/time|period|years|recent|when|since/.test(q)) return ["Last 5 years", "Since 2015", "All available data"];
  if (/depth|detail|technical|level/.test(q)) return ["Plain language", "Some technical detail", "Expert level"];
  return [];
}

export function ClarifyForm({
  questions,
  onSubmit,
  busy,
  error,
}: {
  questions: string[];
  onSubmit: (answers: Record<string, string>) => void;
  busy: boolean;
  error: string | null;
}) {
  const [answers, setAnswers] = useState<string[]>(() => questions.map(() => ""));
  const set = (i: number, value: string) => setAnswers((a) => a.map((v, j) => (j === i ? value : v)));

  return (
    <form
      className="flex h-full flex-col"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit(Object.fromEntries(answers.map((a, i) => [String(i), a.trim() || NO_PREFERENCE])));
      }}
    >
      <div className="mb-5 flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-[#9aa8bd]/15 text-[#9aa8bd]">
          <MessageCircleQuestionMark className="size-4.5" aria-hidden />
        </span>
        <div>
          <h2 className="text-lg font-semibold text-foreground">A few quick questions first</h2>
          <p className="text-sm text-muted-foreground">
            The Clarifier wants to aim the research well. Tap a reply or type your own. Skipping is fine.
          </p>
        </div>
      </div>

      <ol className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
        {questions.map((question, i) => {
          const chips = [...suggestions(question), NO_PREFERENCE];
          return (
            <li key={question} className="rounded-xl border border-hairline bg-raised/60 p-4">
              <label htmlFor={`answer-${i}`} className="block text-[15px] font-medium text-foreground">
                {question}
              </label>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {chips.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => set(i, answers[i] === chip ? "" : chip)}
                    aria-pressed={answers[i] === chip}
                    className={cn(
                      "rounded-full border px-3 py-1 text-[13px] transition-colors",
                      answers[i] === chip
                        ? "border-lamp bg-lamp-soft text-foreground"
                        : "border-hairline text-muted-foreground hover:border-subtle hover:text-foreground",
                    )}
                  >
                    {chip}
                  </button>
                ))}
              </div>
              <input
                id={`answer-${i}`}
                value={answers[i]}
                onChange={(e) => set(i, e.target.value)}
                placeholder="Or type an answer"
                className="mt-3 h-9 w-full rounded-lg border border-input bg-background/60 px-3 text-sm text-foreground placeholder:text-subtle focus:border-lamp focus:outline-none"
              />
            </li>
          );
        })}
      </ol>

      <div className="mt-4 flex items-center justify-between gap-4">
        <p className="text-sm text-bad" role="alert">
          {error}
        </p>
        <button
          type="submit"
          disabled={busy}
          className="inline-flex h-10 items-center gap-2 rounded-lg bg-lamp px-4 font-medium text-primary-foreground hover:bg-lamp/85 disabled:opacity-60"
        >
          {busy ? "Sending…" : "Continue"} <ArrowRight className="size-4" aria-hidden />
        </button>
      </div>
    </form>
  );
}
