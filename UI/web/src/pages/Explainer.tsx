import {
  END_LABEL,
  ENERGY,
  EVALUATION_LABEL,
  EVENT_LABEL,
  ATTRACT_NOTE,
  LIVE_CAPTION,
  whyLabel,
  MODE,
  REFERENCE_BAND,
  STATUS_LABEL,
  VALENCE,
  formatMs,
  reasonLabels,
} from "../copy";
import { FusionTimeline } from "../components/FusionTimeline";
import { LevelBar, StageBar } from "../components/StageBar";
import type { UiState } from "../types";

function active(stage: UiState["stage"], ...keys: UiState["stage"][]) {
  return keys.includes(stage) ? "panel is-active" : "panel";
}

export function Explainer({ state, clockMs }: { state: UiState; clockMs: number }) {
  const t = state.tension;
  const status = t?.measurement_status ?? "not_started";
  const d = state.decision;
  const iv = state.intervention;
  const effect = d?.target_effect ?? (iv?.target_effect as "calm_down" | "refresh_up" | undefined) ?? null;
  const strategy = d?.music_strategy;
  const playing = state.playback?.track_id;
  const remaining = iv?.deadline_at_utc && iv.active ? Date.parse(iv.deadline_at_utc) - clockMs : null;
  const reasons = reasonLabels(d?.reason);
  const trigger = d?.event_type ? EVENT_LABEL[d.event_type] : undefined;
  const lastEvaluation = [...state.transitions].reverse().find((tr) => tr.evaluation_result)?.evaluation_result;
  const ended = iv?.intervention_id && !iv.active && iv.state ? END_LABEL[iv.state] : undefined;
  // Recorded scenarios carry markers without captions: fall back to the stage text.
  const caption = state.caption ?? LIVE_CAPTION[state.stage];

  return (
    <main className={`explainer ${effect ? `mode-${effect}` : ""}`}>
      <StageBar stage={state.stage} />
      <p className="caption" aria-live="polite">{caption ?? " "}</p>
      {state.source.attract && <p className="attract-note">{ATTRACT_NOTE}</p>}

      <div className="explainer-grid">
        <section className={active(state.stage, "sensing")} aria-labelledby="sense-title">
          <h2 id="sense-title"><span className="step">1</span>感知 <small>Sensing</small></h2>
          {status === "valid" || status === "degraded" ? (
            <>
              <LevelBar label="表情" en="Facial AU" level={t?.au_level} />
              <LevelBar label="心拍" en="RRI" level={t?.rri_level} />
              <LevelBar label="緊張度" en="Fusion" level={t?.fusion_level} />
              <p className="meta">
                計測の確かさ {t?.confidence != null ? t.confidence.toFixed(2) : "–"}
                {status === "degraded" ? "・一部のセンサーのみ" : ""}
              </p>
            </>
          ) : (
            <p className="placeholder">{STATUS_LABEL[status] ?? "—"}</p>
          )}
        </section>

        <section className={active(state.stage, "deciding")} aria-labelledby="decide-title">
          <h2 id="decide-title"><span className="step">2</span>判断 <small>Decision</small></h2>
          {d ? (
            <dl className="facts">
              {trigger && <div><dt>きっかけ</dt><dd>{trigger}</dd></div>}
              <div><dt>目標</dt><dd className="big">{effect ? MODE[effect].name : "—"}</dd></div>
              {reasons.length ? <div><dt>理由</dt><dd>{reasons.join("。")}</dd></div> : null}
              {strategy && (
                <>
                  <div><dt>テンポ</dt><dd>{strategy.tempo_bpm_range[0]}–{strategy.tempo_bpm_range[1]} BPM</dd></div>
                  <div><dt>エネルギー</dt><dd>{ENERGY[strategy.energy_level] ?? strategy.energy_level}</dd></div>
                  <div><dt>雰囲気</dt><dd>{VALENCE[strategy.valence] ?? strategy.valence}</dd></div>
                </>
              )}
            </dl>
          ) : (
            <p className="placeholder">状態の変化を待っています</p>
          )}
        </section>

        <section className={active(state.stage, "recommending", "playing")} aria-labelledby="rec-title">
          <h2 id="rec-title"><span className="step">3</span>推薦 <small>Recommendation</small></h2>
          {d?.recommendations.length ? (
            <ol className="rec-list">
              {d.recommendations.slice(0, 4).map((r) => (
                <li key={r.track_id} className={r.track_id === playing ? "is-playing" : ""}>
                  <div className="rec-head">
                    <strong>{r.title}</strong>
                    <span>{r.artist}</span>
                    {r.track_id === playing && <em className="now-chip">再生中</em>}
                  </div>
                  {whyLabel(r.why) && <p>{whyLabel(r.why)}</p>}
                </li>
              ))}
            </ol>
          ) : (
            <p className="placeholder">候補はまだありません</p>
          )}
        </section>
      </div>

      <section className={`${active(state.stage, "verifying", "done")} verify`} aria-labelledby="verify-title">
        <div className="verify-head">
          <h2 id="verify-title"><span className="step">5</span>検証 <small>Verification</small></h2>
          <div className="verify-stats">
            {iv?.intervention_id ? (
              <>
                <span>試行 {iv.attempt_no ?? "–"}/{iv.max_attempts ?? "–"}</span>
                <span>開始時 {iv.baseline_fusion_mean?.toFixed(1) ?? "–"} → 現在 {iv.current_fusion_mean?.toFixed(1) ?? "–"}</span>
                {remaining != null && <span>残り {formatMs(remaining)}</span>}
                {iv.active && lastEvaluation && <span>{EVALUATION_LABEL[lastEvaluation] ?? ""}</span>}
                {ended && <span className={iv.state === "completed" ? "ok" : ""}>{ended}</span>}
              </>
            ) : (
              <span className="meta">{iv && !iv.enabled ? "継続介入ループはオフです（参考範囲のみ表示）" : "介入はありません"}</span>
            )}
          </div>
        </div>
        <FusionTimeline
          history={state.fusion_history}
          clockMs={clockMs}
          intervention={iv}
          transitions={state.transitions}
          referenceBand={effect ? REFERENCE_BAND[effect] : null}
        />
        <p className="legend">点：計測値　線：30 秒平均　帯：目標の範囲</p>
      </section>
    </main>
  );
}
