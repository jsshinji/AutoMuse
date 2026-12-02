import { appendFileSync, existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { config, ensureDirs } from './config.mjs';

/** 带本地时区偏移的 ISO 时间戳，例如 2026-09-13T19:42:03.118+09:00 */
export function isoLocal(date = new Date()) {
  const offsetMin = -date.getTimezoneOffset();
  const sign = offsetMin >= 0 ? '+' : '-';
  const pad = (n) => String(Math.floor(Math.abs(n))).padStart(2, '0');
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return `${local.toISOString().slice(0, -1)}${sign}${pad(offsetMin / 60)}:${pad(offsetMin % 60)}`;
}

function stamp(date = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return (
    `${date.getFullYear()}${p(date.getMonth() + 1)}${p(date.getDate())}` +
    `-${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}`
  );
}

let session = null;

export function startSession(meta = {}) {
  ensureDirs();
  const id = stamp();
  session = {
    id,
    jsonl: join(config.paths.logs, `play-${id}.jsonl`),
    text: join(config.paths.logs, `play-${id}.log`),
    counts: {},
    started_at: isoLocal(),
  };
  append({ event: 'session_start', session: id, ...meta });
  return sessionInfo();
}

export function sessionInfo() {
  if (!session) return null;
  return { id: session.id, jsonl: session.jsonl, text: session.text, counts: { ...session.counts }, started_at: session.started_at };
}

/** 人读日志的一行；重点是把「时间戳 / 歌名 / spotify id」摆在显眼位置。 */
function humanLine(entry) {
  const head = `[${entry.ts}] ${String(entry.event).padEnd(14)}`;
  const who = entry.name ? `${entry.name}${entry.artists?.length ? ' — ' + entry.artists.join(', ') : ''}` : '';
  const id = entry.track_id ? ` (${entry.track_id})` : '';
  const pos =
    entry.index !== undefined && entry.total !== undefined ? ` ${entry.index + 1}/${entry.total}` : '';
  const seg =
    entry.segment_index !== undefined && entry.start_ms !== undefined
      ? ` seg${entry.segment_index + 1} ${Math.round(entry.start_ms / 1000)}s→${Math.round(entry.end_ms / 1000)}s`
      : entry.segment_index !== undefined
        ? ` seg${entry.segment_index + 1}`
        : '';
  // 段落实测时长与目标的偏差，核对时序时最要紧的一列
  const drift =
    entry.elapsed_ms !== undefined
      ? ` 实测${(entry.elapsed_ms / 1000).toFixed(2)}s(${entry.drift_ms >= 0 ? '+' : ''}${entry.drift_ms}ms)`
      : '';
  const extra = entry.reason ? ` reason=${entry.reason}` : '';
  return `${head}${pos}${seg}${drift} ${who}${id}${extra}`.replace(/\s+$/, '');
}

export function append(event) {
  if (!session) startSession({ note: 'auto-started' });
  const entry = { ts: event.ts ?? isoLocal(), session: session.id, ...event };
  session.counts[entry.event] = (session.counts[entry.event] ?? 0) + 1;
  appendFileSync(session.jsonl, JSON.stringify(entry) + '\n', 'utf8');
  appendFileSync(session.text, humanLine(entry) + '\n', 'utf8');
  return entry;
}

export function endSession(summary = {}) {
  if (!session) return null;
  const entry = append({ event: 'session_end', ...summary, counts: { ...session.counts } });
  const info = sessionInfo();
  session = null;
  return { ...info, last: entry };
}

/** 读取当前会话日志的最后 n 行（供 UI 实时显示）。 */
export function tail(n = 30) {
  if (!session || !existsSync(session.text)) return [];
  return readFileSync(session.text, 'utf8').split('\n').filter(Boolean).slice(-n);
}
