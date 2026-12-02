import { config } from './config.mjs';

const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

/**
 * 计算一首曲目要试听的片段。
 *
 * 常规：centers = [L/6, L/2, 5L/6]，每个中心取 ±halfWidth。
 * 边界：
 *   - L <= wholeTrackThreshold(12s)  → 整首播一遍
 *   - L <  shortTrackThreshold(30s)  → 三段会重叠，退化为单段（中心 L/2）
 *   - 单段时长 < minSegment(1s)      → 丢弃该段
 *
 * @param {number} durationMs 曲目总长
 * @returns {{start_ms:number,end_ms:number,center_ms:number,kind:string}[]}
 */
export function computeSegments(durationMs, options = {}) {
  const opts = { ...config.segments, ...options };
  const L = Math.floor(Number(durationMs));

  if (!Number.isFinite(L) || L <= 0) return [];

  const limit = Math.max(0, L - opts.tailGuardMs);
  const make = (centerMs, halfWidth, kind) => {
    const start = Math.round(clamp(centerMs - halfWidth, 0, limit));
    const end = Math.round(clamp(centerMs + halfWidth, 0, limit));
    return { start_ms: start, end_ms: end, center_ms: Math.round(centerMs), kind };
  };

  let segments;
  if (L <= opts.wholeTrackThresholdMs) {
    // 太短，整首播一遍
    segments = [{ start_ms: 0, end_ms: limit, center_ms: Math.round(L / 2), kind: 'whole' }];
  } else if (L < opts.shortTrackThresholdMs) {
    // 三段会互相重叠，退化为单段
    segments = [make(L / 2, Math.min(opts.halfWidthMs, L / 2), 'single')];
  } else {
    segments = opts.centers.map((fraction) => make(L * fraction, opts.halfWidthMs, 'normal'));
  }

  return segments.filter((seg) => seg.end_ms - seg.start_ms >= opts.minSegmentMs);
}

/** 一首曲目全部片段的净播放时长（不含间隔） */
export function totalSegmentMs(segments) {
  return segments.reduce((sum, seg) => sum + (seg.end_ms - seg.start_ms), 0);
}
