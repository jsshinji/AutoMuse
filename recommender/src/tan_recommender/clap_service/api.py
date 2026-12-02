"""OpenAI-compatible HTTP facade for the CLAP text tower.

Originally ``service/clap_embeddings_api.py`` of the standalone TAN_audio_VDBBuilder
repository (8237e1d). That project now lives in ``tool/audio_vdb_builder`` without
its service, so this is the only copy of the endpoint.
The recommender calls it through ``AUDIO_EMBEDDING_BASE_URL`` like any other
OpenAI-compatible embedding endpoint. It runs as its own process so the
recommender does not load torch and ``--reload`` does not reload the model.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from tan_recommender.clap_service.encoder import ClapTextEncoder


class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]
    dimensions: int | None = None
    encoding_format: Literal["float"] = "float"


class EmbeddingData(BaseModel):
    object: Literal["embedding"] = "embedding"
    index: int
    embedding: list[float]


class EmbeddingUsage(BaseModel):
    prompt_tokens: int
    total_tokens: int


class EmbeddingResponse(BaseModel):
    object: Literal["list"] = "list"
    data: list[EmbeddingData]
    model: str
    usage: EmbeddingUsage


@dataclass(frozen=True, slots=True)
class ServiceConfig:
    model_id: str
    dimensions: int
    api_key: str
    device: str | None
    max_batch_size: int


def load_config() -> ServiceConfig:
    # The AUDIO_EMBEDDING_* fallbacks are the recommender's client settings,
    # so one .env configures both ends.
    return ServiceConfig(
        model_id=(
            os.getenv("CLAP_SERVICE_MODEL")
            or os.getenv("AUDIO_EMBEDDING_MODEL")
            or "laion/larger_clap_general"
        ).strip(),
        dimensions=int(
            os.getenv("CLAP_SERVICE_DIMENSIONS")
            or os.getenv("AUDIO_EMBEDDING_DIMENSIONS")
            or "512"
        ),
        api_key=(
            os.getenv("CLAP_SERVICE_API_KEY") or os.getenv("AUDIO_EMBEDDING_API_KEY") or ""
        ).strip(),
        device=(os.getenv("CLAP_SERVICE_DEVICE") or "").strip() or None,
        max_batch_size=int(os.getenv("CLAP_SERVICE_MAX_BATCH_SIZE") or "64"),
    )


class ClapEmbeddingRuntime:
    """Lazy, serialized access to one CLAP model instance."""

    def __init__(self, config: ServiceConfig) -> None:
        self.config = config
        self._encoder: ClapTextEncoder | None = None
        self._lock = asyncio.Lock()

    @property
    def loaded(self) -> bool:
        return self._encoder is not None

    def _load(self) -> ClapTextEncoder:
        if self._encoder is None:
            encoder = ClapTextEncoder(
                model_id=self.config.model_id,
                device=self.config.device,
                batch_size=self.config.max_batch_size,
            )
            if encoder.dimensions != self.config.dimensions:
                raise RuntimeError(
                    "CLAP service dimension mismatch: "
                    f"{encoder.dimensions} vs {self.config.dimensions}"
                )
            self._encoder = encoder
        return self._encoder

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with self._lock:
            encoder = await asyncio.to_thread(self._load)
            vectors = await asyncio.to_thread(encoder.encode_text, texts)
        return vectors.tolist()


def create_app(runtime: ClapEmbeddingRuntime | None = None) -> FastAPI:
    resolved = runtime or ClapEmbeddingRuntime(load_config())
    app = FastAPI(title="TAN CLAP Embeddings", version="1.0")

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {
            "status": "ok",
            "model": resolved.config.model_id,
            "dimensions": resolved.config.dimensions,
            "model_loaded": resolved.loaded,
        }

    @app.post("/v1/embeddings", response_model=EmbeddingResponse)
    async def create_embeddings(
        request: EmbeddingRequest,
        authorization: str | None = Header(default=None),
    ) -> EmbeddingResponse:
        if resolved.config.api_key:
            expected = f"Bearer {resolved.config.api_key}"
            if authorization != expected:
                raise HTTPException(status_code=401, detail="invalid API key")
        if request.model != resolved.config.model_id:
            raise HTTPException(status_code=400, detail="unsupported embedding model")
        if request.dimensions not in (None, resolved.config.dimensions):
            raise HTTPException(status_code=400, detail="unsupported embedding dimensions")
        texts = [request.input] if isinstance(request.input, str) else request.input
        texts = [text.strip() for text in texts]
        if not texts or any(not text for text in texts):
            raise HTTPException(status_code=400, detail="embedding input must not be empty")
        if len(texts) > resolved.config.max_batch_size:
            raise HTTPException(status_code=400, detail="embedding batch is too large")
        vectors = await resolved.embed(texts)
        token_estimate = sum(max(1, len(text.split())) for text in texts)
        return EmbeddingResponse(
            data=[
                EmbeddingData(index=index, embedding=vector)
                for index, vector in enumerate(vectors)
            ],
            model=resolved.config.model_id,
            usage=EmbeddingUsage(
                prompt_tokens=token_estimate,
                total_tokens=token_estimate,
            ),
        )

    return app
