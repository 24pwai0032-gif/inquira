"use client";

// "How this report was made": the agent timeline, rebuilt from the run's stored events with the
// same reducer as the live view. Loaded only when opened.

import { ChevronDown, Play, Repeat2 } from "lucide-react";
import Link from "next/link";
import { Collapsible } from "radix-ui";
import { useMemo, useState } from "react";
import { useStore } from "zustand";

import { AGENTS } from "@/lib/agents";
import { useRunStream } from "@/lib/sse";
import { createRunStore } from "@/lib/store";

export function HowMade({ runId }: { runId: string }) {
  const [open, setOpen] = useState(false);
  const store = useMemo(() => createRunStore(runId), [runId]);
  const s = useStore(store);
  useRunStream(store, runId, { enabled: open });
  const ran = AGENTS.filter((a) => s.nodes[a.id].runs > 0);

  return (
    <Collapsible.Root open={open} onOpenChange={setOpen} className="rounded-2xl border border-hairline bg-panel">
      <Collapsible.Trigger className="flex w-full items-center justify-between px-5 py-4 text-left">
        <span>
          <span className="block font-serif text-xl text-foreground">How this report was made</span>
          <span className="text-[13px] text-muted-foreground">Every agent that worked on it, in order, with its cost</span>
        </span>
        <ChevronDown className={`size-5 text-subtle transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </Collapsible.Trigger>
      <Collapsible.Content className="border-t border-hairline px-5 py-4">
        {s.lastSeq === 0 ? (
          <p className="text-sm text-subtle">Loading the run’s events…</p>
        ) : (
          <>
            <ol className="space-y-1.5">
              {ran.map((a) => {
                const n = s.nodes[a.id];
                return (
                  <li key={a.id} className="grid grid-cols-[1.5rem_10rem_1fr_auto] items-center gap-3 text-[13.5px]">
                    <a.icon className="size-4" style={{ color: a.color }} aria-hidden />
                    <span className="font-medium text-foreground">
                      {a.name}
                      {n.runs > 1 ? <span className="ml-1 text-subtle">×{n.runs}</span> : null}
                    </span>
                    <span className="truncate text-muted-foreground">{n.lastMessage ?? a.role}</span>
                    <span className="font-mono text-[12px] text-subtle tabular-nums">
                      {n.calls} call{n.calls === 1 ? "" : "s"} · {n.tokens.toLocaleString()} tokens
                    </span>
                  </li>
                );
              })}
            </ol>
            {s.loops.length > 0 && (
              <ul className="mt-3 space-y-1 border-t border-hairline pt-3 text-[13px] text-muted-foreground">
                {s.feed
                  .filter((l) => l.kind === "loop")
                  .map((l) => (
                    <li key={l.seq} className="flex gap-2">
                      <Repeat2 className="mt-0.5 size-3.5 shrink-0 text-lamp" aria-hidden />
                      {l.text}
                    </li>
                  ))}
              </ul>
            )}
            <Link href={`/run/${runId}?replay=1`} className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-medium text-lamp hover:underline">
              <Play className="size-3.5" aria-hidden /> Watch the agents work (replay)
            </Link>
          </>
        )}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}
