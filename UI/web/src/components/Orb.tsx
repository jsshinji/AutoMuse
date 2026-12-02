import type { CSSProperties } from "react";

import { LEVEL_PULSE_SEC } from "../copy";

/** The tension "orb": colour and pulse encode the Fusion level (1–5).
 *  Grey and still when there is no valid measurement. */
export function Orb({
  level,
  measuring,
  mode,
  size = 220,
}: {
  level: number | null | undefined;
  measuring: boolean;
  mode?: string | null;
  size?: number;
}) {
  const active = measuring && typeof level === "number";
  const lv = active ? Math.min(5, Math.max(1, Math.round(level as number))) : 0;
  const style = {
    "--orb-size": `${size}px`,
    "--orb-color": active ? `var(--level-${lv})` : "var(--level-none)",
    "--orb-pulse": `${active ? LEVEL_PULSE_SEC[lv] : 0}s`,
  } as CSSProperties;
  return (
    <div
      className={`orb ${active ? "orb-active" : "orb-idle"} ${mode ? `orb-${mode}` : ""}`}
      style={style}
      role="img"
      aria-label={active ? `緊張度 ${lv}` : "計測なし"}
    >
      <div className="orb-halo" />
      <div className="orb-core" />
      {active && <span className="orb-level">{lv}</span>}
    </div>
  );
}
