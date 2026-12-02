import { readFileSync, existsSync, mkdirSync } from 'node:fs';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');

/** 极简 .env 解析：KEY=VALUE，支持 # 注释、引号、行尾 \r。不覆盖已存在的 process.env。 */
function loadEnvFile(path) {
  if (!existsSync(path)) return;
  for (const rawLine of readFileSync(path, 'utf8').split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const eq = line.indexOf('=');
    if (eq === -1) continue;
    const key = line.slice(0, eq).trim();
    if (!key || key in process.env) continue;
    let value = line.slice(eq + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    } else {
      // 去掉值后面的行内注释（前面必须有空白，避免截断 URL 里的 #）
      value = value.replace(/\s+#.*$/, '').trim();
    }
    process.env[key] = value;
  }
}

loadEnvFile(join(ROOT, '.env'));

const num = (key, fallback) => {
  const raw = process.env[key];
  if (raw === undefined || raw === '') return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n)) throw new Error(`${key} 不是合法数字: ${raw}`);
  return n;
};

const bool = (key, fallback) => {
  const raw = (process.env[key] ?? '').toLowerCase();
  if (raw === '') return fallback;
  return raw === 'true' || raw === '1' || raw === 'yes';
};

/** "1/6,1/2,5/6" -> [0.1666…, 0.5, 0.8333…] */
function parseCenters(raw) {
  return String(raw)
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const slash = part.indexOf('/');
      const value = slash === -1 ? Number(part) : Number(part.slice(0, slash)) / Number(part.slice(slash + 1));
      if (!Number.isFinite(value) || value <= 0 || value >= 1) {
        throw new Error(`SEGMENT_CENTERS 中的 "${part}" 必须是 0 到 1 之间的比例`);
      }
      return value;
    })
    .sort((a, b) => a - b);
}

export const config = {
  port: num('PORT', 8090),

  clientId: process.env.SPOTIFY_CLIENT_ID ?? '',
  clientSecret: process.env.SPOTIFY_CLIENT_SECRET ?? '',
  redirectUri: process.env.SPOTIFY_REDIRECT_URI ?? 'http://127.0.0.1:8090/v1/spotify/callback',
  apiBase: (process.env.SPOTIFY_BASE_URL ?? 'https://api.spotify.com/v1').replace(/\/+$/, ''),
  accountsBase: (process.env.SPOTIFY_ACCOUNTS_BASE_URL ?? 'https://accounts.spotify.com').replace(/\/+$/, ''),
  scope:
    process.env.SPOTIFY_SCOPE ??
    'streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state user-library-read playlist-read-private playlist-read-collaborative',
  market: process.env.SPOTIFY_MARKET || 'JP',

  onlyOwnPlaylists: bool('ONLY_OWN_PLAYLISTS', false),

  segments: {
    halfWidthMs: num('SEGMENT_HALF_WIDTH_MS', 5000),
    centers: parseCenters(process.env.SEGMENT_CENTERS || '1/6,1/2,5/6'),
    shortTrackThresholdMs: num('SHORT_TRACK_THRESHOLD_MS', 30000),
    tailGuardMs: num('TAIL_GUARD_MS', 250),
    minSegmentMs: num('MIN_SEGMENT_MS', 1000),
    wholeTrackThresholdMs: num('WHOLE_TRACK_THRESHOLD_MS', 12000),
  },

  playback: {
    interTrackPauseMs: num('INTER_TRACK_PAUSE_MS', 3000),
    interSegmentGapMs: num('INTER_SEGMENT_GAP_MS', 0),
  },

  paths: {
    tokens: join(ROOT, '.spotify_tokens.json'),
    data: join(ROOT, 'data'),
    tracks: join(ROOT, 'data', 'tracks.json'),
    progress: join(ROOT, 'data', 'progress.json'),
    // 默认写进上层 TAN_audio_VDBBuilder 的 audio/logs：建库时按它把录音文件对应到 track id
    logs: resolve(ROOT, process.env.LOG_DIR || '../../audio/logs'),
    public: join(ROOT, 'public'),
  },
};

export function ensureDirs() {
  for (const dir of [config.paths.data, config.paths.logs]) {
    mkdirSync(dir, { recursive: true });
  }
}

/** 启动时校验，缺凭据直接报错退出，而不是等到授权那一步才失败。 */
export function validateConfig() {
  const missing = [];
  if (!config.clientId) missing.push('SPOTIFY_CLIENT_ID');
  if (!config.clientSecret) missing.push('SPOTIFY_CLIENT_SECRET');
  if (!config.redirectUri) missing.push('SPOTIFY_REDIRECT_URI');
  if (missing.length) {
    throw new Error(`.env 缺少必需项: ${missing.join(', ')}（可参考 .env.example）`);
  }
  if (/\/\/localhost[:/]/.test(config.redirectUri)) {
    throw new Error('Spotify 已不接受 localhost 字面量，请把 SPOTIFY_REDIRECT_URI 改为 127.0.0.1');
  }
}
