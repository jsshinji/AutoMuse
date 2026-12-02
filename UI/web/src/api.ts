import type { DemoControl, ScenarioSummary, SourceInfo, UiConfig } from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: unknown,
  ) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
  }
}

async function request<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let detail: unknown = `HTTP ${response.status}`;
    try {
      const json = await response.json();
      detail = json.detail ?? detail;
    } catch {
      // keep the status text
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

const get = <T>(path: string) => request<T>("GET", path);
const post = <T>(path: string, body: unknown = {}) => request<T>("POST", path, body);

export function getConfig(): Promise<UiConfig> {
  return get("/ui/config");
}

export function listScenarios(): Promise<ScenarioSummary[]> {
  return get("/ui/scenarios");
}

export function switchToLive(): Promise<{ source: SourceInfo }> {
  return post("/ui/actions/source", { mode: "live" });
}

export function switchToReplay(scenario: string, speed: number, loop: boolean): Promise<{ source: SourceInfo }> {
  return post("/ui/actions/source", { mode: "replay", scenario, speed, loop });
}

export function replayCommand(
  command: "pause" | "resume" | "restart" | "speed",
  speed?: number,
): Promise<{ source: SourceInfo }> {
  return post("/ui/actions/replay", { command, speed });
}

export interface TriggerResult {
  context_id: string;
  target_effect: string | null;
  autoplay: boolean;
  recommendations: number;
  player_connected: boolean;
}

export function triggerPreset(preset: string): Promise<TriggerResult> {
  return post("/ui/actions/trigger", { preset });
}

export function resetPlayback(): Promise<{ paused: boolean }> {
  return post("/ui/actions/reset");
}

export function setAttract(body: { enabled?: boolean; auto_exit?: boolean; start?: boolean }): Promise<DemoControl> {
  return post("/ui/actions/attract", body);
}

export function recording(action: "start" | "stop"): Promise<DemoControl["recording"] & { saved?: string | null }> {
  return post("/ui/actions/recording", { action });
}

// --- the cockpit's player -------------------------------------------------------

export interface PlayerToken {
  access_token: string;
  expires_in: number | null;
  source: string | null;
}

export function getPlayerToken(): Promise<PlayerToken> {
  return get("/ui/player/token");
}

export function playerCommand(command: "play" | "pause" | "next" | "previous", trackId?: string): Promise<unknown> {
  return post("/ui/player/command", { command, track_id: trackId });
}

export interface PlaybackReport {
  device_id: string | null;
  ready: boolean;
  track_id?: string;
  title?: string;
  artist?: string;
  image_url?: string | null;
  is_playing?: boolean;
  position_ms?: number;
  duration_ms?: number;
}

export function reportPlayback(report: PlaybackReport): Promise<unknown> {
  return post("/ui/playback-state", report);
}

export interface FeedbackResult {
  result: string;
  observe_at_sec: number;
  next?: string;
}

export function sendFeedback(kind: "accept" | "skip", positionMs?: number, isPlaying?: boolean): Promise<FeedbackResult> {
  return post("/ui/feedback", { kind, position_ms: positionMs, is_playing: isPlaying });
}
