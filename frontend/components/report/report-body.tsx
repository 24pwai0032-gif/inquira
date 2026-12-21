// The report's text: Markdown with [S#] markers turned into numbered citations (server
// component; the citation card itself is a client component).

import Markdown, { type Components, defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { ClaimOut, Reference, SourceOut } from "@/lib/types";

import { Cite, type CiteInfo } from "./citation";

const MARKER = /\[(S\d+(?:\s*,\s*S\d+)*)\]/g;

export interface CitationIndex {
  numbers: Map<string, number>;
  sources: Map<string, SourceOut>;
  /** Fact-Checker notes for sources that back only weak claims. */
  weakOnly: Map<string, string[]>;
}

export function citationIndex(references: Reference[], sources: SourceOut[], claims: ClaimOut[]): CitationIndex {
  const numbers = new Map(references.map((r, i) => [r.id, i + 1]));
  const byId = new Map(sources.map((s) => [s.id, s]));
  const supported = new Set<string>();
  const weak = new Map<string, string[]>();
  for (const c of claims) {
    for (const id of c.source_ids) {
      if (c.status === "supported") supported.add(id);
      if (c.status === "weak") weak.set(id, [...(weak.get(id) ?? []), c.note].filter(Boolean));
    }
  }
  const weakOnly = new Map([...weak].filter(([id]) => !supported.has(id)));
  return { numbers, sources: byId, weakOnly };
}

/** "[S3, S1]" becomes a link the Markdown renderer hands to <Cite>. */
export function linkMarkers(markdown: string, index: CitationIndex): string {
  // the superscript sits right after the word it supports, so the space before a marker goes
  return markdown.replace(new RegExp(`[ \\t]*${MARKER.source}`, "g"), (match: string, ids: string) => {
    const list = ids.split(",").map((s) => s.trim());
    const nums = list.map((id) => index.numbers.get(id) ?? "?").join(", ");
    return `[${nums}](cite:${list.join(",")})`;
  });
}

function components(index: CitationIndex): Components {
  return {
    a({ href, children }) {
      if (href?.startsWith("cite:")) {
        const ids = href.slice(5).split(",");
        const items: CiteInfo[] = ids.map((id) => ({ number: index.numbers.get(id) ?? 0, source: index.sources.get(id) ?? null }));
        const notes = ids.every((id) => index.weakOnly.has(id)) ? [...new Set(ids.flatMap((id) => index.weakOnly.get(id) ?? []))] : null;
        return <Cite items={items} weakNotes={notes && notes.length ? notes : notes ? ["Only weakly supported by its sources."] : null} />;
      }
      return (
        <a href={href} target="_blank" rel="noreferrer" className="text-lamp underline underline-offset-2">
          {children}
        </a>
      );
    },
  };
}

export function ReportMarkdown({ markdown, index }: { markdown: string; index: CitationIndex }) {
  return (
    <div className="report-prose">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={components(index)}
        urlTransform={(url) => (url.startsWith("cite:") ? url : defaultUrlTransform(url))}
      >
        {linkMarkers(markdown, index)}
      </Markdown>
    </div>
  );
}
