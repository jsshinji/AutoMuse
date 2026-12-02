const statusEl = document.getElementById("spotify-status");
const outputEl = document.getElementById("output");
const playlistsListEl = document.getElementById("playlists-list");
const playlistItemsListEl = document.getElementById("playlist-items-list");
const songsOutputEl = document.getElementById("songs-output");
const lrclibResponseOutputEl = document.getElementById("lrclib-response-output");
const loginBtn = document.getElementById("btn-login");
const refreshBtn = document.getElementById("btn-refresh");
const playlistItemsBtn = document.getElementById("btn-playlist-items");
const searchWriteLyricsBtn = document.getElementById("btn-search-write-lyrics");
const lyricsLimitInput = document.getElementById("lyrics-limit");
const lyricsLimitValueEl = document.getElementById("lyrics-limit-value");
const PLAYLISTS_ENDPOINT = "/api/spotify/playlists";
const MAX_PLAYLISTS_FOR_ITEMS = 10;
let cachedPlaylists = [];
let cachedSongsWithoutLyrics = [];

function print(label, payload) {
  const text = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
  outputEl.value = `[${new Date().toLocaleString()}] ${label}\n${text}\n`;
}

function formatStatus(data) {
  if (!data.configured) {
    return "Spotify client is not configured. Please set .env first.";
  }
  if (!data.authorized) {
    return "Not authorized";
  }
  if (!data.expires_at) {
    return "Authorized (no expiry returned)";
  }
  const expireText = new Date(data.expires_at * 1000).toLocaleString();
  return `Authorized (expires at: ${expireText})`;
}

function renderPlaylists(payload) {
  const items = Array.isArray(payload?.items) ? payload.items : [];
  cachedPlaylists = items;
  playlistsListEl.innerHTML = "";

  if (!items.length) {
    const emptyLi = document.createElement("li");
    emptyLi.className = "playlist-empty";
    emptyLi.textContent = "No playlists returned.";
    playlistsListEl.appendChild(emptyLi);
    return;
  }

  items.forEach((playlist, index) => {
    const name = playlist?.name || `playlist_${index + 1}`;
    const href = playlist?.href || playlist?.external_urls?.spotify || "";

    const li = document.createElement("li");
    const nameEl = document.createElement("strong");
    nameEl.textContent = name;
    li.appendChild(nameEl);

    if (href) {
      li.appendChild(document.createTextNode(" - "));
      const link = document.createElement("a");
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = href;
      li.appendChild(link);
    }

    playlistsListEl.appendChild(li);
  });
}

function setPlaylistItemsMessage(message) {
  playlistItemsListEl.innerHTML = "";
  const li = document.createElement("li");
  li.className = "playlist-empty";
  li.textContent = message;
  playlistItemsListEl.appendChild(li);
}

function extractPlaylistId(playlist) {
  if (playlist?.id) {
    return playlist.id;
  }

  const sources = [playlist?.href, playlist?.uri, playlist?.external_urls?.spotify].filter(Boolean);
  for (const source of sources) {
    const fromApiUrl = source.match(/\/playlists\/([a-zA-Z0-9]+)(?:\/|$)/);
    if (fromApiUrl?.[1]) {
      return fromApiUrl[1];
    }
    const fromWebUrl = source.match(/playlist\/([a-zA-Z0-9]+)(?:\?|$)/);
    if (fromWebUrl?.[1]) {
      return fromWebUrl[1];
    }
  }

  return "";
}

function renderPlaylistItems(rows) {
  playlistItemsListEl.innerHTML = "";
  if (!rows.length) {
    setPlaylistItemsMessage("No playlist items returned.");
    return;
  }

  rows.forEach((row) => {
    const li = document.createElement("li");
    const trackName = row.trackName || "unknown track";
    const playlistName = row.playlistName || "unknown playlist";
    const href = row.href || "";

    const title = document.createElement("strong");
    title.textContent = `[${playlistName}] ${trackName}`;
    li.appendChild(title);

    if (href) {
      li.appendChild(document.createTextNode(" - "));
      const link = document.createElement("a");
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = href;
      li.appendChild(link);
    }

    playlistItemsListEl.appendChild(li);
  });
}

function renderSongsWithoutLyrics(songs) {
  cachedSongsWithoutLyrics = Array.isArray(songs) ? songs : [];
  if (!cachedSongsWithoutLyrics.length) {
    songsOutputEl.value = "No songs without lyrics found.";
    return;
  }

  songsOutputEl.value = cachedSongsWithoutLyrics
    .map((song, index) => {
      const title = song?.title || song?.track_name || "unknown song";
      const artist = song?.primary_artist_text || "unknown artist";
      const album = song?.album_name || "";
      const duration = song?.duration_ms ? ` (${song.duration_ms} ms)` : "";
      const albumPart = album ? ` | album: ${album}` : "";
      return `${index + 1}. ${title} | artist: ${artist}${albumPart}${duration}`;
    })
    .join("\n");
}

async function ensurePlaylistsLoaded() {
  if (cachedPlaylists.length) {
    return cachedPlaylists;
  }
  const payload = await requestJson(PLAYLISTS_ENDPOINT);
  renderPlaylists(payload);
  return cachedPlaylists;
}

async function fetchAllItemsForPlaylist(playlist, market = "JP") {
  const playlistId = extractPlaylistId(playlist);
  if (!playlistId) {
    return [];
  }

  const output = [];
  let offset = 0;
  const limit = 50;
  let guard = 0;

  while (guard < 200) {
    const endpoint = `/api/spotify/playlists/${playlistId}/items?market=${encodeURIComponent(market)}&limit=${limit}&offset=${offset}`;
    const page = await requestJson(endpoint);
    const items = Array.isArray(page?.items) ? page.items : [];

    items.forEach((item) => {
      const media = item?.item || item?.track || item?.episode || {};
      const fallbackName = item?.is_local ? "local file item" : "unknown track";
      output.push({
        playlistName: playlist?.name || "unknown playlist",
        trackName: media?.name || item?.name || fallbackName,
        href: media?.href || media?.external_urls?.spotify || item?.href || "",
      });
    });

    if (!page?.next || !items.length) {
      break;
    }
    offset += limit;
    guard += 1;
  }

  return output;
}

async function requestJson(url, options = {}) {
  const res = await fetch(url, {
    credentials: "include",
    ...options,
  });

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(JSON.stringify(body, null, 2));
  }
  return body;
}

async function refreshStatus() {
  try {
    const data = await requestJson("/auth/spotify/status");
    statusEl.textContent = formatStatus(data);
  } catch (err) {
    statusEl.textContent = `Status read failed: ${String(err)}`;
  }
}

loginBtn.addEventListener("click", () => {
  window.location.href = "/auth/spotify/login";
});

refreshBtn.addEventListener("click", async () => {
  try {
    const data = await requestJson("/auth/spotify/refresh", { method: "POST" });
    print("refresh", data);
    await refreshStatus();
  } catch (err) {
    print("refresh error", String(err));
  }
});

playlistItemsBtn.addEventListener("click", async () => {
  setPlaylistItemsMessage("Loading playlist items...");
  try {
    const playlists = await ensurePlaylistsLoaded();
    const targets = playlists.slice(0, MAX_PLAYLISTS_FOR_ITEMS);
    if (!targets.length) {
      setPlaylistItemsMessage("No playlists available.");
      return;
    }

    const allRows = [];
    for (const playlist of targets) {
      const rows = await fetchAllItemsForPlaylist(playlist, "JP");
      allRows.push(...rows);
    }

    renderPlaylistItems(allRows);
    print("playlists/items", {
      playlist_count: targets.length,
      item_count: allRows.length,
    });
  } catch (err) {
    setPlaylistItemsMessage("Failed to load playlist items.");
    print("playlists/items error", String(err));
  }
});

function getLyricsLimit() {
  const value = Number.parseInt(lyricsLimitInput.value, 10);
  return Math.min(Math.max(Number.isFinite(value) ? value : 10, 1), 50);
}

function syncLyricsLimitLabel() {
  lyricsLimitValueEl.value = String(getLyricsLimit());
}

lyricsLimitInput.addEventListener("input", syncLyricsLimitLabel);
syncLyricsLimitLabel();

searchWriteLyricsBtn.addEventListener("click", async () => {
  const limit = getLyricsLimit();
  songsOutputEl.value = `Searching LRCLIB and writing lyrics into main DB for ${limit} songs...`;
  lrclibResponseOutputEl.value = "Waiting for LRCLIB and DB write result...";
  try {
    const data = await requestJson(`/api/db/write-lyrics?limit=${limit}`, { method: "POST" });
    lrclibResponseOutputEl.value = JSON.stringify(data.results || [], null, 2);
    print(`db/write-lyrics?limit=${limit}`, {
      requested_count: data.requested_count || limit,
      songs_considered: data.songs_considered || 0,
      lyrics_written: data.lyrics_written || 0,
      lyrics_skipped: data.lyrics_skipped || 0,
    });

    const latest = await requestJson("/api/db/songs-without-lyrics?limit=50");
    renderSongsWithoutLyrics(latest.songs || []);
  } catch (err) {
    songsOutputEl.value = "Failed to search and write lyrics.";
    lrclibResponseOutputEl.value = `Failed to search and write lyrics.\n${String(err)}`;
    print(`db/write-lyrics?limit=${limit} error`, String(err));
  }
});

document.querySelectorAll("button[data-endpoint]").forEach((button) => {
  button.addEventListener("click", async () => {
    const endpoint = button.dataset.endpoint;
    try {
      const data = await requestJson(endpoint);
      if (endpoint === PLAYLISTS_ENDPOINT) {
        renderPlaylists(data);
      }
      print(endpoint, data);
    } catch (err) {
      if (endpoint === PLAYLISTS_ENDPOINT) {
        playlistsListEl.innerHTML = '<li class="playlist-empty">Failed to load playlists.</li>';
      }
      print(`${endpoint} error`, String(err));
    }
  });
});

refreshStatus();
