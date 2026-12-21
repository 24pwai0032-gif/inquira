"use client";

// A citation marker in the report: superscript reference numbers. Hover, focus or tap opens a
// card with the source; markers backed only by weak claims get a "weak support" badge with the
// Fact-Checker's notes.

import { ExternalLink } from "lucide-react";
import { HoverCard } from "radix-ui";
import { useState } from "react";

import { plainText } from "@/lib/format";
import { domainOf } from "@/lib/run-state";
import type { SourceOut } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface CiteInfo {
  number: number;
  source: SourceOut | null;
}

export function Cite({ items, weakNotes }: { items: CiteInfo[]; weakNotes: string[] | null }) {
  const [open, setOpen] = useState(false);
  const label = items.map((i) => i.number).join(", ");
  const first = items[0];

  return (
    <HoverCard.Root open={open} onOpenChange={setOpen} openDelay={120} closeDelay={120}>
      <HoverCard.Trigger asChild>
        <a
          href={`#ref-${first?.source?.id ?? ""}`}
          onClick={(e) => {
            e.preventDefault();
            setOpen((o) => !o);
          }}
          className="cite ml-0.5 align-super text-[0.7em] leading-none font-medium text-lamp no-underline hover:underline"
          aria-label={`Sources ${label}`}
        >
          [{label}]
        </a>
      </HoverCard.Trigger>
      {weakNotes && (
        <span
          className="ml-1 inline-block translate-y-[-1px] rounded-sm border border-warn/40 bg-warn/10 px-1 align-middle text-[10px] font-medium tracking-wide text-warn uppercase"
          title={weakNotes.join(" ")}
        >
          weak support
        </span>
      )}
      <HoverCard.Portal>
        <HoverCard.Content
          side="top"
          align="start"
          sideOffset={6}
          collisionPadding={12}
          className="paper z-50 flex max-h-[min(26rem,var(--radix-hover-card-content-available-height))] w-[22rem] max-w-[calc(100vw-2rem)] flex-col rounded-xl border border-hairline bg-popover text-left shadow-lg"
        >
          {/* several sources: a short scrolling list; one source: its excerpt too */}
          <ul className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-3">
            {items.map(({ number, source }) =>
              source ? (
                <li key={source.id}>
                  <p className="text-[11px] text-subtle">
                    [{number}] {source.publisher || domainOf(source.url)}
                    {source.year ? ` · ${source.year}` : ""} · {source.kind === "paper" ? "paper" : "web"}
                  </p>
                  <p className="mt-0.5 line-clamp-3 text-[14px] leading-snug font-medium [overflow-wrap:anywhere] text-foreground">
                    {plainText(source.title)}
                  </p>
                  {source.snippet && (
                    <p className={cn("mt-1 text-[12.5px] leading-relaxed [overflow-wrap:anywhere] text-muted-foreground", items.length > 1 ? "line-clamp-2" : "line-clamp-4")}>
                      {excerpt(source.snippet)}
                    </p>
                  )}
                  <a
                    href={source.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1.5 inline-flex items-center gap-1 text-[12.5px] font-medium text-lamp hover:underline"
                  >
                    Open source <ExternalLink className="size-3" aria-hidden />
                  </a>
                </li>
              ) : null,
            )}
          </ul>
          {weakNotes && (
            <p className="m-3 mt-0 rounded-md bg-warn/10 p-2 text-[12px] leading-snug text-warn">
              Weak support: {weakNotes.join(" ")}
            </p>
          )}
        </HoverCard.Content>
      </HoverCard.Portal>
    </HoverCard.Root>
  );
}

/** Page excerpts are Markdown-ish ("# 1 Introduction", "**bold**"): show plain sentences. */
function excerpt(snippet: string): string {
  return plainText(snippet)
    .replace(/(^|\s)#{1,6}\s+/g, "$1")
    .replace(/\*\*|__/g, "")
    .trim();
}
