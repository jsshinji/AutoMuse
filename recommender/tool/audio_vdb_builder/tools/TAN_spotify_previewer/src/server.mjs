import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { join, normalize, extname } from 'node:path';
import { config, validateConfig, ensureDirs } from './config.mjs';
import { buildAuthorizeUrl, handleCallback, getAccessToken, authState, rememberProfile, tokenExpiryMs } from './auth.mjs';
import { api, getMe, SpotifyApiError } from './spotify.mjs';
import { collectTracks, readProgress, writeProgress } from './collect.mjs';
import { readLibrary, countTracks, markCollected } from './library.mjs';
import * as log from './logger.mjs';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
};

const json = (res, status, payload) => {
  const body = JSON.stringify(payload);
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(body);
};

async function readBody(req) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  if (!chunks.length) return {};
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw Object.assign(new Error('请求体不是合法 JSON'), { status: 400 });
  }
}

async function serveStatic(res, pathname) {
  const rel = pathname === '/' ? 'index.html' : normalize(pathname).replace(/^([/\\])+/, '');
  const file = join(config.paths.public, rel);
  // 防目录穿越
  if (!file.startsWith(config.paths.public) || !existsSync(file)) {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    return res.end('404 Not Found');
  }
  const body = await readFile(file);
  res.writeHead(200, { 'Content-Type': MIME[extname(file)] ?? 'application/octet-stream', 'Cache-Control': 'no-store' });
  res.end(body);
}

function htmlPage(title, body) {
  return `<!doctype html><meta charset="utf-8"><title>${title}</title>
<body style="font:14px/1.6 system-ui;max-width:40rem;margin:4rem auto;padding:0 1rem">${body}</body>`;
}

const routes = {
  // ---------- 授权 ----------
  'GET /v1/spotify/login': (req, res) => {
    res.writeHead(302, { Location: buildAuthorizeUrl() });
    res.end();
  },

  'GET /v1/spotify/callback': async (req, res, url) => {
    const error = url.searchParams.get('error');
    if (error) {
      res.writeHead(400, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(htmlPage('授权失败', `<h1>授权失败</h1><p>Spotify 返回：<code>${error}</code></p><p><a href="/">返回</a></p>`));
    }
    try {
      await handleCallback({ code: url.searchParams.get('code'), state: url.searchParams.get('state') });
      const me = await getMe();
      rememberProfile({ id: me.id, display_name: me.display_name, product: me.product, country: me.country });
      res.writeHead(302, { Location: '/' });
      res.end();
    } catch (err) {
      res.writeHead(400, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(htmlPage('授权失败', `<h1>授权失败</h1><pre>${err.message}</pre><p><a href="/v1/spotify/login">重试</a></p>`));
    }
  },

  // SDK 用：短期 access token，后端负责刷新
  'GET /v1/spotify/token': async (req, res) => {
    const access_token = await getAccessToken();
    json(res, 200, { access_token, expires_at: tokenExpiryMs() });
  },

  // ---------- 状态 ----------
  'GET /v1/status': async (req, res) => {
    const cached = readLibrary();
    json(res, 200, {
      auth: authState(),
      tracks: cached
        ? {
            total: cached.tracks.length,
            counts: countTracks(cached.tracks),
            last_sync: cached.last_sync ?? null,
            generated_at: cached.generated_at,
            skipped: cached.skipped,
            playlists: cached.playlists,
          }
        : null,
      progress: readProgress(),
      session: log.sessionInfo(),
      playback: config.playback,
    });
  },

  // ---------- 曲目 ----------
  // SSE：抓取过程实时回传进度
  'GET /v1/tracks/refresh': async (req, res) => {
    res.writeHead(200, {
      'Content-Type': 'text/event-stream; charset=utf-8',
      'Cache-Control': 'no-store',
      Connection: 'keep-alive',
    });
    const send = (event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
    try {
      const result = await collectTracks({ onProgress: (message) => send('progress', { message }) });
      send('done', {
        total: result.total,
        fetched: result.fetched,
        counts: result.counts,
        added: result.diff.added.length,
        removed: result.diff.removed.length,
        restored: result.diff.restored.length,
        skipped: result.skipped,
        failed_playlists: result.failed_playlists,
        product: result.product,
      });
    } catch (err) {
      send('failed', { message: err.message });
    }
    res.end();
  },

  'GET /v1/tracks': (req, res) => {
    const cached = readLibrary();
    if (!cached) return json(res, 404, { error: '还没有曲目缓存，请先抓取' });
    json(res, 200, cached);
  },

  // ---------- 播放控制（token 留在后端）----------
  'PUT /v1/player/transfer': async (req, res) => {
    const { device_id } = await readBody(req);
    if (!device_id) throw Object.assign(new Error('缺少 device_id'), { status: 400 });
    await api('/me/player', { method: 'PUT', body: { device_ids: [device_id], play: false } });
    json(res, 200, { ok: true });
  },

  'PUT /v1/player/play': async (req, res) => {
    const { device_id, uri, position_ms = 0 } = await readBody(req);
    if (!uri) throw Object.assign(new Error('缺少 uri'), { status: 400 });
    await api('/me/player/play', {
      method: 'PUT',
      query: device_id ? { device_id } : undefined,
      body: { uris: [uri], position_ms: Math.round(position_ms) },
    });
    json(res, 200, { ok: true });
  },

  'PUT /v1/player/pause': async (req, res) => {
    const { device_id } = await readBody(req);
    try {
      await api('/me/player/pause', { method: 'PUT', query: device_id ? { device_id } : undefined });
    } catch (err) {
      // 已经是暂停状态时 Spotify 会返回 403，视为成功
      if (!(err instanceof SpotifyApiError && err.status === 403)) throw err;
    }
    json(res, 200, { ok: true });
  },

  // ---------- 日志 ----------
  'POST /v1/session/start': async (req, res) => {
    const meta = await readBody(req);
    json(res, 200, log.startSession(meta));
  },

  'POST /v1/session/end': async (req, res) => {
    const summary = await readBody(req);
    json(res, 200, log.endSession(summary) ?? { ok: true });
  },

  'POST /v1/log': async (req, res) => {
    const body = await readBody(req);
    const events = Array.isArray(body.events) ? body.events : [body];
    const written = events.filter((e) => e?.event).map((e) => log.append(e));
    // 有曲目播完就按本会话日志核对一遍，完整的登记为已采集（判据见 library.completedFromEvents）
    // 登记失败不能让本请求失败：事件已落盘，前端一重试就会重复写日志。日志在，事后补登即可。
    const session = log.sessionInfo();
    let collected = [];
    if (session && written.some((e) => e.event === 'track_end' && e.outcome === 'completed')) {
      try {
        collected = markCollected(session.jsonl);
      } catch (err) {
        console.error(`[server] 登记已采集失败：${err.message}`);
      }
    }
    json(res, 200, { written: written.length, session: session?.id ?? null, collected });
  },

  'GET /v1/log/tail': (req, res, url) => {
    json(res, 200, { lines: log.tail(Number(url.searchParams.get('n')) || 30) });
  },

  // ---------- 断点 ----------
  'GET /v1/progress': (req, res) => json(res, 200, readProgress()),
  'POST /v1/progress': async (req, res) => {
    const { index, track_id = null } = await readBody(req);
    json(res, 200, writeProgress(index, track_id));
  },
};

const server = createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host ?? '127.0.0.1'}`);
  const handler = routes[`${req.method} ${url.pathname}`];

  try {
    if (handler) return await handler(req, res, url);
    if (req.method === 'GET') return await serveStatic(res, url.pathname);
    json(res, 405, { error: 'Method Not Allowed' });
  } catch (err) {
    if (res.headersSent) return res.end();
    const status = err.status ?? (err instanceof SpotifyApiError ? err.status : 500);
    console.error(`[server] ${req.method} ${url.pathname} → ${status}: ${err.message}`);
    json(res, status, {
      error: err.message,
      code: err.code ?? null,
      reason: err instanceof SpotifyApiError ? err.reason : null,
    });
  }
});

try {
  validateConfig();
  ensureDirs();
} catch (err) {
  console.error(`\n配置错误：${err.message}\n`);
  process.exit(1);
}

server.listen(config.port, '127.0.0.1', () => {
  const base = `http://127.0.0.1:${config.port}`;
  console.log(`\n  TAN Spotify Previewer  →  ${base}`);
  console.log(`  片段规则：中心 ${config.segments.centers.map((c) => c.toFixed(3)).join(' / ')}，±${config.segments.halfWidthMs / 1000}s，曲间停顿 ${config.playback.interTrackPauseMs / 1000}s`);
  console.log(`  ${authState().authorized ? '已授权，直接打开页面即可' : `尚未授权：先访问 ${base}/v1/spotify/login`}\n`);
});
