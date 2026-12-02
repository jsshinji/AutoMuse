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
  | "demo.stage"
  | "demo.control";

export type Stage = "idle" | "sensing" | "deciding" | "recommending" | "playing" | "verifying" | "done";

export interface SourceInfo {
  mode: "live" | "replay";
  scenario: string | null;
  title: string | null;
  origin: "recorded" | "composed" | null;
  speed: number | null;
  paused: boolean;
  /** The attract loop (03-screens §5). */
  attract?: boolean;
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
  playback_action?: "play" | "pause" | "switch" | "none" | null;
  autoplay?: boolean;
  degraded?: boolean;
  // Set when the operator triggered it from a preset.
  preset?: string | null;
  // M1 scenarios only: the trimmed /player/latest-recommendations view.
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
  feedback: FeedbackEntry[];
  health: { services: Record<string, ServiceHealth> } | null;
  stage: Stage;
  caption: string | null;
  control: DemoControl | null;
}

export interface DemoControl {
  attract: {
    enabled: boolean;
    running: boolean;
    auto_exit: boolean;
    idle_sec: number;
    error: string | null;
  };
  recording: {
    allowed: boolean;
    active: boolean;
    id: string | null;
    started_at: string | null;
    entries: number;
    max_sec: number;
    last_file: string | null;
  };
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

export interface FeedbackEntry {
  context_id: string;
  kind: "accept" | "skip" | "manual_change";
  source?: "manual" | "auto";
  track_id?: string | null;
  observe_at_sec?: number;
  result?: string;
}

export interface PresetInfo {
  id: string;
  label: string;
  description: string;
}

export interface UiConfig {
  driver_id: string;
  spotify_login_url: string;
  presets: PresetInfo[];
}
