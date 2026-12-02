import { readFileSync, writeFileSync, renameSync, copyFileSync, appendFileSync, existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { config, ensureDirs } from './config.mjs';

/**
 * 本地曲库（data/tracks.json）。
 *
 * 它不再是可随时重建的缓存，而是**累积的历史**：
 *   - 每次抓取与本地历史合并，新曲目追加到末尾，已有曲目保持原来的位置；
 *   - 用户从歌单里移除的曲目**不删**，数据原样保留，只在 sync.removed_at 打标记；
 *   - 已采集的曲目冻结（片段不重算），保证与已录下的音频一一对应。
 * 因此：文件损坏时宁可报错也不覆盖；写入走临时文件 + 改名，并留一份 .bak。
 */

export const SCHEMA = 2;

const historyPath = () => join(config.paths.data, 'sync-history.jsonl');

// ---------------------------------------------------------------- 纯函数（可单测）

/** 曲目是否在最新一次拉取里出现过 */
export const inSource = (track) => !track.sync?.removed_at;

/** 待采集：还在歌单里，且从未完整播完过 */
export const isPending = (track) => inSource(track) && !track.collected_at;

/**
 * 合并本地历史与最新拉取结果。
 * @param {object|null} previous       旧的 tracks.json（null 表示首次抓取）
 * @param {object[]}    freshTracks    本次拉取、过滤去重后的曲目（无 sync 信息）
 * @param {object}      opts
 * @param {string}      opts.now                  本次同步时间（ISO）
 * @param {Set<string>} [opts.failedPlaylistIds]  本次抓取失败的歌单；归属于它们的曲目不判为移除
 * @param {Map<string,{at:string,session:string}>} [opts.backfill]  从历史日志核对出的采集记录，
 *        用于旧版曲库迁移，以及补登播放时没登记上的曲目
 * @returns {{ tracks: object[], diff: { added: string[], removed: string[], restored: string[] } }}
 */
export function mergeTracks(previous, freshTracks, { now, failedPlaylistIds = new Set(), backfill = new Map() }) {
  const baseline = previous?.generated_at ?? now;
  const freshById = new Map(freshTracks.map((t) => [t.id, t]));
  const diff = { added: [], removed: [], restored: [] };
  const tracks = [];

  for (const old of previous?.tracks ?? []) {
    let track = { ...old, sync: { ...(old.sync ?? { first_seen_at: baseline, last_seen_at: baseline }) } };
    if (!track.collected_at && backfill.has(track.id)) {
      const hit = backfill.get(track.id);
      track.collected_at = hit.at;
      track.collected_session = hit.session;
    }

    const fresh = freshById.get(track.id);
    freshById.delete(track.id);

    if (fresh) {
      // 未采集的曲目跟着最新元数据走（片段规则改了也能生效）；已采集的冻结
      if (!track.collected_at) track = { ...track, ...fresh, sync: track.sync };
      if (track.sync.removed_at) {
        diff.restored.push(track.id);
        delete track.sync.removed_at;
      }
      track.sync.last_seen_at = now;
    } else if (!track.sync.removed_at && !failedPlaylistIds.has(track.playlist_id)) {
      track.sync.removed_at = now;
      diff.removed.push(track.id);
    }
    tracks.push(track);
  }

  for (const fresh of freshById.values()) {
    tracks.push({ ...fresh, sync: { first_seen_at: now, last_seen_at: now } });
    diff.added.push(fresh.id);
  }

  return { tracks, diff };
}

/** 曲库计数，供状态栏与 /v1/status 使用 */
export function countTracks(tracks) {
  const counts = { total: tracks.length, in_source: 0, removed: 0, collected: 0, pending: 0 };
  for (const t of tracks) {
    if (inSource(t)) counts.in_source++;
    else counts.removed++;
    if (t.collected_at) counts.collected++;
    if (isPending(t)) counts.pending++;
  }
  return counts;
}

/**
 * 从播放日志事件中找出「完整采集」的曲目。
 * 判据：同一会话里同一次播放（index + track_id），track_end 为 completed，
 * 且 segment_end 全部为 ok、数量等于 track_start 声明的片段数。
 * 超时、被打断、设备失联的都不算 —— 那段音频不可信，要重采。
 * @returns {Map<string,{at:string,session:string}>} track_id → 最早一次完整采集
 */
export function completedFromEvents(events) {
  const plays = new Map();
  const done = new Map();

  for (const e of events) {
    if (!e?.track_id) continue;
    const key = `${e.session}|${e.index}|${e.track_id}`;
    if (e.event === 'track_start') {
      plays.set(key, { expected: e.segments?.length ?? null, ok: 0, bad: false });
      continue;
    }
    const play = plays.get(key);
    if (!play) continue;
    if (e.event === 'segment_end') {
      if (e.outcome === 'ok') play.ok++;
      else play.bad = true;
    } else if (e.event === 'track_end') {
      plays.delete(key);
      const complete = e.outcome === 'completed' && !play.bad && play.ok > 0 && (play.expected === null || play.ok === play.expected);
      if (complete && !done.has(e.track_id)) done.set(e.track_id, { at: e.ts, session: e.session });
    }
  }
  return done;
}

export function parseJsonl(text) {
  const events = [];
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    try {
      events.push(JSON.parse(line));
    } catch { /* 进程被杀时可能留下半行，跳过 */ }
  }
  return events;
}

// ---------------------------------------------------------------- 读写

/**
 * 读取本地曲库。不存在返回 null；存在但解析失败则**抛错** ——
 * 当成「没有历史」去覆盖，会把已移除曲目的唯一一份记录抹掉。
 */
export function readLibrary() {
  if (!existsSync(config.paths.tracks)) return null;
  try {
    return JSON.parse(readFileSync(config.paths.tracks, 'utf8'));
  } catch (err) {
    throw new Error(`data/tracks.json 无法解析（${err.message}）。它保存着已移除曲目的唯一记录，请先修复或从 tracks.json.bak 恢复，不会自动覆盖`);
  }
}

/** 先写临时文件再改名，避免写到一半崩溃留下半个 JSON */
export function writeLibrary(library, { backup = false } = {}) {
  ensureDirs();
  const target = config.paths.tracks;
  if (backup && existsSync(target)) copyFileSync(target, `${target}.bak`);
  const tmp = `${target}.tmp`;
  writeFileSync(tmp, JSON.stringify(library, null, 2), 'utf8');
  renameSync(tmp, target);
}

export function appendSyncHistory(entry) {
  ensureDirs();
  appendFileSync(historyPath(), JSON.stringify(entry) + '\n', 'utf8');
}

/** 扫描 logs/ 下全部 play-*.jsonl，每次抓取时据此补登采集状态 */
export function completedFromLogDir(dir = config.paths.logs) {
  if (!existsSync(dir)) return new Map();
  const events = [];
  for (const name of readdirSync(dir).filter((n) => /^play-.*\.jsonl$/.test(n)).sort()) {
    events.push(...parseJsonl(readFileSync(join(dir, name), 'utf8')));
  }
  return completedFromEvents(events);
}

/**
 * 把一次会话里完整采集的曲目登记到曲库。
 * 同步读-改-写，Node 单线程下与抓取的合并步骤不会交错。
 * @returns {string[]} 本次新登记的 track_id
 */
export function markCollected(sessionJsonlPath) {
  const library = readLibrary();
  if (!library || !existsSync(sessionJsonlPath)) return [];
  const completed = completedFromEvents(parseJsonl(readFileSync(sessionJsonlPath, 'utf8')));
  const marked = [];
  for (const track of library.tracks) {
    const hit = completed.get(track.id);
    if (!hit || track.collected_at) continue;
    track.collected_at = hit.at;
    track.collected_session = hit.session;
    marked.push(track.id);
  }
  if (marked.length) {
    library.counts = countTracks(library.tracks);
    writeLibrary(library);
  }
  return marked;
}
