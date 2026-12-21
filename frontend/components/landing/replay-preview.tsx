"use client";

// The landing page's looping preview: the latest stored run replayed on the agent graph, muted
// and fast. No API calls (replay stream); if nothing is stored yet the graph just sits idle.

import { useEffect, useMemo, useState } from "react";
import { useStore } from "zustand";

import { AgentGraph } from "@/components/run/agent-graph";
import { api } from "@/lib/api";
import { useRunStream } from "@/lib/sse";
import { createRunStore } from "@/lib/store";

const PAUSE_BETWEEN_LOOPS_MS = 4000;

export function ReplayPreview() {
  const [runId, setRunId] = useState<string | null>(null);
  const [loop, setLoop] = useState(0);
  const store = useMemo(() => createRunStore(runId ?? "preview"), [runId]);
  const s = useStore(store);

  useEffect(() => {
    api
      .reports()
      .then((reports) => setRunId(reports[0]?.run_id ?? null))
      .catch(() => setRunId(null));
  }, []);

  useRunStream(store, runId, {
    replay: { speed: 4, maxGap: 0.6 },
    restartKey: loop,
    onEnd: () =>
      setTimeout(() => {
        store.getState().reset();
        setLoop((n) => n + 1);
      }, PAUSE_BETWEEN_LOOPS_MS),
  });

  return (
    <div className="relative" aria-hidden>
      <div className="h-[min(30rem,62vh)] w-full">
        <AgentGraph nodes={s.nodes} loops={s.loops} compact />
      </div>
      {s.question && (
        <p className="mx-auto mt-2 max-w-md truncate text-center text-[12px] text-subtle">Replaying: {s.question}</p>
      )}
    </div>
  );
}
