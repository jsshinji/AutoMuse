import { useState } from "react";

import { ApiError, playerCommand, sendFeedback } from "../api";
import { INTERVENTION_LINE, LEVEL_LABEL, MODE, STATUS_LABEL, formatMs, whyLabel } from "../copy";
import { Orb } from "../components/Orb";
import type { UiState } from "../types";
import { useSpotifyPlayer, type SpotifyPlayer } from "../useSpotifyPlayer";

const ERROR_TEXT: Record<string, string> = {
  player_not_connected: "プレーヤーが接続されていません",
  "no track to play": "再生できる曲がありません",
  "no recommendations": "おすすめの曲がまだありません",
  "no decision to give feedback on": "まだ選曲されていません",
};

function errorText(error: unknown): string {
  if (error instanceof ApiError && typeof error.detail === "string") {
    return ERROR_TEXT[error.detail] ?? "操作できませんでした";
  }
  return "操作できませんでした";
}

/** Shown in place of the controls until the browser is a Spotify device. */
function PlayerBanner({ player }: { player: SpotifyPlayer }) {
  if (player.status === "ready") return null;
  if (player.status === "connecting") return <p className="player-banner">プレーヤーに接続しています…</p>;
  return (
    <div className="player-banner">
      <button type="button" className="primary" onClick={() => void player.enable()}>
        {player.status === "off" ? "タップして音楽を有効にする" : "もう一度接続する"}
      </button>
      {player.message && <small className="is-warn">{player.message}</small>}
    </div>
  );
}

const SWITCH_NOTICE_MS = 5_000;
const DONE_NOTICE_MS = 10_000;

/** One quiet line about the intervention (03-screens §2). Temporary notices are
 *  measured on the event clock, scaled so a 4x replay keeps them on screen 5 s. */
function interventionLine(state: UiState, clockMs: number): string | null {
  const iv = state.intervention;
  if (!iv?.intervention_id) return null;
  const speed = state.source.mode === "replay" ? state.source.speed ?? 1 : 1;
  const last = [...state.transitions].reverse().find((t) => t.occurred_at_utc);
  if (last?.occurred_at_utc) {
    const age = clockMs - Date.parse(last.occurred_at_utc);
    if (last.suggested_action === "switch_track" && age < SWITCH_NOTICE_MS * speed) return "別の曲を試します";
    if (last.to_state === "completed" && age < DONE_NOTICE_MS * speed) return "目標の状態に近づきました";
  }
  return INTERVENTION_LINE[iv.state ?? ""] ?? null;
}

export function Cockpit({ state, clockMs }: { state: UiState; clockMs: number }) {
  const live = state.source.mode === "live";
  const player = useSpotifyPlayer(live);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [thanks, setThanks] = useState<"accept" | "skip" | null>(null);
  const [sending, setSending] = useState<"accept" | "skip" | null>(null);
  const canControl = live && player.status === "ready" && !busy;
  const canFeedback = live && !!state.decision && !busy;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setNotice(null);
    try {
      await action();
    } catch (error) {
      setNotice(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  const togglePlay = () =>
    run(async () => {
      // Pause/resume in place; only start a track when nothing is loaded yet.
      if (!(await player.toggle())) await playerCommand("play");
    });

  const feedback = (kind: "accept" | "skip") =>
    run(async () => {
      setSending(kind);
      try {
        const position = await player.position();
        await sendFeedback(kind, position?.positionMs, position?.isPlaying);
      } finally {
        setSending(null);
      }
      setThanks(kind);
      window.setTimeout(() => setThanks(null), 1400);
    });

  const feedbackLabel = (kind: "accept" | "skip", label: string) =>
    sending === kind ? "送信中…" : thanks === kind ? "ありがとう" : label;

  const tension = state.tension;
  const status = tension?.measurement_status ?? "not_started";
  const measuring = status === "valid" || status === "degraded";
  const level = tension?.fusion_level;
  const effect = state.decision?.target_effect ?? null;
  const mode = effect ? MODE[effect] : null;
  const playback = state.playback;
  const recommendations = state.decision?.recommendations ?? [];
  const current = playback ? recommendations.find((r) => r.track_id === playback.track_id) : undefined;
  const upNext = recommendations.filter((r) => r.track_id !== playback?.track_id).slice(0, 4);
  const line = interventionLine(state, clockMs);
  const progress = playback && playback.duration_ms > 0 ? Math.min(1, playback.position_ms / playback.duration_ms) : 0;

  return (
    <main className={`cockpit ${effect ? `mode-${effect}` : ""}`}>
      <section className="panel state-panel" aria-labelledby="state-title">
        <p className="eyebrow">Current state</p>
        <Orb level={level} measuring={measuring} mode={effect} />
        <h2 id="state-title" className={`state-title ${status === "degraded" ? "is-dim" : ""}`}>
          {measuring && typeof level === "number" ? LEVEL_LABEL[Math.round(level)] : STATUS_LABEL[status] ?? "—"}
        </h2>
        {status === "degraded" && <p className="state-note">{STATUS_LABEL.degraded}</p>}
        <dl className="state-metrics">
          <div>
            <dt>モード</dt>
            <dd>{mode?.name ?? "—"}</dd>
          </div>
          <div>
            <dt>いまの様子</dt>
            <dd>{line ?? "—"}</dd>
          </div>
        </dl>
      </section>

      <section className="panel player-panel" aria-labelledby="now-title">
        <div className="player-heading">
          <p className="eyebrow">Now playing</p>
          {mode && <span className="chip">{mode.sub}</span>}
        </div>
        <div className="album-art" aria-hidden="true">
          {playback?.image_url ? <img src={playback.image_url} alt="" /> : <span>♫</span>}
        </div>
        <div className="track-copy">
          <h1 id="now-title">{playback?.title ?? "音楽を選んでいます"}</h1>
          <p>{playback?.artist ?? (state.decision
              ? state.decision.autoplay === false
                ? "おすすめから選んで再生できます"
                : "まもなく再生します"
              : "状態に合う音楽を準備しています")}</p>
        </div>
        <div className="progress" aria-label="再生位置">
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${progress * 100}%` }} />
          </div>
          <div className="progress-times">
            <span>{playback ? formatMs(playback.position_ms) : "0:00"}</span>
            <span>{playback ? formatMs(playback.duration_ms) : "--:--"}</span>
          </div>
        </div>
        {live && <PlayerBanner player={player} />}
        <div className="player-controls" aria-label="再生コントロール">
          <button
            type="button"
            className="control"
            disabled={!canControl}
            aria-label="前の曲"
            onClick={() => run(() => playerCommand("previous"))}
          >
            ⏮
          </button>
          <button
            type="button"
            className="control primary"
            disabled={!canControl}
            aria-label={playback?.is_playing ? "一時停止" : "再生"}
            onClick={togglePlay}
          >
            {playback?.is_playing ? "❚❚" : "▶"}
          </button>
          <button
            type="button"
            className="control"
            disabled={!canControl}
            aria-label="次の曲"
            onClick={() => run(() => playerCommand("next"))}
          >
            ⏭
          </button>
        </div>
        {notice && <p className="player-notice" role="status">{notice}</p>}
        {whyLabel(current?.why) && <p className="why">「{whyLabel(current?.why)}」</p>}
        {state.decision?.degraded && <p className="why muted">いつもの音楽を流しています</p>}
      </section>

      <section className="panel queue-panel" aria-labelledby="next-title">
        <p className="eyebrow">For you</p>
        <h2 id="next-title">次におすすめ</h2>
        <ul className="queue">
          {upNext.length === 0 && <li className="queue-empty">状態に合う音楽を準備しています</li>}
          {upNext.map((r) => (
            <li key={r.track_id}>
              <div className="queue-art" aria-hidden="true">♫</div>
              <div>
                <strong>{r.title}</strong>
                <span>{r.artist}</span>
              </div>
            </li>
          ))}
        </ul>
        <p className="queue-footer">選曲は現在の状態と走行環境に合わせて自動的に更新されます。</p>
      </section>

      <section className="feedback-strip" aria-label="選曲フィードバック">
        <div>
          <strong>この選曲はいかがですか？</strong>
          <span>あなたの反応を、次の選曲に活かします。</span>
        </div>
        <div className="feedback-actions" title={live ? undefined : "リプレイ中は送信しません"}>
          <button type="button" disabled={!canFeedback} onClick={() => feedback("accept")}>
            {feedbackLabel("accept", "心地よい")}
          </button>
          <button type="button" disabled={!canFeedback} onClick={() => feedback("skip")}>
            {feedbackLabel("skip", "別の曲へ")}
          </button>
        </div>
      </section>
    </main>
  );
}
