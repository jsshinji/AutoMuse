// Mirrors UI/server/src/tan_ui/events.py and state.py. See UI/docs/02-architecture.md §3.

export type EventType =
  | "state.sync"
  | "clock.tick"
  | "tension.snapshot"
  | "decision.created"
  | "playback.state"
  | "intervention.updated"
  | "intervention.transition"
  | "feedback.sent"
  | "system.health"
  | "source.changed"
  | "demo.stage";

export type Stage = "idle" | "sensing" | "deciding" | "recommending" | "playing" | "verifying" | "done";

export interface SourceInfo {
  mode: "live" | "replay";
  scenario: string | null;
  title: string | null;
  origin: "recorded" | "composed" | null;
  speed: number | null;
  paused: boolean;
}

export interface Envelope<T = Record<string, unknown>> {
  type: EventType;
  ts: string;
  source: SourceInfo;
  data: T;
}

export interface TensionSnapshot {
  measurement_status: string | null;
  au_level?: number | null;
  rri_level?: number | null;
  rri_value?: number | null;
  fusion_level?: number | null;
  confidence?: number | null;
  age_sec?: number | null;
  reasons?: string[];
  error?: string;
}

export interface Recommendation {
  track_id: string;
  title: string;
  artist: string;
  album?: string | null;
  image_url?: string | null;
  why: string;
}

export interface MusicStrategy {
  tempo_bpm_range: [number, number];
  energy_level: string;
  valence: string;
  genre_bias?: string[];
  avoid?: string[];
}

export interface Decision {
  context_id: string;
  event_type?: string;
  target_effect: "calm_down" | "refresh_up" | null;
  reason?: string[];
  confidence?: number;
  music_strategy?: MusicStrategy;
  rule_hits?: string[];
  recommendations: Recommendation[];
  playback_track_id?: string | null;
  degraded?: boolean;
  // True when only the trimmed /player/latest-recommendations view was available.
  partial?: boolean;
}

export interface Playback {
  track_id: string;
  title: string;
  artist: string;
  image_url?: string | null;
  is_playing: boolean;
  position_ms: number;
  duration_ms: number;
}

export interface Intervention {
  enabled: boolean;
  active: boolean;
  shadow?: boolean;
  intervention_id?: string;
  state?: string;
  target_effect?: string | null;
  target_low?: number | null;
  target_high?: number | null;
  attempt_no?: number;
  max_attempts?: number;
  baseline_fusion_mean?: number | null;
  current_fusion_mean?: number | null;
  current_distance?: number | null;
  started_at_utc?: string;
  deadline_at_utc?: string;
  end_reason?: string | null;
}

export interface Transition {
  intervention_id?: string;
  event_type?: string;
  from_state?: string;
  to_state?: string;
  reason?: string;
  suggested_action?: string;
  evaluation_result?: string | null;
  attempt_no?: number;
  occurred_at_utc?: string;
}

export interface ServiceHealth {
  status: "ok" | "degraded" | "off" | "down";
  detail: string | null;
}

export interface FusionPoint {
  ts: string;
  level: number;
}

export interface UiState {
  source: SourceInfo;
  clock_ts: string | null;
  tension: TensionSnapshot | null;
  fusion_history: FusionPoint[];
  decision: Decision | null;
  playback: Playback | null;
  intervention: Intervention | null;
  transitions: Transition[];
  feedback: Record<string, unknown>[];
  health: { services: Record<string, ServiceHealth> } | null;
  stage: Stage;
  caption: string | null;
}

export interface ScenarioSummary {
  id: string;
  title: string | null;
  origin: string | null;
  duration_ms: number | null;
  default_speed: number | null;
  file: string;
  error: string | null;
}
