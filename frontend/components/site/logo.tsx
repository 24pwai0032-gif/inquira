import Link from "next/link";

import { cn } from "@/lib/utils";

/** The wordmark: a small lamp-coloured mark and the name. */
export function Logo({ className, href = "/" }: { className?: string; href?: string }) {
  return (
    <Link href={href} className={cn("inline-flex items-center gap-2 font-semibold tracking-tight text-foreground", className)}>
      <svg viewBox="0 0 20 20" className="size-5" aria-hidden>
        <circle cx="10" cy="10" r="8.5" fill="none" stroke="var(--lamp)" strokeWidth="1.5" />
        <circle cx="10" cy="10" r="3" fill="var(--lamp)" />
        <path d="M10 1.5v3M10 15.5v3M1.5 10h3M15.5 10h3" stroke="var(--lamp)" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
      Inquira
    </Link>
  );
}
