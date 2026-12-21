import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { ReplayPreview } from "@/components/landing/replay-preview";
import { SiteHeader } from "@/components/site/site-header";

const EXAMPLES = [
  "Does a four-day work week improve wellbeing and productivity?",
  "How effective are heat pumps in cold climates?",
  "What does research say about AI tutors and student learning?",
];

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-10 px-6 py-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
        <section>
          <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-hairline px-3 py-1 text-[12px] text-muted-foreground">
            <span className="size-1.5 rounded-full bg-lamp" aria-hidden /> 10 agents and a supervisor
          </p>
          <h1 className="text-[2.75rem] leading-[1.08] font-semibold tracking-[-0.02em] text-balance text-foreground sm:text-[3.25rem]">
            Research reports you can actually cite.
          </h1>
          <p className="mt-5 max-w-lg text-lg text-muted-foreground">
            Ten AI agents plan, search, fact-check and write. You watch every step.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Link
              href="/new"
              className="inline-flex h-11 items-center gap-2 rounded-lg bg-lamp px-5 font-medium text-primary-foreground hover:bg-lamp/85"
            >
              Start researching <ArrowRight className="size-4" aria-hidden />
            </Link>
            <Link href="/library" className="inline-flex h-11 items-center rounded-lg px-4 text-muted-foreground hover:bg-raised hover:text-foreground">
              Read finished reports
            </Link>
          </div>
          <div className="mt-10">
            <p className="mb-2 text-[12px] text-subtle">Or try one of these</p>
            <ul className="flex flex-col items-start gap-2">
              {EXAMPLES.map((q) => (
                <li key={q}>
                  <Link
                    href={`/new?q=${encodeURIComponent(q)}`}
                    className="inline-block rounded-full border border-hairline px-3.5 py-1.5 text-[13.5px] text-muted-foreground transition-colors hover:border-lamp/60 hover:text-foreground"
                  >
                    {q}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </section>
        <section className="rounded-2xl border border-hairline bg-panel/70 p-3">
          <ReplayPreview />
        </section>
      </main>
      <footer className="border-t border-hairline">
        <p className="mx-auto max-w-6xl px-6 py-5 text-[12px] text-subtle">Runs on free, open models via Groq.</p>
      </footer>
    </>
  );
}
