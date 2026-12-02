import { useEffect, useState } from "react";

import {
  ApiError,
  getConfig,
  listScenarios,
  replayCommand,
  resetPlayback,
  switchToLive,
  switchToReplay,
  triggerPreset,
} from "../api";
import { HEALTH_LABEL, MODE, SERVICE_LABEL, formatMs } from "../copy";
import type { ScenarioSummary, UiConfig, UiState } from "../types";

const SPEEDS = [1, 2, 4, 8];

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.detail === "replay_mode") return "リプレイ中は送信できません。ライブに切り替えてください";
    if (typeof error.detail === "string") return error.detail;
    return `mimamori がエラーを返しました（${JSON.stringify(error.detail)}）`;
  }
  return (error as Error).message;
}

export function Operator({ state }: { state: UiState }) {
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenario, setScenario] = useState<string>("");
  const [speed, setSpeed] = useState<number>(4);
  const [loop, setLoop] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [config, setConfig] = useState<UiConfig | null>(null);
  const [liveResult, setLiveResult] = useState<string | null>(null);
  const [liveError, setLiveError] = useState<string | null>(null);
  const source = state.source;
  const live = source.mode === "live";

  useEffect(() => {
    getConfig()
      .then(setConfig)
      .catch((e: Error) => setLiveError(`設定を取得できません: ${e.message}`));
  }, []);

  useEffect(() => {
    listScenarios()
      .then((items) => {
        setScenarios(items);
        const first = items.find((s) => !s.error);
        if (first) {
          setScenario((current) => current || first.id);
          setSpeed(first.default_speed ?? 4);
        }
      })
      .catch((e: Error) => setError(`シナリオ一覧を取得できません: ${e.message}`));
  }, []);

  async function run(action: () => Promise<unknown>, confirmText?: string) {
    if (confirmText && !window.confirm(confirmText)) return;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function runLive(action: () => Promise<string>, confirmText?: string) {
    if (confirmText && !window.confirm(confirmText)) return;
    setBusy(true);
    setLiveError(null);
    setLiveResult("送信中…（mimamori の応答を待っています）");
    try {
      setLiveResult(await action());
    } catch (e) {
      setLiveResult(null);
      setLiveError(describeError(e));
    } finally {
      setBusy(false);
    }
  }

  const trigger = (id: string, label: string) =>
    runLive(async () => {
      const r = await triggerPreset(id);
      const mode = r.target_effect ? MODE[r.target_effect]?.name ?? r.target_effect : "—";
      const play = !r.autoplay
        ? "自動再生なし（推薦のみ）"
        : r.player_connected
          ? "車載画面で再生を開始します"
          : "車載画面のプレーヤーが未接続のため再生しません";
      return `「${label}」を送信しました：目標 ${mode}、候補 ${r.recommendations} 曲。${play}`;
    });

  const services = state.health?.services ?? {};
  const decision = state.decision;

  return (
    <main className="operator">
      <section className="panel">
        <h2>データソース</h2>
        <p className="current-source">
          現在：{source.mode === "live" ? "ライブ" : `リプレイ「${source.title ?? source.scenario}」 ×${source.speed}`}
          {source.paused ? "（一時停止中）" : ""}
        </p>
        <div className="row">
          <button
            type="button"
            className={source.mode === "live" ? "primary" : ""}
            disabled={busy || source.mode === "live"}
            onClick={() => run(switchToLive, "ライブに切り替えます。画面の表示はリセットされます。")}
          >
            ライブ
          </button>
        </div>
        <div className="row">
          <label>
            シナリオ
            <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
              {scenarios.map((s) => (
                <option key={s.id} value={s.id} disabled={!!s.error}>
                  {s.title ?? s.id}
                  {s.duration_ms ? `（${formatMs(s.duration_ms)}）` : ""}
                  {s.error ? " ※読み込みエラー" : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            倍速
            <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
              {SPEEDS.map((v) => (
                <option key={v} value={v}>×{v}</option>
              ))}
            </select>
          </label>
          <label className="check">
            <input type="checkbox" checked={loop} onChange={(e) => setLoop(e.target.checked)} />
            繰り返し
          </label>
          <button
            type="button"
            className="primary"
            disabled={busy || !scenario}
            onClick={() => run(() => switchToReplay(scenario, speed, loop), "リプレイを開始します。画面の表示はリセットされます。")}
          >
            リプレイ開始
          </button>
        </div>
        {source.mode === "replay" && (
          <div className="row">
            {source.paused ? (
              <button type="button" disabled={busy} onClick={() => run(() => replayCommand("resume"))}>再開</button>
            ) : (
              <button type="button" disabled={busy} onClick={() => run(() => replayCommand("pause"))}>一時停止</button>
            )}
            <button type="button" disabled={busy} onClick={() => run(() => replayCommand("restart"), "最初から再生します。")}>
              最初から
            </button>
            {SPEEDS.map((v) => (
              <button
                key={v}
                type="button"
                className={source.speed === v ? "primary" : ""}
                disabled={busy}
                onClick={() => run(() => replayCommand("speed", v))}
              >
                ×{v}
              </button>
            ))}
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </section>

      <section className="panel">
        <h2>シナリオ起動（ライブ）</h2>
        <p className="meta">
          mimamori に判断を依頼します（モック画面の 4 プリセットと同じ内容）。自動再生の判断が出ると、車載画面のプレーヤーで再生します。
        </p>
        <div className="preset-grid">
          {(config?.presets ?? []).map((p) => (
            <button key={p.id} type="button" disabled={busy || !live} onClick={() => trigger(p.id, p.label)}>
              {p.label}
              <small>{p.description}</small>
            </button>
          ))}
        </div>
        <div className="row">
          <button
            type="button"
            disabled={busy || !live}
            onClick={() =>
              runLive(async () => {
                const r = await resetPlayback();
                return r.paused ? "再生を止めました" : "プレーヤーが未接続のため、観測だけを終了しました";
              }, "再生を止めて待機状態に戻します。")
            }
          >
            再生を止めて待機に戻す
          </button>
        </div>
        {!live && <p className="meta">リプレイ中は送信できません。</p>}
        {liveResult && <p className="result" role="status">{liveResult}</p>}
        {liveError && <p className="error" role="alert">{liveError}</p>}
        {decision && (
          <p className="result">
            直近の判断：{decision.context_id}／{decision.target_effect ? MODE[decision.target_effect]?.name : "—"}
            {decision.autoplay === false ? "（推薦のみ）" : ""}
          </p>
        )}
      </section>

      <section className="panel">
        <h2>Spotify</h2>
        <p className="meta">
          車載画面を開いて「音楽を有効にする」を押すと、そのブラウザが再生デバイスになります。Premium のアカウントが必要です。
        </p>
        <div className="row">
          {config && (
            <a href={config.spotify_login_url} target="_blank" rel="noreferrer">
              Spotify にログイン（{config.driver_id}）
            </a>
          )}
        </div>
        <p className="meta">
          ログイン：{services.spotify ? HEALTH_LABEL[services.spotify.status] : "確認中"}
          ／プレーヤー：{services.player ? HEALTH_LABEL[services.player.status] : "確認中"}
          {state.playback?.title ? `／再生中：${state.playback.title}` : ""}
        </p>
      </section>

      <section className="panel">
        <h2>サービスの状態</h2>
        <ul className="health">
          {Object.keys(SERVICE_LABEL).map((key) => {
            const h = services[key];
            const status = h?.status ?? "unknown";
            return (
              <li key={key}>
                <span className={`light light-${status}`} aria-hidden="true" />
                <span>{SERVICE_LABEL[key]}</span>
                <strong>{h ? HEALTH_LABEL[status] : "確認中"}</strong>
                {h?.detail && <small>{h.detail}</small>}
              </li>
            );
          })}
        </ul>
      </section>

      <section className="panel">
        <h2>画面を開く</h2>
        <div className="row">
          <a href="/cockpit" target="_blank" rel="noreferrer">車載画面</a>
          <a href="/explainer" target="_blank" rel="noreferrer">解説画面</a>
        </div>
      </section>
    </main>
  );
}
