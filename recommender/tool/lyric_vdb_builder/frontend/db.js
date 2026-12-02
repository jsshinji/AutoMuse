const dbStatusEl = document.getElementById("db-status");
const dbOutputEl = document.getElementById("db-output");
const dbPreviewEl = document.getElementById("db-preview");
const lyricsChunksPreviewEl = document.getElementById("lyrics-chunks-preview");
const dbWriteBtn = document.getElementById("btn-db-write");
const dbWriteSavedTracksBtn = document.getElementById("btn-db-write-saved-tracks");
const dbWriteLyricsBtn = document.getElementById("btn-db-write-lyrics");
const dbBuildLyricsChunksBtn = document.getElementById("btn-db-build-lyrics-chunks");
const dbPreviewBtn = document.getElementById("btn-db-preview");
const dbLyricsChunksCheckBtn = document.getElementById("btn-db-lyrics-chunks-check");

function printDb(label, payload) {
  const text = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
  dbOutputEl.value = `[${new Date().toLocaleString()}] ${label}\n${text}\n`;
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

dbWriteBtn.addEventListener("click", async () => {
  dbStatusEl.textContent = "Writing playlists and playlist items into main DB...";
  try {
    const data = await requestJson("/api/db/write-playlists", { method: "POST" });
    dbStatusEl.textContent = "Write completed.";
    printDb("db/write-playlists", data);
  } catch (err) {
    dbStatusEl.textContent = "Write failed.";
    printDb("db/write-playlists error", String(err));
  }
});

dbWriteSavedTracksBtn.addEventListener("click", async () => {
  dbStatusEl.textContent = "Writing saved tracks into main DB...";
  try {
    const data = await requestJson("/api/db/write-saved-tracks", { method: "POST" });
    dbStatusEl.textContent = "Saved tracks write completed.";
    printDb("db/write-saved-tracks", data);
  } catch (err) {
    dbStatusEl.textContent = "Saved tracks write failed.";
    printDb("db/write-saved-tracks error", String(err));
  }
});

dbWriteLyricsBtn.addEventListener("click", async () => {
  dbStatusEl.textContent = "Searching LRCLIB and writing plainLyrics into main DB...";
  try {
    const data = await requestJson("/api/db/write-lyrics", { method: "POST" });
    dbStatusEl.textContent = "Lyrics write completed.";
    printDb("db/write-lyrics", data);
  } catch (err) {
    dbStatusEl.textContent = "Lyrics write failed.";
    printDb("db/write-lyrics error", String(err));
  }
});

dbBuildLyricsChunksBtn.addEventListener("click", async () => {
  dbStatusEl.textContent = "Building lyrics chunks from main DB lyrics...";
  try {
    const data = await requestJson("/api/db/build-lyrics-chunks", { method: "POST" });
    dbStatusEl.textContent = "Lyrics chunks build completed.";
    printDb("db/build-lyrics-chunks", data);
  } catch (err) {
    dbStatusEl.textContent = "Lyrics chunks build failed.";
    printDb("db/build-lyrics-chunks error", String(err));
  }
});

dbPreviewBtn.addEventListener("click", async () => {
  dbStatusEl.textContent = "Loading main DB preview...";
  try {
    const data = await requestJson("/api/db/preview");
    dbStatusEl.textContent = "Preview loaded.";
    dbPreviewEl.textContent = JSON.stringify(data.preview, null, 2);
    printDb("db/preview", {
      counts: data.preview?.counts || {},
      lrclib_status_counts: data.preview?.lrclib_status_counts || {},
    });
  } catch (err) {
    dbStatusEl.textContent = "Preview failed.";
    dbPreviewEl.textContent = "Failed to load preview.";
    printDb("db/preview error", String(err));
  }
});

dbLyricsChunksCheckBtn.addEventListener("click", async () => {
  dbStatusEl.textContent = "Loading lyrics_chunks preview...";
  lyricsChunksPreviewEl.textContent = "Loading top 25 lyrics_chunks rows...";
  try {
    const data = await requestJson("/api/db/lyrics-chunks-preview?limit=25");
    dbStatusEl.textContent = "lyrics_chunks preview loaded.";
    lyricsChunksPreviewEl.textContent = JSON.stringify(data.preview, null, 2);
    printDb("db/lyrics-chunks-preview", {
      limit: data.preview?.limit || 25,
      rows_returned: Array.isArray(data.preview?.rows) ? data.preview.rows.length : 0,
    });
  } catch (err) {
    dbStatusEl.textContent = "lyrics_chunks preview failed.";
    lyricsChunksPreviewEl.textContent = "Failed to load lyrics_chunks preview.";
    printDb("db/lyrics-chunks-preview error", String(err));
  }
});
