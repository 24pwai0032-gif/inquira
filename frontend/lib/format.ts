export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return s >= 60 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s` : `${s}s`;
}

export function compactNumber(n: number): string {
  return n >= 1000 ? `${(n / 1000).toFixed(n >= 10_000 ? 0 : 1)}k` : String(n);
}

/** Web page titles sometimes carry HTML ("Gaps<sup>1</sup>"): show the text only. */
export function plainText(text: string): string {
  return text.replace(/<\/?[a-zA-Z][^<>]*>/g, "").replace(/\s+/g, " ").trim() || text;
}

/** Long agent messages end in " [truncated]" in the event log: an ellipsis reads better. */
export function untruncate(text: string): string {
  return text.replace(/\s*\[truncated\]$/, "…");
}
