import { Suspense } from "react";

import { NewResearchForm } from "@/components/new/new-research-form";
import { SiteHeader } from "@/components/site/site-header";

export const metadata = { title: "New research" };

async function Form({ searchParams }: Pick<PageProps<"/new">, "searchParams">) {
  const { q } = await searchParams;
  return <NewResearchForm initialQuestion={typeof q === "string" ? q : ""} />;
}

export default function Page({ searchParams }: PageProps<"/new">) {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-6 py-14">
        <h1 className="mb-2 text-3xl font-semibold tracking-tight text-foreground">New research</h1>
        <p className="mb-8 text-muted-foreground">
          Ask one question. The agents ask what you mean, show you their plan, then research, check and write while you watch.
        </p>
        <Suspense fallback={<div className="h-80 rounded-2xl border border-hairline bg-panel" />}>
          <Form searchParams={searchParams} />
        </Suspense>
      </main>
    </>
  );
}
