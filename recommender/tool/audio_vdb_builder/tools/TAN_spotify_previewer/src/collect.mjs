import { writeFileSync, readFileSync, existsSync } from 'node:fs';
import { config, ensureDirs } from './config.mjs';
import { paginate, getMe, SpotifyApiError } from './spotify.mjs';
import { computeSegments } from './segments.mjs';
import {
  SCHEMA, mergeTracks, countTracks, readLibrary, writeLibrary, appendSyncHistory, completedFromLogDir,
} from './library.mjs';

const TRACK_FIELDS = 'id,uri,name,duration_ms,is_playable,type,artists(name),album(name)';

/**
 * 歌单曲目有两种 API 形状，同一账号只有一种可用：
 *   新：GET /playlists/{id}/items ，每项曲目在 entry.item
 *   旧：GET /playlists/{id}/tracks，每项曲目在 entry.track
 * 部分账号访问 /tracks 会直接 403，所以先试 /items，失败再回退。
 * 首个歌单探明后记住结果，后续歌单不再重复试错。
 */
let preferredShape = null;

const SHAPES = [
  { endpoint: 'items', key: 'item' },
  { endpoint: 'tracks', key: 'track' },
];

async function* playlistEntries(playlistId) {
  const candidates = preferredShape ? [preferredShape] : SHAPES;

  for (const [attempt, shape] of candidates.entries()) {
    const iterator = paginate(`/playlists/${playlistId}/${shape.endpoint}`, {
      pageSize: 100,
      fields: `next,items(is_local,${shape.key}(${TRACK_FIELDS}))`,
      query: { market: config.market },
    })[Symbol.asyncIterator]();

    let first;
    try {
      first = await iterator.next(); // 第一页决定这个端点能不能用
    } catch (err) {
      if (attempt === candidates.length - 1) throw err;
      continue;
    }

    preferredShape = shape;
    for (let step = first; !step.done; step = await iterator.next()) {
      const entry = step.value;
      yield { is_local: entry?.is_local, track: entry?.[shape.key] };
    }
    return;
  }
}

/**
 * 抓取全部歌单的曲目，过滤 + 去重 + 预计算片段，再与本地曲库合并写回 data/tracks.json：
 * 新增的追加到末尾待采集，已移除的原样保留（见 library.mjs）。
 * @param {(msg:string)=>void} onProgress
 */
export async function collectTracks({ onProgress = () => {} } = {}) {
  ensureDirs();
  readLibrary(); // 曲库损坏就在联网之前失败，不白跑一趟

  const me = await getMe();
  onProgress(`已登录：${me.display_name ?? me.id}（${me.product}）`);

  const playlists = [];
  for await (const item of paginate('/me/playlists', { pageSize: 50 })) {
    if (!item?.id) continue; // Spotify 偶尔会在列表里塞 null
    if (config.onlyOwnPlaylists && item.owner?.id !== me.id) continue;
    playlists.push(item);
  }
  onProgress(`发现 ${playlists.length} 个歌单，开始抓取曲目…`);

  const byId = new Map();
  const skipped = { no_track: 0, local: 0, not_a_track: 0, unplayable: 0, no_segments: 0, duplicate: 0 };
  const failedPlaylists = [];

  for (const [index, playlist] of playlists.entries()) {
    let count = 0;
    try {
      for await (const item of playlistEntries(playlist.id)) {
        count++;
        const track = item?.track;

        if (!track) { skipped.no_track++; continue; }
        if (item.is_local || track.is_local) { skipped.local++; continue; }
        if (track.type && track.type !== 'track') { skipped.not_a_track++; continue; }
        if (track.is_playable === false) { skipped.unplayable++; continue; }
        if (!track.id) { skipped.no_track++; continue; }
        if (byId.has(track.id)) { skipped.duplicate++; continue; }

        const segments = computeSegments(track.duration_ms);
        if (segments.length === 0) { skipped.no_segments++; continue; }

        byId.set(track.id, {
          id: track.id,
          uri: track.uri,
          name: track.name,
          artists: (track.artists ?? []).map((a) => a.name),
          album: track.album?.name ?? null,
          duration_ms: track.duration_ms,
          playlist: playlist.name,
          playlist_id: playlist.id,
          segments,
        });
      }
    } catch (err) {
      // 单个歌单失败（权限、已删除等）不应中断整体抓取
      const reason = err instanceof SpotifyApiError ? `HTTP ${err.status}` : err.message;
      failedPlaylists.push({ name: playlist.name, id: playlist.id, reason });
      onProgress(`⚠ 歌单「${playlist.name}」抓取失败（${reason}），已跳过`);
      continue;
    }
    onProgress(`[${index + 1}/${playlists.length}] ${playlist.name} — ${count} 项`);
  }

  // 合并放在最后、同步完成：抓取期间播放页登记的采集状态不会被覆盖
  const now = new Date().toISOString();
  const previous = readLibrary();
  const migrating = previous && (previous.schema ?? 1) < SCHEMA;
  const collectedBefore = previous?.tracks.filter((t) => t.collected_at).length ?? 0;
  const { tracks, diff } = mergeTracks(previous, [...byId.values()], {
    now,
    failedPlaylistIds: new Set(failedPlaylists.map((p) => p.id)),
    backfill: completedFromLogDir(),
  });
  const counts = countTracks(tracks);
  const backfilled = counts.collected - collectedBefore; // 新增曲目不会被补登，差值全来自日志核对

  const result = {
    schema: SCHEMA,
    generated_at: now,
    market: config.market,
    owner: me.id,
    product: me.product,
    playlists: playlists.length,
    api_shape: preferredShape?.endpoint ?? null,
    total: tracks.length,
    fetched: byId.size,
    counts,
    last_sync: { at: now, added: diff.added.length, removed: diff.removed.length, restored: diff.restored.length },
    skipped,
    failed_playlists: failedPlaylists,
    segment_rule: {
      centers: config.segments.centers,
      half_width_ms: config.segments.halfWidthMs,
      short_track_threshold_ms: config.segments.shortTrackThresholdMs,
    },
    tracks,
  };

  writeLibrary(result, { backup: true });
  appendSyncHistory({ at: now, fetched: byId.size, ...diff, failed_playlists: failedPlaylists.map((p) => p.id) });

  if (migrating) onProgress('旧版曲库已迁移到带历史的格式');
  if (backfilled > 0) onProgress(`从历史日志补登 ${backfilled} 首已采集`);
  onProgress(
    previous
      ? `对比本地历史：新增 ${diff.added.length}、移除 ${diff.removed.length}（保留在本地）、重新出现 ${diff.restored.length}`
      : `首次抓取：${counts.total} 首`,
  );
  onProgress(`完成：曲库共 ${counts.total} 首，待采集 ${counts.pending} 首`);
  return { ...result, diff };
}

export function readProgress() {
  if (!existsSync(config.paths.progress)) return { index: 0, track_id: null, updated_at: null };
  try {
    return JSON.parse(readFileSync(config.paths.progress, 'utf8'));
  } catch {
    return { index: 0, track_id: null, updated_at: null };
  }
}

/** 断点同时记 track_id：曲库增删后下标会漂，按 id 找回才可靠 */
export function writeProgress(index, trackId = null) {
  ensureDirs();
  const payload = {
    index: Math.max(0, Number(index) || 0),
    track_id: trackId,
    updated_at: new Date().toISOString(),
  };
  writeFileSync(config.paths.progress, JSON.stringify(payload, null, 2), 'utf8');
  return payload;
}
