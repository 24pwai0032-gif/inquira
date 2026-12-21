"use client";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="grid flex-1 place-items-center px-6 text-center">
      <div>
        <p className="text-xl font-semibold text-foreground">Something went wrong on this page.</p>
        <p className="mt-1 text-muted-foreground">Try again. If it keeps happening, check that the backend is running.</p>
        <button onClick={reset} className="mt-5 rounded-lg bg-lamp px-4 py-2 text-sm font-medium text-primary-foreground">
          Try again
        </button>
      </div>
    </main>
  );
}
