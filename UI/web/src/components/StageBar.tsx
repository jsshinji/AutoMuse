import { STAGE_ORDER, STORY } from "../copy";
import type { Stage } from "../types";

/** The five-step story with the current step highlighted; earlier steps read as done. */
export function StageBar({ stage }: { stage: Stage }) {
  const current = STAGE_ORDER.indexOf(stage);
  return (
    <ol className="stagebar" aria-label="処理の流れ">
      {STORY.map((s, i) => {
        const index = STAGE_ORDER.indexOf(s.key);
        const state = stage === "done" || index < current ? "done" : index === current ? "current" : "todo";
        return (
          <li key={s.key} className={`stage stage-${state}`} aria-current={state === "current" ? "step" : undefined}>
            <span className="stage-no">{i + 1}</span>
            <span className="stage-label">{s.label}</span>
            <span className="stage-en">{s.en}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function LevelBar({ label, en, level }: { label: string; en: string; level: number | null | undefined }) {
  const lv = typeof level === "number" ? Math.min(5, Math.max(1, Math.round(level))) : 0;
  return (
    <div className="levelbar">
      <div className="levelbar-label">
        <span>{label}</span>
        <small>{en}</small>
      </div>
      <div className="levelbar-cells" aria-label={`${label} ${lv || "-"}`}>
        {[1, 2, 3, 4, 5].map((i) => (
          <span key={i} className={i <= lv ? `cell cell-on cell-${lv}` : "cell"} />
        ))}
      </div>
      <strong className="levelbar-value">{lv || "–"}</strong>
    </div>
  );
}
