import { useEffect, useReducer, useState } from "react";

import { initialState, reduce } from "./state";
import type { Envelope, UiState } from "./types";

export type Connection = "connecting" | "open" | "reconnecting";

/** Subscribes to the server's event stream. EventSource reconnects by itself,
 *  and every (re)connect starts with a state.sync, so nothing needs replaying. */
export function useUiEvents(): { state: UiState; connection: Connection } {
  const [state, dispatch] = useReducer(reduce, initialState);
  const [connection, setConnection] = useState<Connection>("connecting");

  useEffect(() => {
    const source = new EventSource("/ui/events");
    source.onopen = () => setConnection("open");
    source.onerror = () => setConnection("reconnecting");
    source.onmessage = (message) => {
      try {
        dispatch(JSON.parse(message.data) as Envelope);
      } catch {
        // A malformed event must not take the screen down.
      }
    };
    return () => source.close();
  }, []);

  return { state, connection };
}

/** The clock the screens count against: wall time when live, the scenario's own
 *  timeline when replaying (deadlines inside recorded data are on that timeline). */
export function useClockMs(state: UiState): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (state.source.mode !== "live") return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [state.source.mode]);
  if (state.source.mode === "replay" && state.clock_ts) return Date.parse(state.clock_ts);
  return now;
}
