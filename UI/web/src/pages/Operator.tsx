import { useEffect, useState } from "react";

import { listScenarios, replayCommand, switchToLive, switchToReplay } from "../api";
import { HEALTH_LABEL, SERVICE_LABEL, formatMs } from "../copy";
import type { ScenarioSummary, UiState } from "../types";

const SPEEDS = [1, 2, 4, 8];
const PRESETS = [
  "ストレス → リラックス",
  "疲労 → リフレッシュ",
  "長時間運転 → リフレッシュ",
  "危険シーン（推薦のみ）",
];

export function Operator({ state }: { state: UiState }) {
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenario, setScenario] = useState<string>("");
  const [speed, setSpeed] = useState<number>(4);
  const [loop, setLoop] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const source = state.source;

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

  const services = state.health?.services ?? {};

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
        <p className="meta">プリセットからの送信は M2 で接続します。</p>
        <div className="preset-grid">
          {PRESETS.map((p) => (
            <button key={p} type="button" disabled>{p}</button>
          ))}
        </div>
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
