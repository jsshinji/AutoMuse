import type { ScenarioSummary, SourceInfo } from "./types";

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const json = await response.json();
      detail = typeof json.detail === "string" ? json.detail : detail;
    } catch {
      // keep the status text
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export async function listScenarios(): Promise<ScenarioSummary[]> {
  const response = await fetch("/ui/scenarios");
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as ScenarioSummary[];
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
