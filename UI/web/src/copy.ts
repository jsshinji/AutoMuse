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

// mimamori's decision reasons (rule_engine.py, decision_service.py) in viewer wording.
// Reasons not listed are internal and not shown (03-screens §3: no internal IDs).
export const REASON_LABEL: Record<string, string> = {
  "stress or anxiety elevated": "ストレス・不安が高まっています",
  "fatigue or continuous driving elevated": "疲労、または長時間の運転が続いています",
  "default to calm profile": "大きな変化はないため、落ち着いた選曲にします",
  "unsafe_scene detected: force recommend_only": "運転に集中したい場面のため、自動では再生しません",
  "remote recommender error: degraded": "推薦サービスに接続できず、簡易な選曲にしています",
  "remote recommender timeout: degraded": "推薦サービスの応答がなく、簡易な選曲にしています",
};

export function reasonLabels(reasons: string[] | undefined): string[] {
  return (reasons ?? []).map((r) => REASON_LABEL[r]).filter((r): r is string => !!r);
}

// What set the decision off. Only preset triggers carry it.
export const EVENT_LABEL: Record<string, string> = {
  stress_high: "ストレスの高まり",
  fatigue_high: "疲労",
  continuous_drive_long: "長時間の運転",
  unsafe_scene: "注意が必要な走行シーン",
  manual_request: "手動のリクエスト",
};

// mimamori goal.py EvaluationResult.
export const EVALUATION_LABEL: Record<string, string> = {
  achieved: "目標の範囲に入りました",
  improving: "目標に近づいています",
  plateau: "変化が小さいため、曲を切り替えます",
  worsening: "目標から離れています",
  unknown: "計測が足りず、判定を保留しています",
};

// How an intervention ended (state_machine.py terminal states).
export const END_LABEL: Record<string, string> = {
  completed: "目標達成",
  cancelled: "中止しました",
  abandoned: "時間内に目標に届きませんでした",
  handoff: "運転者の操作に切り替わりました",
  failed: "うまく実行できませんでした",
};

// Caption line in live mode, where no scenario marker provides one.
export const LIVE_CAPTION: Record<string, string> = {
  idle: "センサーの準備ができるのを待っています",
  sensing: "表情と心拍から、いまの緊張度を推定しています",
  deciding: "状態に合わせて、音楽で目指す方向を決めています",
  recommending: "目指す方向に合う曲を選んでいます",
  playing: "音楽を流しながら、緊張度の変化を見ています",
  verifying: "目標の範囲に入りました。保てるかを確かめています",
  done: "目標の状態に近づきました",
};

// The recommender's per-track "why" is engineering English from a closed set:
// one retrieval phrase (retrieval.py) and at most one personalisation suffix
// after "; " (reranker.py _explain). Viewers get these instead (ADR 0005).
const WHY_BASE: Record<string, string> = {
  "lyrics semantic match": "歌詞の内容が、目指す状態に合う曲",
  "audio semantic match": "音の雰囲気が、目指す状態に合う曲",
  "weighted lyrics/audio semantic fusion": "歌詞と音の雰囲気の両方が、目指す状態に合う曲",
};
const WHY_SUFFIX: Record<string, string> = {
  "this one measurably helped you before": "以前この曲で効果が見られました",
  "similar tracks helped you before": "似た曲で以前効果が見られました",
  "you've liked this track before": "以前も好まれた曲です",
  "you like this artist": "よく聴くアーティストの曲です",
};
const HAS_JAPANESE = /[\u3040-\u30ff\u4e00-\u9fff]/;

/** Viewer text for a recommendation's why, or null when it is not for viewers. */
export function whyLabel(why: string | null | undefined): string | null {
  if (!why) return null;
  const [base, ...rest] = why.split("; ");
  const head = WHY_BASE[base];
  if (head) {
    const tail = rest.map((part) => WHY_SUFFIX[part]).filter((part): part is string => !!part);
    return [head, ...tail].join("。");
  }
  // Already written for people (scenario files, future Japanese texts): keep it.
  // Unknown engineering English is internal (03-screens §3) and stays hidden.
  return HAS_JAPANESE.test(why) ? why : null;
}

// Explainer, under the caption, while the attract loop runs (03-screens §5; wording TBD).
export const ATTRACT_NOTE = "デモ映像です。運転席に座ると、あなたの状態で動きます。";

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
