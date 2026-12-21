// One Zustand store per run view (live or replay). The state logic is the pure reducer in
// lib/run-state.ts; this only holds it and lets components subscribe to slices.

import { createStore, type StoreApi } from "zustand/vanilla";

import { applyEvent, initialRunState, type RunState, withPending } from "./run-state";
import type { Pending, RunEvent } from "./types";

export interface RunStore extends RunState {
  apply: (seq: number, event: RunEvent) => void;
  setPending: (pending: Pending | null) => void;
  reset: () => void;
}

export function createRunStore(runId: string): StoreApi<RunStore> {
  return createStore<RunStore>()((set) => ({
    ...initialRunState(runId),
    apply: (seq, event) => set((s) => applyEvent(s, seq, event, Date.now())),
    setPending: (pending) => set((s) => withPending(s, pending)),
    reset: () => set(initialRunState(runId)),
  }));
}
