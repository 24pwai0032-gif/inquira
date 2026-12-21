import { Suspense } from "react";

import { RunView } from "@/components/run/run-view";

export const metadata = { title: "Live run" };

async function Run({ params, searchParams }: Pick<PageProps<"/run/[id]">, "params" | "searchParams">) {
  const { id } = await params;
  const query = await searchParams;
  const replay = query.replay === "1" || query.replay === "true";
  const speed = Number(query.speed);
  return <RunView runId={id} replaySpeed={replay ? (Number.isFinite(speed) && speed > 0 ? Math.min(speed, 20) : 2) : undefined} />;
}

export default function Page({ params, searchParams }: PageProps<"/run/[id]">) {
  return (
    <Suspense fallback={<main className="grid flex-1 place-items-center text-sm text-subtle">Opening the run…</main>}>
      <Run params={params} searchParams={searchParams} />
    </Suspense>
  );
}
