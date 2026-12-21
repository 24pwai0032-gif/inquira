import { Button } from "@/components/ui/button";

// Phase 0 placeholder. The real landing page (replay preview, example
// questions) is built in Phase 4, see docs/09-frontend-ui.md.
export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 px-6 text-center">
      <h1 className="text-4xl font-semibold tracking-tight">Inquira</h1>
      <p className="max-w-md text-muted-foreground">
        Research reports you can actually cite. The app is being set up.
      </p>
      <Button disabled>Start researching</Button>
    </main>
  );
}
