const vectorDbStatusEl = document.getElementById("vector-db-status");
const vectorDbOutputEl = document.getElementById("vector-db-output");
const vectorDbPreviewEl = document.getElementById("vector-db-preview");
const vectorMainDbPreviewEl = document.getElementById("vector-main-db-preview");
const vectorBuildEmbeddingsBtn = document.getElementById("btn-vector-build-embeddings");
const vectorPreviewBtn = document.getElementById("btn-vector-preview");
const vectorMainDbPreviewBtn = document.getElementById("btn-vector-main-db-preview");
const vectorBatchSizeInput = document.getElementById("vector-batch-size");
const vectorMaxBatchesInput = document.getElementById("vector-max-batches");

function printVectorDb(label, payload) {
  const text = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
  vectorDbOutputEl.value = `[${new Date().toLocaleString()}] ${label}\n${text}\n`;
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

function readPositiveInt(input, fallback, min, max) {
  const value = Number.parseInt(input.value, 10);
  if (!Number.isFinite(value)) {
    return fallback;
  }
  return Math.min(Math.max(value, min), max);
}

vectorBuildEmbeddingsBtn.addEventListener("click", async () => {
  const batchSize = readPositiveInt(vectorBatchSizeInput, 4, 1, 128);
  const maxBatches = readPositiveInt(vectorMaxBatchesInput, 2, 1, 100);
  vectorBatchSizeInput.value = String(batchSize);
  vectorMaxBatchesInput.value = String(maxBatches);
  vectorDbStatusEl.textContent =
    `Building embeddings from music.lyrics_chunks into Chroma... batch-size=${batchSize}, max-batches=${maxBatches}`;
  try {
    const params = new URLSearchParams({
      batch_size: String(batchSize),
      max_batches: String(maxBatches),
    });
    const data = await requestJson(`/api/vector-db/build-embeddings?${params}`, { method: "POST" });
    vectorDbStatusEl.textContent = "Embedding build completed.";
    printVectorDb("vector-db/build-embeddings", {
      batch_size: data.batch_size,
      max_batches: data.max_batches,
      result: data.result || data,
    });
  } catch (err) {
    vectorDbStatusEl.textContent = "Embedding build failed.";
    printVectorDb("vector-db/build-embeddings error", String(err));
  }
});

vectorPreviewBtn.addEventListener("click", async () => {
  vectorDbStatusEl.textContent = "Loading top 25 Chroma records...";
  vectorDbPreviewEl.textContent = "Loading top 25 Chroma records...";
  try {
    const data = await requestJson("/api/vector-db/preview?limit=25");
    vectorDbStatusEl.textContent = "Vector DB preview loaded.";
    vectorDbPreviewEl.textContent = JSON.stringify(data.preview, null, 2);
    printVectorDb("vector-db/preview", {
      collection_name: data.preview?.collection_name || "",
      namespace: data.preview?.namespace || "",
      count: data.preview?.count || 0,
      limit: data.preview?.limit || 25,
    });
  } catch (err) {
    vectorDbStatusEl.textContent = "Vector DB preview failed.";
    vectorDbPreviewEl.textContent = "Failed to load Vector DB preview.";
    printVectorDb("vector-db/preview error", String(err));
  }
});

vectorMainDbPreviewBtn.addEventListener("click", async () => {
  vectorDbStatusEl.textContent = "Loading top 25 main DB embedding rows...";
  vectorMainDbPreviewEl.textContent = "Loading top 25 music.embeddings rows...";
  try {
    const data = await requestJson("/api/vector-db/main-db-preview?limit=25");
    vectorDbStatusEl.textContent = "Main DB reconcile preview loaded.";
    vectorMainDbPreviewEl.textContent = JSON.stringify(data.preview, null, 2);
    printVectorDb("vector-db/main-db-preview", {
      limit: data.preview?.limit || 25,
      rows_returned: Array.isArray(data.preview?.rows) ? data.preview.rows.length : 0,
    });
  } catch (err) {
    vectorDbStatusEl.textContent = "Main DB reconcile preview failed.";
    vectorMainDbPreviewEl.textContent = "Failed to load main DB reconcile preview.";
    printVectorDb("vector-db/main-db-preview error", String(err));
  }
});
