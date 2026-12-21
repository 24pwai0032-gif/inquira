"use client";

import { FileText, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import type { ReportSummary } from "@/lib/types";

export function ReportGrid({ reports }: { reports: ReportSummary[] }) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const shown = q ? reports.filter((r) => `${r.title} ${r.question}`.toLowerCase().includes(q)) : reports;

  if (reports.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-hairline px-6 py-16 text-center">
        <FileText className="mx-auto size-6 text-subtle" aria-hidden />
        <p className="mt-3 text-foreground">No reports yet.</p>
        <p className="text-sm text-muted-foreground">Finished reports show up here.</p>
        <Link href="/new" className="mt-5 inline-block rounded-lg bg-lamp px-4 py-2 text-sm font-medium text-primary-foreground">
          Start researching
        </Link>
      </div>
    );
  }

  return (
    <>
      <div className="relative mb-6 max-w-sm">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search reports"
          aria-label="Search reports"
          className="h-10 w-full rounded-lg border border-input bg-panel pr-3 pl-9 text-sm text-foreground placeholder:text-subtle focus:border-lamp focus:outline-none"
        />
      </div>
      {shown.length === 0 && <p className="text-muted-foreground">No report matches “{query}”.</p>}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((r) => (
          <li key={r.id}>
            <Link href={`/report/${r.id}`} className="group flex h-full flex-col rounded-xl border border-hairline bg-panel p-4 transition-colors hover:border-lamp/50">
              <p className="line-clamp-3 font-medium leading-snug text-foreground group-hover:text-lamp">{r.title}</p>
              <p className="mt-2 line-clamp-2 text-[13px] text-muted-foreground">{r.question}</p>
              <p className="mt-auto flex items-center gap-2 pt-4 text-[12px] text-subtle">
                <span>{new Date(r.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span>·
                <span className="capitalize">{r.depth}</span>·<span>{r.sources} sources</span>
                {r.review_score !== null && <span className="ml-auto rounded bg-raised px-1.5 py-0.5 font-mono text-foreground">{r.review_score.toFixed(2)}</span>}
              </p>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
