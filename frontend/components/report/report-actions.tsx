"use client";

import { Check, Download, Link as LinkIcon } from "lucide-react";
import { useState } from "react";

import { exportUrl } from "@/lib/api";

export function ReportActions({ reportId }: { reportId: string }) {
  const [copied, setCopied] = useState(false);
  const linkClass =
    "inline-flex h-8 items-center gap-1.5 rounded-lg border border-hairline bg-panel px-2.5 text-[13px] text-foreground hover:bg-raised";
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {(["pdf", "docx", "md"] as const).map((f) => (
        <a key={f} href={exportUrl(reportId, f)} className={linkClass} download>
          <Download className="size-3.5" aria-hidden /> {f === "md" ? "Markdown" : f.toUpperCase()}
        </a>
      ))}
      <button
        className={linkClass}
        onClick={async () => {
          await navigator.clipboard.writeText(window.location.href);
          setCopied(true);
          setTimeout(() => setCopied(false), 1800);
        }}
      >
        {copied ? <Check className="size-3.5 text-ok" aria-hidden /> : <LinkIcon className="size-3.5" aria-hidden />}
        {copied ? "Copied" : "Copy link"}
      </button>
    </div>
  );
}
