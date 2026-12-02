import { config } from './config.mjs';
import { getAccessToken } from './auth.mjs';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export class SpotifyApiError extends Error {
  constructor(status, body, url) {
    const detail = body?.error?.message ?? body?.error ?? (typeof body === 'string' ? body : '');
    super(`Spotify API ${status} ${url}${detail ? ` — ${detail}` : ''}`);
    this.name = 'SpotifyApiError';
    this.status = status;
    this.body = body;
    this.reason = body?.error?.reason ?? null;
  }
}

function buildUrl(path, query) {
  const url = path.startsWith('http') ? new URL(path) : new URL(config.apiBase + path);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) url.searchParams.set(key, String(value));
  }
  return url.toString();
}

/**
 * 带鉴权的 Spotify API 请求。
 * - 429：遵守 Retry-After 退避
 * - 5xx：指数退避重试
 * - 401：强制刷新 token 后重试一次
 * - 204：返回 null
 */
export async function api(path, { method = 'GET', query, body, maxRetries = 4 } = {}) {
  const url = buildUrl(path, query);
  let attempt = 0;
  let refreshed = false;

  for (;;) {
    const token = await getAccessToken();
    const res = await fetch(url, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });

    if (res.status === 204 || res.status === 202) return null;

    if (res.ok) {
      const text = await res.text();
      if (!text) return null;
      return JSON.parse(text);
    }

    const raw = await res.text();
    let parsed;
    try {
      parsed = raw ? JSON.parse(raw) : null;
    } catch {
      parsed = raw;
    }

    if (res.status === 401 && !refreshed) {
      refreshed = true;
      await getAccessToken({ force: true });
      continue;
    }

    if (res.status === 429 && attempt < maxRetries) {
      const retryAfter = Number(res.headers.get('retry-after') ?? 1);
      const waitMs = (Number.isFinite(retryAfter) ? retryAfter : 1) * 1000 + 250;
      console.warn(`[spotify] 429 限流，等待 ${waitMs}ms 后重试 — ${url}`);
      await sleep(waitMs);
      attempt++;
      continue;
    }

    if (res.status >= 500 && attempt < maxRetries) {
      const waitMs = 500 * 2 ** attempt;
      console.warn(`[spotify] ${res.status}，${waitMs}ms 后重试 — ${url}`);
      await sleep(waitMs);
      attempt++;
      continue;
    }

    throw new SpotifyApiError(res.status, parsed, url);
  }
}

/** 分页迭代器：自动跟随 next，逐条吐出 items。 */
export async function* paginate(path, { query, fields, pageSize = 50 } = {}) {
  let next = buildUrl(path, { limit: pageSize, ...(fields ? { fields } : {}), ...query });
  while (next) {
    const page = await api(next);
    if (!page) return;
    for (const item of page.items ?? []) yield item;
    next = page.next;
  }
}

export async function collectAll(path, options) {
  const out = [];
  for await (const item of paginate(path, options)) out.push(item);
  return out;
}

export const getMe = () => api('/me');
