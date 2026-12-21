import Link from "next/link";

import { Logo } from "./logo";

export function SiteHeader() {
  return (
    <header className="border-b border-hairline">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
        <Logo />
        <nav className="flex items-center gap-1 text-sm">
          <Link href="/library" className="rounded-md px-3 py-1.5 text-muted-foreground hover:bg-raised hover:text-foreground">
            Library
          </Link>
          <Link href="/new" className="rounded-md bg-lamp px-3 py-1.5 font-medium text-primary-foreground hover:bg-lamp/85">
            New research
          </Link>
        </nav>
      </div>
    </header>
  );
}
