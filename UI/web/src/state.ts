// Folds events into UiState with the same rules as UI/server/src/tan_ui/state.py.

import type { Envelope, FusionPoint, Intervention, UiState } from "./types";

const PLOTTABLE = new Set(["valid", "degraded"]);
const CLOCKLESS = new Set(["system.health", "source.changed", "state.sync", "demo.control"]);
const HISTORY_MS = 20 * 60 * 1000;

export const initialState: UiState = {
  source: { mode: "live", scenario: null, title: null, origin: null, speed: null, paused: false, attract: false },
  clock_ts: null,
  tension: null,
  fusion_history: [],
  decision: null,
  playback: null,
  intervention: null,
  transitions: [],
  feedback: [],
  health: null,
  stage: "idle",
  caption: null,
  control: null,
};

export function reduce(state: UiState, env: Envelope): UiState {
  if (env.type === "state.sync") {
    return { ...initialState, ...(env.data as unknown as UiState) };
  }

  let next: UiState = { ...state };
  if (!CLOCKLESS.has(env.type) && (!next.clock_ts || Date.parse(env.ts) >= Date.parse(next.clock_ts))) {
    next.clock_ts = env.ts;
  }
  const data = env.data as Record<string, unknown>;

  switch (env.type) {
    case "tension.snapshot": {
      next.tension = data as unknown as UiState["tension"];
      const level = data.fusion_level;
      let history: FusionPoint[] = next.fusion_history;
      if (typeof level === "number" && PLOTTABLE.has(String(data.measurement_status))) {
        history = [...history, { ts: env.ts, level }];
      }
      const horizon = Date.parse(next.clock_ts ?? env.ts) - HISTORY_MS;
      next.fusion_history = history.filter((p) => Date.parse(p.ts) >= horizon);
      break;
    }
    case "decision.created":
      next.decision = data as unknown as UiState["decision"];
      break;
    case "playback.state":
      next.playback = data as unknown as UiState["playback"];
      break;
    case "intervention.updated": {
      const incoming = data as unknown as Intervention;
      const previousId = next.intervention?.intervention_id;
      if (incoming.intervention_id && incoming.intervention_id !== previousId) {
        next.transitions = [];
      }
      next.intervention = incoming;
      break;
    }
    case "intervention.transition":
      next.transitions = [...next.transitions, data];
      break;
    case "feedback.sent":
      next.feedback = [...next.feedback, data as unknown as UiState["feedback"][number]].slice(-20);
      break;
    case "system.health":
      next.health = data as unknown as UiState["health"];
      break;
    case "demo.control":
      next.control = data as unknown as UiState["control"];
      break;
    case "demo.stage":
      next.stage = (data.stage as UiState["stage"]) ?? next.stage;
      next.caption = (data.caption as string | null) ?? null;
      break;
    case "source.changed":
      if (data.reset) {
        next = { ...initialState, health: next.health, control: next.control };
      }
      next.source = data.source as UiState["source"];
      break;
    default:
      break;
  }
  return next;
}
