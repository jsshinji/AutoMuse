import { useEffect, useState } from "react";

import type { ThemeChoice } from "../theme";
import type { DemoControl, SourceInfo, TensionSnapshot } from "../types";
import type { Connection } from "../useUiEvents";

const THEME_LABEL: Record<ThemeChoice, string> = { auto: "自動", light: "ライト", dark: "ダーク" };

export function SourceBadge({ source }: { source: SourceInfo }) {
  if (source.mode === "live") {
    return (
      <span className="badge badge-live">
        <span className="dot" aria-hidden="true" />
        LIVE
      </span>
    );
  }
  if (source.attract) {
    return (
      <span className="badge-group">
        <span className="badge badge-replay" title={source.title ?? undefined}>DEMO</span>
        {source.origin === "composed" && <span className="badge badge-sim">シミュレーション</span>}
      </span>
    );
  }
  const speed = source.speed && source.speed !== 1 ? ` ×${source.speed}` : "";
  return (
    <span className="badge-group">
      <span className="badge badge-replay" title={source.title ?? undefined}>
        REPLAY{speed}
        {source.paused ? " ・一時停止" : ""}
      </span>
      {source.origin === "composed" && <span className="badge badge-sim">シミュレーション</span>}
    </span>
  );
}

function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 10_000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <time className="clock">
      {String(now.getHours()).padStart(2, "0")}:{String(now.getMinutes()).padStart(2, "0")}
    </time>
  );
}

export function TopBar({
  source,
  tension,
  connection,
  theme,
  onCycleTheme,
  title,
  control,
}: {
  source: SourceInfo;
  tension: TensionSnapshot | null;
  connection: Connection;
  theme: ThemeChoice;
  onCycleTheme: () => void;
  title?: string;
  control?: DemoControl | null;
}) {
  const sensing = tension?.measurement_status === "valid" || tension?.measurement_status === "degraded";
  return (
    <header className="topbar">
      <div className="brand" aria-label="TAN Drive Care">
        <div className="brand-mark" aria-hidden="true">T</div>
        <div>
          <span className="brand-name">TAN</span>
          <span className="brand-sub">{title ?? "DRIVE CARE"}</span>
        </div>
      </div>
      <div className="topbar-center">
        <span className={`pill ${sensing ? "pill-on" : "pill-off"}`}>
          <span className="dot" aria-hidden="true" />
          {sensing ? "センシング中" : "センシング待機"}
        </span>
        {connection !== "open" && <span className="pill pill-warn">再接続中…</span>}
        {control?.recording.active && (
          <span className="pill pill-rec" title="この画面のデータを記録しています">
            <span className="dot" aria-hidden="true" />
            録画中
          </span>
        )}
      </div>
      <div className="topbar-right">
        <SourceBadge source={source} />
        <button className="theme-toggle" type="button" onClick={onCycleTheme} title="表示テーマ">
          {THEME_LABEL[theme]}
        </button>
        <Clock />
      </div>
    </header>
  );
}
