import { Suspense } from "react";

import { ReportGrid } from "@/components/library/report-grid";
import { SiteHeader } from "@/components/site/site-header";
import { api } from "@/lib/api";

export const metadata = { title: "Library" };

async function Reports() {
  let reports;
  try {
    reports = await api.reports();
  } catch (err) {
    return (
      <p className="rounded-xl border border-bad/40 bg-bad/10 px-4 py-3 text-sm text-foreground" role="alert">
        {err instanceof Error ? err.message : "The reports couldn’t be loaded."}
      </p>
    );
  }
  return <ReportGrid reports={reports} />;
}

export default function Page() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-12">
        <h1 className="mb-1 text-3xl font-semibold tracking-tight text-foreground">Library</h1>
        <p className="mb-8 text-muted-foreground">Every finished report, newest first.</p>
        <Suspense
          fallback={
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2].map((i) => (
                <li key={i} className="h-36 animate-pulse rounded-xl border border-hairline bg-panel" />
              ))}
            </ul>
          }
        >
          <Reports />
        </Suspense>
      </main>
    </>
  );
}
