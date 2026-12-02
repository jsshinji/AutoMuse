// On-screen wording (Japanese) and visual mappings. Source of truth:
// UI/docs/03-screens.md §1.2–1.3, §2. Wording is provisional (requirements Q-5).

import type { Stage } from "./types";

export const LEVEL_LABEL: Record<number, string> = {
  1: "とても落ち着いています",
  2: "落ち着いています",
  3: "普段どおりです",
  4: "少し緊張しています",
  5: "緊張が高まっています",
};

// Pulse period per level. It encodes the level only; it is not a heartbeat.
export const LEVEL_PULSE_SEC: Record<number, number> = { 1: 6.0, 2: 5.0, 3: 4.0, 4: 3.0, 5: 2.4 };

export const STATUS_LABEL: Record<string, string> = {
  not_started: "センシングを準備しています",
  waiting: "センシングを準備しています",
  degraded: "一部のセンサーで計測しています",
  stale: "センサーの更新を待っています",
  stopped: "センシングは停止中です",
  unreachable: "センサーに接続できません",
};

export const MODE: Record<string, { name: string; sub: string }> = {
  calm_down: { name: "リラックス", sub: "気持ちを落ち着ける音楽を選んでいます" },
  refresh_up: { name: "リフレッシュ", sub: "気分を切り替える音楽を選んでいます" },
};

// Mimamori's default target bands, shown as a reference when no intervention is active.
export const REFERENCE_BAND: Record<string, [number, number]> = {
  calm_down: [1.0, 2.0],
  refresh_up: [2.5, 3.5],
};

export const INTERVENTION_LINE: Record<string, string> = {
  selecting: "音楽を選んでいます",
  playing: "様子を見ています",
  evaluating: "様子を見ています",
  verifying: "効果を確かめています",
  suspended: "一時停止しています",
};

// The five-step story; "deciding" sits between sensing and recommending.
export const STORY: { key: Stage; label: string; en: string }[] = [
  { key: "sensing", label: "感知", en: "Sense" },
  { key: "deciding", label: "判断", en: "Decide" },
  { key: "recommending", label: "推薦", en: "Recommend" },
  { key: "playing", label: "再生", en: "Play" },
  { key: "verifying", label: "検証", en: "Verify" },
];

export const STAGE_ORDER: Stage[] = ["idle", "sensing", "deciding", "recommending", "playing", "verifying", "done"];

export const ENERGY: Record<string, string> = { low: "低め", medium: "中くらい", high: "高め" };
export const VALENCE: Record<string, string> = { positive: "明るい", neutral: "中立", negative: "落ち着いた" };

export const SERVICE_LABEL: Record<string, string> = {
  tension: "TAN_tension（状態推定）",
  mimamori: "mimamori（制御）",
  recommender: "recommender（推薦）",
  observation: "再生観測ループ",
  intervention: "継続介入ループ",
  spotify: "Spotify ログイン",
  player: "車載画面のプレーヤー",
};

export const HEALTH_LABEL: Record<string, string> = {
  ok: "正常",
  degraded: "一部制限",
  off: "オフ",
  down: "接続不可",
};

export function formatMs(ms: number): string {
  const total = Math.max(0, Math.round(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}
