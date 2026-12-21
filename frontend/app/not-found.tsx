import Link from "next/link";

import { SiteHeader } from "@/components/site/site-header";

export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main className="grid flex-1 place-items-center px-6 text-center">
        <div>
          <p className="text-2xl font-semibold text-foreground">This page doesn’t exist.</p>
          <Link href="/" className="mt-4 inline-block text-lamp underline underline-offset-2">
            Go to the start
          </Link>
        </div>
      </main>
    </>
  );
}
