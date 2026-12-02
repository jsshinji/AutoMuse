/* TAN Spotify Previewer — 播放调度器
 *
 * 状态机：
 *   IDLE → TRANSFER → [ TRACK_START → SEG(0..n) → TRACK_END → GAP(3s) ]* → DONE
 * 片段推进靠 player.seek()（本地，省一次网络往返），段落结束以实际播放位置为准，
 * 因此用户中途暂停不会把段落算超时。
 */

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fmt = (ms) => {
  if (!Number.isFinite(ms) || ms < 0) return '—';
  const total = Math.round(ms / 1000);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
};

/** 带本地时区偏移的 ISO 时间戳，与后端 logger.isoLocal 保持一致 */
function isoLocal(date = new Date()) {
  const offsetMin = -date.getTimezoneOffset();
  const sign = offsetMin >= 0 ? '+' : '-';
  const pad = (n) => String(Math.floor(Math.abs(n))).padStart(2, '0');
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return `${local.toISOString().slice(0, -1)}${sign}${pad(offsetMin / 60)}:${pad(offsetMin % 60)}`;
}

async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(path, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  const payload = text ? JSON.parse(text) : null;
  if (!res.ok) {
    throw Object.assign(new Error(payload?.error ?? `HTTP ${res.status}`), {
      status: res.status,
      reason: payload?.reason ?? null,
    });
  }
  return payload;
}

// ---------------------------------------------------------------- 日志上报
// 播放不能被日志阻塞：失败留在队列里重试。
const logQueue = [];
let flushPromise = null;

function logEvent(event) {
  logQueue.push({ ts: isoLocal(), ...event });
  flushLogs();
}

/** 已有刷新在跑就复用它的 promise，这样 await 才真的等得到 */
function flushLogs() {
  if (flushPromise) return flushPromise;
  if (logQueue.length === 0) return Promise.resolve();

  flushPromise = (async () => {
    try {
      while (logQueue.length) {
        const batch = logQueue.slice(0, 20);
        await api('/v1/log', { method: 'POST', body: { events: batch } });
        logQueue.splice(0, batch.length);
      }
      refreshLogTail();
    } catch {
      await sleep(2000); // 后端暂时不可用，稍后再试
    }
  })().finally(() => {
    flushPromise = null;
  });

  return flushPromise;
}

/**
 * 等队列真正排空再继续。结束会话前必须调它：
 * 否则 /v1/session/end 会赶在迟到的事件之前落地，那些事件就会另起一个新会话。
 */
async function drainLogs(maxRounds = 10) {
  for (let round = 0; round < maxRounds && logQueue.length; round++) {
    await flushLogs();
  }
}
setInterval(flushLogs, 3000);

// ---------------------------------------------------------------- 状态
const state = {
  player: null,
  deviceId: null,
  library: [], // 本地曲库全部曲目（含已移除的）
  queue: [],   // 本次要播的，由 buildQueue() 按模式从 library 里挑
  total: 0,
  index: 0,
  authorized: false,
  progress: null, // 后端断点 { index, track_id }
  running: false,
  paused: false,
  skipRequested: false,
  stopRequested: false,
  config: { interTrackPauseMs: 3000, interSegmentGapMs: 0 },
  stats: { played: 0, skipped: 0 },
};

// ---------------------------------------------------------------- UI
function setSetupLog(lines) {
  const el = $('setupLog');
  el.hidden = lines.length === 0;
  el.textContent = lines.join('\n');
  el.scrollTop = el.scrollHeight;
}

function renderDots(count, activeIndex) {
  $('segDots').innerHTML = Array.from({ length: count }, (_, i) => {
    const cls = i < activeIndex ? 'dot done' : i === activeIndex ? 'dot active' : 'dot';
    return `<span class="${cls}"></span>`;
  }).join('');
}

function renderTrack(track) {
  $('queuePos').textContent = state.index + 1;
  $('queueTotal').textContent = state.total;
  $('trackName').textContent = track.name;
  $('trackMeta').textContent = `${track.artists.join(', ')} · ${fmt(track.duration_ms)} · ${track.playlist}`;
  renderDots(track.segments.length, 0);
}

function updateButtons() {
  const ready = Boolean(state.deviceId) && state.queue.length > 0;
  $('startBtn').disabled = !ready || state.running;
  $('pauseBtn').disabled = !state.running;
  $('skipBtn').disabled = !state.running;
  $('stopBtn').disabled = !state.running;
  $('pendingOnlyChk').disabled = state.running;
  // 只采未采集时，待采集集合本身就是断点，下标续播无意义
  $('resumeChk').disabled = state.running || $('pendingOnlyChk').checked;
  $('pauseBtn').textContent = state.paused ? '继续' : '暂停';
}

async function refreshLogTail() {
  try {
    const { lines } = await api('/v1/log/tail?n=40');
    $('logTail').textContent = lines.join('\n');
    $('logTail').scrollTop = $('logTail').scrollHeight;
  } catch { /* 忽略 */ }
}

// ---------------------------------------------------------------- 启动状态
async function loadStatus() {
  const status = await api('/v1/status');
  state.config = status.playback ?? state.config;

  const authEl = $('authStatus');
  state.authorized = status.auth.authorized;
  if (status.auth.authorized) {
    const p = status.auth.profile;
    const premium = p?.product === 'premium';
    authEl.textContent = p
      ? `${p.display_name ?? p.id} · ${p.product}${premium ? '' : '（非 Premium，无法播放）'}`
      : '已授权';
    authEl.className = premium ? 'value ok' : 'value warn';
    $('loginBtn').hidden = false;
    $('loginBtn').textContent = '重新授权';
    $('refreshBtn').disabled = false;
  } else {
    authEl.textContent = '尚未授权';
    authEl.className = 'value warn';
    $('loginBtn').hidden = false;
    $('refreshBtn').disabled = true;
    $('deviceStatus').textContent = '等待授权';
  }

  maybeInitSDK();

  if (status.tracks) {
    const c = status.tracks.counts;
    $('tracksStatus').textContent =
      `${c.total} 首 · 已采集 ${c.collected} · 待采集 ${c.pending}` +
      `${c.removed ? ` · 已移除 ${c.removed}（本地保留）` : ''}` +
      ` · 同步于 ${new Date(status.tracks.generated_at).toLocaleString()}`;
    $('refreshBtn').textContent = '同步曲目';
    await loadQueue();
  } else {
    $('tracksStatus').textContent = '还没有缓存，请先抓取';
  }

  state.progress = status.progress ?? null;
  renderResumeLabel();
  if (status.session) $('logFile').textContent = status.session.text;

  updateButtons();
  return status;
}

async function loadQueue() {
  const data = await api('/v1/tracks');
  state.library = data.tracks;
  // 播放中不动队列：runQueue 正按下标遍历它，中途换掉会跳曲。停下后会再 loadStatus 一次。
  if (!state.running) buildQueue();
}

const inSource = (t) => !t.sync?.removed_at;

/** 按模式挑出要播的曲目。已从歌单移除的两种模式下都不播，只在本地留档。 */
function buildQueue() {
  const pendingOnly = $('pendingOnlyChk').checked;
  state.queue = state.library.filter((t) => inSource(t) && !(pendingOnly && t.collected_at));
  state.total = state.queue.length;
  $('queueTotal').textContent = state.total;
  if (!state.running) {
    $('trackMeta').textContent =
      state.total > 0 ? '点击「开始播放」' : pendingOnly ? '没有待采集的曲目，先「同步曲目」看看有没有新增' : '曲库为空';
  }
  renderResumeLabel();
  updateButtons();
}

/** 断点优先按 track_id 找：曲库增删后下标会漂 */
function resumeIndex() {
  const p = state.progress;
  if (!p) return 0;
  const byId = p.track_id ? state.queue.findIndex((t) => t.id === p.track_id) : -1;
  if (byId >= 0) return byId;
  return Math.min(p.index ?? 0, Math.max(state.queue.length - 1, 0));
}

function renderResumeLabel() {
  const i = resumeIndex();
  $('resumeLabel').textContent = i > 0 ? `从断点继续（第 ${i + 1} 首）` : '从断点继续';
}

$('pendingOnlyChk').addEventListener('change', () => {
  try { localStorage.setItem('pendingOnly', $('pendingOnlyChk').checked ? '1' : '0'); } catch { /* 隐私模式 */ }
  buildQueue();
});
try {
  if (localStorage.getItem('pendingOnly') === '0') $('pendingOnlyChk').checked = false;
} catch { /* 隐私模式 */ }

// ---------------------------------------------------------------- 抓取曲目
$('refreshBtn').addEventListener('click', () => {
  const btn = $('refreshBtn');
  btn.disabled = true;
  btn.textContent = '抓取中…';
  const lines = [];
  const es = new EventSource('/v1/tracks/refresh');

  es.addEventListener('progress', (e) => {
    lines.push(JSON.parse(e.data).message);
    setSetupLog(lines.slice(-12));
  });
  es.addEventListener('done', async (e) => {
    const d = JSON.parse(e.data);
    const s = d.skipped ?? {};
    const reasons = Object.entries(s).filter(([, n]) => n > 0).map(([k, n]) => `${k}:${n}`).join(' ');
    lines.push(`✔ 本次拉到 ${d.fetched} 首可播曲目${reasons ? `（已跳过 ${reasons}）` : ''}`);
    lines.push(
      `  新增 ${d.added} · 移除 ${d.removed}（本地保留）· 重新出现 ${d.restored} → 待采集 ${d.counts.pending} 首`,
    );
    if (d.failed_playlists?.length) lines.push(`⚠ ${d.failed_playlists.length} 个歌单抓取失败，其中的曲目不判为移除`);
    if (d.product !== 'premium') lines.push('⚠ 当前账号不是 Premium，Web Playback SDK 无法播放');
    setSetupLog(lines.slice(-12));
    es.close();
    btn.disabled = false;
    await loadStatus();
  });
  es.addEventListener('failed', (e) => {
    lines.push(`✖ 抓取失败：${JSON.parse(e.data).message}`);
    setSetupLog(lines.slice(-12));
    es.close();
    btn.disabled = false;
    btn.textContent = '重试抓取';
  });
  es.onerror = () => {
    es.close();
    btn.disabled = false;
    btn.textContent = '重试抓取';
  };
});

// ---------------------------------------------------------------- SDK
// SDK 就绪与授权完成两件事都齐了才连接，否则 getOAuthToken 会白白失败一次
let sdkLoaded = false;
let sdkStarted = false;

function maybeInitSDK() {
  if (sdkStarted || !sdkLoaded || !state.authorized) return;
  sdkStarted = true;
  initSDK();
}

function initSDK() {
  $('deviceStatus').textContent = '连接中…';
  const player = new Spotify.Player({
    name: 'TAN Previewer',
    getOAuthToken: (cb) => {
      api('/v1/spotify/token')
        .then((d) => cb(d.access_token))
        .catch((err) => {
          $('deviceStatus').textContent = `取 token 失败：${err.message}`;
          $('deviceStatus').className = 'value warn';
        });
    },
    volume: 0.8,
  });
  state.player = player;

  player.addListener('ready', async ({ device_id }) => {
    state.deviceId = device_id;
    $('deviceStatus').textContent = `已就绪（${device_id.slice(0, 8)}…）`;
    $('deviceStatus').className = 'value ok';
    updateButtons();
  });

  player.addListener('not_ready', () => {
    state.deviceId = null;
    $('deviceStatus').textContent = '设备离线';
    $('deviceStatus').className = 'value warn';
    updateButtons();
  });

  for (const evt of ['initialization_error', 'authentication_error', 'account_error', 'playback_error']) {
    player.addListener(evt, ({ message }) => {
      const hint = evt === 'account_error' ? '（通常意味着账号不是 Premium）' : '';
      $('deviceStatus').textContent = `${evt}: ${message}${hint}`;
      $('deviceStatus').className = 'value warn';
      logEvent({ event: 'error', source: evt, message });
    });
  }

  player.addListener('autoplay_failed', () => {
    logEvent({ event: 'error', source: 'autoplay_failed', message: '浏览器拦截了自动播放' });
  });

  player.connect();
}

if (window.Spotify) {
  sdkLoaded = true;
  maybeInitSDK();
} else {
  window.onSpotifyWebPlaybackSDKReady = () => {
    sdkLoaded = true;
    maybeInitSDK();
  };
}

// ---------------------------------------------------------------- 播放循环

/**
 * 等到实际播放位置进入目标片段（seek/play 生效），最多等 timeoutMs。
 *
 * 容差只给 200ms：SDK 在收到 Web API 的 play 之后，上报位置会滞后真实播放一段时间，
 * 容差放大多少，第一段就会多播多少（曾用 1500ms，实测第一段播成 11.5s）。
 * 收窄之后，起止两端的滞后量相等、互相抵消，段长就稳定在 10s。
 */
async function waitForSeek(seg, timeoutMs = 8000) {
  const deadline = performance.now() + timeoutMs;
  while (performance.now() < deadline) {
    if (state.stopRequested || state.skipRequested) return false;
    const st = await state.player.getCurrentState();
    if (st && st.position >= seg.start_ms - 200 && st.position < seg.end_ms) return true;
    await sleep(120);
  }
  return false;
}

/**
 * 播完一个片段。以实际播放位置判断结束，暂停期间不消耗超时预算，
 * 因此用户暂停多久都不会导致片段被提前判定结束。
 */
async function playSegment(seg) {
  const span = seg.end_ms - seg.start_ms;
  const startedAt = performance.now();
  let budget = span * 3 + 15000; // 安全阀：防止位置永远不推进时卡死
  let last = performance.now();
  let lostTicks = 0;
  let position = null;

  const result = (outcome) => ({
    outcome,
    elapsed_ms: Math.round(performance.now() - startedAt),
    end_position_ms: position,
  });

  for (;;) {
    if (state.stopRequested || state.skipRequested) return result('interrupted');

    const st = await state.player.getCurrentState();
    if (!st) {
      // 播放权被别的设备抢走了
      if (++lostTicks > 15) return result('device_lost');
    } else {
      lostTicks = 0;
      position = st.position;
      const played = Math.min(Math.max(st.position - seg.start_ms, 0), span);
      $('segBar').style.width = `${(played / span) * 100}%`;
      $('segTime').textContent = `${fmt(played)} / ${fmt(span)}`;
      $('trackTime').textContent = `${fmt(st.position)} / ${fmt(st.duration)}`;
      if (st.position >= seg.end_ms) return result('ok');
    }

    await sleep(200);
    const now = performance.now();
    if (!state.paused) budget -= now - last;
    last = now;
    if (budget <= 0) return result('timeout');
  }
}

/** 播完一首歌的全部片段 */
async function playTrack(track) {
  for (let s = 0; s < track.segments.length; s++) {
    if (state.stopRequested || state.skipRequested) return 'interrupted';
    const seg = track.segments[s];
    renderDots(track.segments.length, s);

    if (s === 0) {
      await api('/v1/player/play', {
        method: 'PUT',
        body: { device_id: state.deviceId, uri: track.uri, position_ms: seg.start_ms },
      });
    } else {
      if (state.config.interSegmentGapMs > 0) {
        await state.player.pause();
        await sleep(state.config.interSegmentGapMs);
        await state.player.resume();
      }
      await state.player.seek(seg.start_ms);
    }

    const seeked = await waitForSeek(seg);
    if (!seeked && (state.stopRequested || state.skipRequested)) return 'interrupted';

    logEvent({
      event: 'segment_start',
      index: state.index,
      total: state.total,
      segment_index: s,
      segment_kind: seg.kind,
      start_ms: seg.start_ms,
      end_ms: seg.end_ms,
      track_id: track.id,
      name: track.name,
      artists: track.artists,
    });

    const { outcome, elapsed_ms, end_position_ms } = await playSegment(seg);

    logEvent({
      event: 'segment_end',
      index: state.index,
      segment_index: s,
      start_ms: seg.start_ms,
      end_ms: seg.end_ms,
      outcome,
      elapsed_ms,                       // 实测段长，应接近 end_ms - start_ms
      end_position_ms,                  // 判定结束时的真实播放位置
      drift_ms: elapsed_ms - (seg.end_ms - seg.start_ms),
      track_id: track.id,
      name: track.name,
    });

    if (outcome === 'device_lost') return 'device_lost';
    if (outcome === 'interrupted') return 'interrupted';
  }
  renderDots(track.segments.length, track.segments.length);
  return 'completed';
}

async function runQueue(startIndex) {
  state.running = true;
  state.stopRequested = false;
  state.stats = { played: 0, skipped: 0 };
  updateButtons();

  const session = await api('/v1/session/start', {
    method: 'POST',
    body: { total: state.total, start_index: startIndex, device: state.deviceId },
  });
  $('logFile').textContent = session.text;

  try {
    await api('/v1/player/transfer', { method: 'PUT', body: { device_id: state.deviceId } });
  } catch (err) {
    logEvent({ event: 'error', source: 'transfer', message: err.message });
  }

  for (let i = startIndex; i < state.queue.length; i++) {
    if (state.stopRequested) break;
    state.index = i;
    state.skipRequested = false;
    const track = state.queue[i];
    renderTrack(track);
    api('/v1/progress', { method: 'POST', body: { index: i, track_id: track.id } }).catch(() => {});

    logEvent({
      event: 'track_start',
      index: i,
      total: state.total,
      track_id: track.id,
      track_uri: track.uri,
      name: track.name,
      artists: track.artists,
      album: track.album,
      duration_ms: track.duration_ms,
      playlist: track.playlist,
      segments: track.segments.map((s) => [s.start_ms, s.end_ms]),
    });

    let outcome;
    try {
      outcome = await playTrack(track);
    } catch (err) {
      outcome = 'error';
      logEvent({
        event: 'track_skipped',
        index: i,
        total: state.total,
        track_id: track.id,
        name: track.name,
        artists: track.artists,
        reason: `${err.reason ?? ''}${err.reason ? ' / ' : ''}${err.message}`,
      });
    }

    if (outcome === 'device_lost') {
      // 播放权被抢走：尝试夺回，失败就停下，避免空转整张列表
      logEvent({ event: 'error', source: 'device_lost', message: '播放设备失联，尝试重新接管' });
      try {
        await api('/v1/player/transfer', { method: 'PUT', body: { device_id: state.deviceId } });
      } catch {
        logEvent({ event: 'error', source: 'device_lost', message: '重新接管失败，已停止' });
        break;
      }
    }

    if (outcome === 'completed') state.stats.played++;
    else if (outcome !== 'error') state.stats.skipped++;

    if (outcome === 'completed' || outcome === 'interrupted') {
      logEvent({
        event: 'track_end',
        index: i,
        total: state.total,
        track_id: track.id,
        name: track.name,
        artists: track.artists,
        outcome,
      });
    }

    if (state.stopRequested) break;

    // 曲间停顿
    await state.player.pause().catch(() => {});
    state.paused = false;
    updateButtons();
    await sleep(state.config.interTrackPauseMs);
  }

  await state.player.pause().catch(() => {});
  const finishedAll = !state.stopRequested && state.index >= state.queue.length - 1;
  // session_end 由后端在 /v1/session/end 里写（它还能带上各事件计数），
  // 这里只负责把剩余事件排空，不要重复记一条。
  await drainLogs();
  await api('/v1/session/end', {
    method: 'POST',
    body: { played: state.stats.played, skipped: state.stats.skipped, last_index: state.index, finished: finishedAll },
  }).catch(() => {});

  if (finishedAll) await api('/v1/progress', { method: 'POST', body: { index: 0 } }).catch(() => {});

  state.running = false;
  state.paused = false;
  // 重新拉曲库：刚播完的已被后端登记为已采集，待采集列表要跟着缩
  await loadStatus().catch(() => updateButtons());
  $('trackMeta').textContent = finishedAll
    ? `播放完毕 · 共 ${state.stats.played} 首`
    : `已停止 · 播放 ${state.stats.played} 首`;
  refreshLogTail();
}

// ---------------------------------------------------------------- 控件
$('startBtn').addEventListener('click', async () => {
  $('startBtn').disabled = true;
  try {
    // 必须在用户手势里激活，否则浏览器会拦截首次播放
    if (typeof state.player?.activateElement === 'function') await state.player.activateElement();
  } catch { /* 旧版 SDK 没有这个方法，忽略 */ }

  let startIndex = 0;
  if ($('resumeChk').checked && !$('pendingOnlyChk').checked) {
    state.progress = await api('/v1/progress').catch(() => null);
    startIndex = resumeIndex();
  }
  runQueue(startIndex).catch((err) => {
    logEvent({ event: 'error', source: 'run', message: err.message });
    state.running = false;
    updateButtons();
  });
});

$('pauseBtn').addEventListener('click', async () => {
  if (state.paused) {
    await state.player.resume();
    state.paused = false;
  } else {
    await state.player.pause();
    state.paused = true;
  }
  logEvent({ event: state.paused ? 'user_pause' : 'user_resume', index: state.index });
  updateButtons();
});

$('skipBtn').addEventListener('click', () => {
  state.skipRequested = true;
  logEvent({ event: 'user_skip', index: state.index, track_id: state.queue[state.index]?.id, name: state.queue[state.index]?.name });
});

$('stopBtn').addEventListener('click', () => {
  state.stopRequested = true;
  state.skipRequested = true;
});

window.addEventListener('beforeunload', () => {
  if (state.running) navigator.sendBeacon('/v1/session/end', JSON.stringify({ reason: 'page_closed', last_index: state.index }));
});

// ---------------------------------------------------------------- 启动
loadStatus().catch((err) => {
  $('authStatus').textContent = `后端异常：${err.message}`;
  $('authStatus').className = 'value warn';
});
setInterval(() => { if (state.running) refreshLogTail(); }, 5000);
