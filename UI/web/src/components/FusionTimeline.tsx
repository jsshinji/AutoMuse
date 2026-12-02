import { useEffect, useRef, useState } from "react";

import type { FusionPoint, Intervention, Transition } from "../types";

const PAD = { left: 44, right: 16, top: 16, bottom: 30 };
const WINDOW_MS = 8 * 60 * 1000;
const MIN_WINDOW_MS = 3 * 60 * 1000;
const AVG_MS = 30_000;

function movingAverage(points: { t: number; level: number }[]): { t: number; v: number }[] {
  // Trailing 30 s mean: the same window length mimamori evaluates over.
  const out: { t: number; v: number }[] = [];
  let start = 0;
  let sum = 0;
  for (let i = 0; i < points.length; i++) {
    sum += points[i].level;
    while (points[i].t - points[start].t > AVG_MS) {
      sum -= points[start].level;
      start++;
    }
    out.push({ t: points[i].t, v: sum / (i - start + 1) });
  }
  return out;
}

export function FusionTimeline({
  history,
  clockMs,
  intervention,
  transitions,
  referenceBand,
}: {
  history: FusionPoint[];
  clockMs: number;
  intervention: Intervention | null;
  transitions: Transition[];
  referenceBand: [number, number] | null;
}) {
  // Draw in real pixels, so the chart fills whatever height the screen leaves it
  // without stretching the text.
  const box = useRef<HTMLDivElement>(null);
  const [{ W, H }, setSize] = useState({ W: 1000, H: 260 });
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) setSize({ W: Math.round(width), H: Math.round(height) });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Show 3–8 minutes: enough to see the whole story so far without a long empty lead-in.
  const end = clockMs + 15_000;
  const first = history.length ? Date.parse(history[0].ts) : clockMs;
  const span = Math.min(WINDOW_MS, Math.max(MIN_WINDOW_MS, end - first + 30_000));
  const start = end - span;
  const x = (t: number) => PAD.left + ((t - start) / (end - start)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + ((5 - v) / 4) * (H - PAD.top - PAD.bottom);

  const points = history
    .map((p) => ({ t: Date.parse(p.ts), level: p.level }))
    .filter((p) => p.t >= start - AVG_MS && p.t <= end);
  const avg = movingAverage(points).filter((p) => p.t >= start);
  const avgPath = avg.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");

  const hasTarget = intervention?.target_low != null && intervention?.target_high != null;
  const band: [number, number] | null = hasTarget
    ? [intervention!.target_low as number, intervention!.target_high as number]
    : referenceBand;

  const markers: { t: number; label: string; kind: string }[] = [];
  if (intervention?.started_at_utc) {
    markers.push({ t: Date.parse(intervention.started_at_utc), label: "介入開始", kind: "start" });
  }
  for (const tr of transitions) {
    if (!tr.occurred_at_utc) continue;
    if (tr.suggested_action === "switch_track") {
      markers.push({ t: Date.parse(tr.occurred_at_utc), label: "曲を切替", kind: "switch" });
    } else if (tr.to_state === "completed") {
      markers.push({ t: Date.parse(tr.occurred_at_utc), label: "目標達成", kind: "done" });
    }
  }

  const ticks: number[] = [];
  const minute = 60_000;
  for (let t = Math.ceil(start / minute) * minute; t <= end; t += minute) ticks.push(t);

  return (
    <div className="timeline-box" ref={box}>
    <svg className="timeline" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="緊張度の推移">
      {[1, 2, 3, 4, 5].map((v) => (
        <g key={v}>
          <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />
          <text className="axis" x={PAD.left - 12} y={y(v) + 4} textAnchor="end">
            {v}
          </text>
        </g>
      ))}
      {band && (
        <g>
          <rect
            className={hasTarget ? "band" : "band band-reference"}
            x={PAD.left}
            width={W - PAD.left - PAD.right}
            y={y(band[1])}
            height={y(band[0]) - y(band[1])}
          />
          <text className="band-label" x={W - PAD.right - 8} y={y(band[1]) + 16} textAnchor="end">
            {hasTarget ? "目標の範囲" : "参考範囲"}
          </text>
        </g>
      )}
      {ticks.map((t) => (
        <text key={t} className="axis" x={x(t)} y={H - 8} textAnchor="middle">
          {`${Math.round((t - clockMs) / minute)}分`}
        </text>
      ))}
      {points
        .filter((p) => p.t >= start)
        .map((p) => (
          <circle key={p.t} className="sample" cx={x(p.t)} cy={y(p.level)} r={2.4} />
        ))}
      {avgPath && <path className="avg" d={avgPath} />}
      {markers
        .filter((m) => m.t >= start && m.t <= end)
        .map((m) => (
          <g key={`${m.kind}-${m.t}`} className={`marker marker-${m.kind}`}>
            <line x1={x(m.t)} x2={x(m.t)} y1={PAD.top} y2={H - PAD.bottom} />
            <text x={x(m.t) + 6} y={PAD.top + 12}>
              {m.label}
            </text>
          </g>
        ))}
      <line className="now" x1={x(clockMs)} x2={x(clockMs)} y1={PAD.top} y2={H - PAD.bottom} />
    </svg>
    </div>
  );
}
