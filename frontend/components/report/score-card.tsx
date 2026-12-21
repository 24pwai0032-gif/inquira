import type { Review } from "@/lib/types";

const RUBRIC: { key: keyof Review["scores"]; label: string }[] = [
  { key: "factual_accuracy", label: "Factual accuracy" },
  { key: "citation_accuracy", label: "Citation accuracy" },
  { key: "completeness", label: "Completeness" },
  { key: "source_quality", label: "Source quality" },
  { key: "clarity", label: "Clarity" },
];

export function ScoreCard({ review, sources, minutes, calls }: { review: Review | null; sources: number; minutes: string; calls: number }) {
  return (
    <section aria-label="Review score" className="grid gap-6 rounded-2xl border border-hairline bg-panel p-5 sm:grid-cols-[auto_1fr]">
      <div className="flex flex-col justify-between gap-4 sm:w-40">
        <div>
          <p className="text-[11px] font-medium tracking-wide text-subtle uppercase">Reviewer score</p>
          <p className="font-serif text-5xl leading-none font-medium text-foreground tabular-nums">
            {review ? review.overall.toFixed(2) : "n/a"}
          </p>
          {review && (
            <p className={review.passed ? "mt-1 text-[13px] text-ok" : "mt-1 text-[13px] text-warn"}>
              {review.passed ? "Passed the 0.75 bar" : "Published below the 0.75 bar"}
            </p>
          )}
        </div>
        <dl className="grid grid-cols-3 gap-2 text-[12px] sm:grid-cols-1">
          <div>
            <dt className="text-subtle">Sources used</dt>
            <dd className="font-medium text-foreground">{sources}</dd>
          </div>
          <div>
            <dt className="text-subtle">Time taken</dt>
            <dd className="font-medium text-foreground">{minutes}</dd>
          </div>
          <div>
            <dt className="text-subtle">LLM calls</dt>
            <dd className="font-medium text-foreground">{calls}</dd>
          </div>
        </dl>
      </div>
      {review && (
        <ul className="space-y-2.5 self-center">
          {RUBRIC.map(({ key, label }) => (
            <li key={key} className="grid grid-cols-[9rem_1fr_2.5rem] items-center gap-3 text-[13px]">
              <span className="text-muted-foreground">{label}</span>
              <span className="h-1.5 overflow-hidden rounded-full bg-raised">
                <span className="block h-full rounded-full bg-foreground/70" style={{ width: `${Math.round(review.scores[key] * 100)}%` }} />
              </span>
              <span className="text-right font-mono text-[12px] text-foreground tabular-nums">{review.scores[key].toFixed(2)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
