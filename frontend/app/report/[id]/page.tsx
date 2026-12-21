import { ArrowLeft, Info } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { HowMade } from "@/components/report/how-made";
import { ReportActions } from "@/components/report/report-actions";
import { citationIndex, ReportMarkdown } from "@/components/report/report-body";
import { ScoreCard } from "@/components/report/score-card";
import { Logo } from "@/components/site/logo";
import { api, ApiError } from "@/lib/api";
import { formatDuration, plainText } from "@/lib/format";
import type { ReportOut, RunOut } from "@/lib/types";

export const metadata = { title: "Report" };

function slug(text: string, i: number): string {
  return `${i + 1}-${text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48)}`;
}

function dateText(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

async function Report({ params }: Pick<PageProps<"/report/[id]">, "params">) {
  const { id } = await params;
  let report: ReportOut;
  let run: RunOut | null = null;
  try {
    report = await api.report(id);
    run = await api.getRun(report.run_id).catch(() => null);
  } catch (err) {
    const missing = err instanceof ApiError && err.status === 404;
    return (
      <main className="mx-auto max-w-md flex-1 px-6 py-24 text-center">
        <p className="font-serif text-2xl text-foreground">{missing ? "This report doesn't exist." : "The report couldn't be loaded."}</p>
        <p className="mt-2 text-muted-foreground">{missing ? "The link may be old or mistyped." : err instanceof Error ? err.message : ""}</p>
        <Link href="/library" className="mt-6 inline-block text-lamp underline underline-offset-2">
          Back to the library
        </Link>
      </main>
    );
  }

  const index = citationIndex(report.references, report.sources, report.claims);
  const kept = report.sources.filter((s) => s.keep).length;
  const sections = report.sections.map((s, i) => ({ ...s, anchor: slug(s.title, i) }));

  return (
    <main className="flex-1">
      <div className="mx-auto grid max-w-6xl gap-12 px-6 pt-10 pb-24 lg:grid-cols-[12rem_minmax(0,46rem)]">
        <nav aria-label="Contents" className="hidden lg:block">
          <div className="sticky top-8 space-y-1 text-[13px]">
            <p className="mb-2 text-[11px] font-medium tracking-wide text-subtle uppercase">Contents</p>
            <a href="#summary" className="block rounded px-2 py-1 text-muted-foreground hover:bg-raised hover:text-foreground">
              Summary
            </a>
            {sections.map((s) => (
              <a key={s.anchor} href={`#${s.anchor}`} className="block rounded px-2 py-1 leading-snug text-muted-foreground hover:bg-raised hover:text-foreground">
                {s.title}
              </a>
            ))}
            <a href="#references" className="block rounded px-2 py-1 text-muted-foreground hover:bg-raised hover:text-foreground">
              References
            </a>
          </div>
        </nav>

        <article className="min-w-0">
          <p className="text-[13px] text-muted-foreground">{report.question}</p>
          <h1 className="mt-2 font-serif text-[2.4rem] leading-[1.15] font-medium tracking-[-0.01em] text-balance text-foreground">
            {report.title}
          </h1>
          <p className="mt-3 text-[13px] text-subtle">
            {dateText(report.created_at)} · {report.depth[0].toUpperCase() + report.depth.slice(1)} research · {kept} sources
          </p>
          <div className="mt-5">
            <ReportActions reportId={report.id} />
          </div>

          <div className="mt-8">
            <ScoreCard
              review={report.review}
              sources={kept}
              minutes={run ? formatDuration(run.duration_s) : "n/a"}
              calls={run?.llm_calls ?? 0}
            />
          </div>

          <section id="summary" className="mt-10 scroll-mt-8 rounded-2xl border border-hairline bg-raised/60 px-6 py-5">
            <h2 className="mb-2 text-[11px] font-medium tracking-wide text-subtle uppercase">Summary</h2>
            <ReportMarkdown markdown={report.summary} index={index} />
          </section>

          {sections.map((s) => (
            <section key={s.anchor} id={s.anchor} className="mt-10 scroll-mt-8">
              <h2 className="mb-3 font-serif text-[1.65rem] leading-tight font-medium text-foreground">{s.title}</h2>
              <ReportMarkdown markdown={s.markdown} index={index} />
            </section>
          ))}

          <section id="references" className="mt-14 scroll-mt-8 border-t border-hairline pt-8">
            <h2 className="mb-4 font-serif text-[1.65rem] font-medium text-foreground">References</h2>
            <ol className="space-y-3 text-[14px] leading-relaxed">
              {report.references.map((r, i) => (
                <li key={r.id} id={`ref-${r.id}`} className="grid scroll-mt-8 grid-cols-[2rem_1fr] gap-1 text-foreground/90">
                  <span className="text-subtle tabular-nums">[{i + 1}]</span>
                  <span className="break-words [&_em]:italic">
                    <ReferenceText text={r.formatted} />
                  </span>
                </li>
              ))}
            </ol>
          </section>

          {(report.removed_claims.length > 0 || readerNotes(report.warnings).length > 0) && (
            <details className="mt-10 rounded-2xl border border-hairline bg-panel px-5 py-4 text-[13.5px]">
              <summary className="flex cursor-pointer items-center gap-2 font-medium text-foreground">
                <Info className="size-4 text-subtle" aria-hidden /> What the agents left out
              </summary>
              {report.removed_claims.length > 0 && (
                <>
                  <p className="mt-3 text-muted-foreground">Sentences removed because no source supported them:</p>
                  <ul className="mt-1 list-disc space-y-1 pl-5 text-foreground/80">
                    {report.removed_claims.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </>
              )}
              {readerNotes(report.warnings).length > 0 && (
                <>
                  <p className="mt-3 text-muted-foreground">Notes from the run:</p>
                  <ul className="mt-1 list-disc space-y-1 pl-5 text-foreground/80">
                    {readerNotes(report.warnings).map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </>
              )}
            </details>
          )}

          <div className="mt-6">
            <HowMade runId={report.run_id} />
          </div>
        </article>
      </div>
    </main>
  );
}

/** References come as text with *italic* titles; render those without a Markdown parser. */
function ReferenceText({ text }: { text: string }) {
  const parts = plainText(text).split(/(\*[^*]+\*|https?:\/\/\S+)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("*") && p.endsWith("*") ? (
          <em key={i}>{p.slice(1, -1)}</em>
        ) : /^https?:\/\//.test(p) ? (
          <a key={i} href={p} target="_blank" rel="noreferrer" className="text-lamp underline-offset-2 [overflow-wrap:anywhere] hover:underline">
            {p}
          </a>
        ) : (
          p
        ),
      )}
    </>
  );
}

export default function Page({ params }: PageProps<"/report/[id]">) {
  return (
    <div className="paper flex min-h-dvh flex-col">
      <header className="border-b border-hairline">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <Logo />
          <Link href="/library" className="inline-flex items-center gap-1.5 text-[13px] text-muted-foreground hover:text-foreground">
            <ArrowLeft className="size-3.5" aria-hidden /> Library
          </Link>
        </div>
      </header>
      <Suspense fallback={<main className="mx-auto w-full max-w-3xl flex-1 px-6 py-16 text-sm text-subtle">Loading the report…</main>}>
        <Report params={params} />
      </Suspense>
    </div>
  );
}

/**
 * Run notes a reader cares about. Model switches and rate-limit waits are how the free tier
 * works, not something the report left out, so they stay in the live view only. Repeats go.
 */
function readerNotes(warnings: string[]): string[] {
  const notes = warnings
    .filter((w) => !/Used fallback model|rate limit|is busy/i.test(w))
    .map((w) => w.replace(/^[a-z_]+: /, ""));
  return [...new Set(notes)];
}
