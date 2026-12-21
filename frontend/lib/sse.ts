"use client";

// useRunStream: one EventSource per run view. Named SSE events go into the run's store. The
// browser reconnects on its own and sends Last-Event-ID, so nothing is lost or repeated (the
// server sends stored events after that id; the reducer also skips seen ids). The stream is
// closed by us after run_done or run_error, otherwise the browser would reconnect forever.

import { useEffect, useState } from "react";
import type { StoreApi } from "zustand/vanilla";

import { streamUrl } from "./api";
import type { RunStore } from "./store";
import { EVENT_TYPES, type RunEvent } from "./types";

export type StreamStatus = "connecting" | "open" | "reconnecting" | "closed";

export function useRunStream(
  store: StoreApi<RunStore>,
  runId: string | null,
  options: {
    replay?: { speed: number; maxGap?: number };
    onEnd?: () => void;
    enabled?: boolean;
    /** Change it to open the stream again from the start (replay "Play again"). */
    restartKey?: number;
  } = {},
): StreamStatus {
  const [status, setStatus] = useState<StreamStatus>("connecting");
  const { replay, onEnd, enabled = true, restartKey = 0 } = options;
  const speed = replay?.speed;
  const maxGap = replay?.maxGap;

  useEffect(() => {
    if (!runId || !enabled) return;
    const url = streamUrl(runId, speed === undefined ? undefined : { speed, maxGap });
    const source = new EventSource(url);
    let ended = false;
    const handle = (message: MessageEvent<string>) => {
      const seq = Number(message.lastEventId);
      let event: RunEvent;
      try {
        event = JSON.parse(message.data) as RunEvent;
      } catch {
        return;
      }
      store.getState().apply(Number.isFinite(seq) ? seq : store.getState().lastSeq + 1, event);
      if (event.type === "run_done" || event.type === "run_error") {
        ended = true;
        source.close();
        setStatus("closed");
        onEnd?.();
      }
    };
    for (const type of EVENT_TYPES) source.addEventListener(type, handle as EventListener);
    source.onopen = () => setStatus("open");
    source.onerror = () => {
      if (ended) return;
      setStatus(source.readyState === EventSource.CLOSED ? "closed" : "reconnecting");
    };
    return () => {
      ended = true;
      source.close();
    };
    // onEnd is read when the stream ends; re-opening the stream for a new callback is not wanted.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store, runId, speed, maxGap, enabled, restartKey]);

  return status;
}
