import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import { config } from './config.mjs';

/** 授权请求的 state -> 创建时间，防 CSRF；只存内存，重启即失效。 */
const pendingStates = new Map();
const STATE_TTL_MS = 10 * 60 * 1000;

/** 并发刷新去重：同一时刻只发一个 refresh 请求。 */
let refreshInFlight = null;

let tokens = loadTokens();

function loadTokens() {
  if (!existsSync(config.paths.tokens)) return null;
  try {
    return JSON.parse(readFileSync(config.paths.tokens, 'utf8'));
  } catch {
    console.warn('[auth] token 文件损坏，已忽略；请重新授权');
    return null;
  }
}

function saveTokens(next) {
  tokens = next;
  writeFileSync(config.paths.tokens, JSON.stringify(next, null, 2), 'utf8');
}

function basicAuthHeader() {
  return 'Basic ' + Buffer.from(`${config.clientId}:${config.clientSecret}`).toString('base64');
}

async function tokenRequest(params) {
  const res = await fetch(`${config.accountsBase}/api/token`, {
    method: 'POST',
    headers: {
      Authorization: basicAuthHeader(),
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    body: new URLSearchParams(params).toString(),
  });
  const text = await res.text();
  let payload;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new Error(`Spotify token 接口返回了非 JSON（HTTP ${res.status}）: ${text.slice(0, 200)}`);
  }
  if (!res.ok) {
    const detail = payload.error_description || payload.error || text;
    throw new Error(`Spotify token 接口失败 (HTTP ${res.status}): ${detail}`);
  }
  return payload;
}

export function isAuthorized() {
  return Boolean(tokens?.refresh_token);
}

export function authState() {
  if (!tokens) return { authorized: false };
  return {
    authorized: true,
    scope: tokens.scope,
    expires_at: tokens.expires_at,
    expires_in_s: Math.round((tokens.expires_at - Date.now()) / 1000),
    profile: tokens.profile ?? null,
  };
}

export function buildAuthorizeUrl() {
  const state = randomBytes(16).toString('hex');
  pendingStates.set(state, Date.now());
  // 顺手清理过期 state
  for (const [key, at] of pendingStates) {
    if (Date.now() - at > STATE_TTL_MS) pendingStates.delete(key);
  }
  const params = new URLSearchParams({
    response_type: 'code',
    client_id: config.clientId,
    scope: config.scope,
    redirect_uri: config.redirectUri,
    state,
    // 每次都重新确认，避免 scope 变更后仍沿用旧授权
    show_dialog: 'false',
  });
  return `${config.accountsBase}/authorize?${params.toString()}`;
}

export async function handleCallback({ code, state }) {
  if (!state || !pendingStates.has(state)) {
    throw new Error('state 校验失败，请从 /v1/spotify/login 重新发起授权');
  }
  pendingStates.delete(state);

  const payload = await tokenRequest({
    grant_type: 'authorization_code',
    code,
    redirect_uri: config.redirectUri,
  });

  saveTokens({
    access_token: payload.access_token,
    refresh_token: payload.refresh_token,
    scope: payload.scope,
    token_type: payload.token_type,
    expires_at: Date.now() + payload.expires_in * 1000,
    obtained_at: new Date().toISOString(),
  });
  return tokens;
}

async function refresh() {
  if (!tokens?.refresh_token) {
    throw new Error('尚未授权，请先访问 /v1/spotify/login');
  }
  const payload = await tokenRequest({
    grant_type: 'refresh_token',
    refresh_token: tokens.refresh_token,
  });
  saveTokens({
    ...tokens,
    access_token: payload.access_token,
    // Spotify 有时会下发新的 refresh_token，有则替换
    refresh_token: payload.refresh_token ?? tokens.refresh_token,
    scope: payload.scope ?? tokens.scope,
    expires_at: Date.now() + payload.expires_in * 1000,
    refreshed_at: new Date().toISOString(),
  });
  return tokens;
}

/**
 * 返回可用的 access token，在过期前 60s 自动刷新。
 * 并发调用共享同一个刷新请求。
 */
export async function getAccessToken({ force = false } = {}) {
  if (!tokens?.refresh_token) {
    throw Object.assign(new Error('尚未授权，请先访问 /v1/spotify/login'), {
      code: 'NOT_AUTHORIZED',
      status: 401,
    });
  }
  const stale = force || !tokens.access_token || Date.now() > tokens.expires_at - 60_000;
  if (!stale) return tokens.access_token;

  if (!refreshInFlight) {
    refreshInFlight = refresh().finally(() => {
      refreshInFlight = null;
    });
  }
  await refreshInFlight;
  return tokens.access_token;
}

/** 登录后缓存一次用户信息（主要是为了拿 product 判断 Premium）。 */
export function rememberProfile(profile) {
  if (!tokens) return;
  saveTokens({ ...tokens, profile });
}

export function tokenExpiryMs() {
  return tokens?.expires_at ?? 0;
}
