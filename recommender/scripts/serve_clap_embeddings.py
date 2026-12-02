#!/usr/bin/env python3
"""Serve the CLAP text tower through an OpenAI-compatible API.

Reads the project .env, so AUDIO_EMBEDDING_MODEL / AUDIO_EMBEDDING_DIMENSIONS
configure both the recommender client and this service. Point
AUDIO_EMBEDDING_BASE_URL at http://<CLAP_SERVICE_HOST>:<CLAP_SERVICE_PORT>/v1.

    uv sync --extra clap
    uv run --extra clap python scripts/serve_clap_embeddings.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> None:
    # Process environment variables still win over .env.
    load_dotenv(ROOT / ".env")
    uvicorn.run(
        "tan_recommender.clap_service.api:create_app",
        factory=True,
        host=os.getenv("CLAP_SERVICE_HOST", "127.0.0.1"),
        port=int(os.getenv("CLAP_SERVICE_PORT", "8091")),
        workers=1,
    )


if __name__ == "__main__":
    main()
