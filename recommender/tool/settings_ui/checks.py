"""Connectivity checks, run against a settings object (saved or not).

Each check uses the service's own clients and helpers where they exist --
the AI factory, the Chroma collection config and metadata comparison, the
alembic scripts -- so a pass here means the service would get as far.
Nothing is created or written: collections are only looked up, and a
missing local Chroma directory is reported instead of being made.

Messages go through ``redact`` so an error that echoes a URL or a key does
not carry a secret to the UI.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx

from tan_recommender.infrastructure.settings import RecommenderCoreSettings, get_project_root

from i18n import SOURCE_LANG, join, t


Status = Literal["ok", "warning", "error", "skipped"]
STATUS_ICONS: dict[str, str] = {"ok": "✅", "warning": "⚠️", "error": "⛔", "skipped": "➖"}

TARGETS: tuple[str, ...] = ("db", "chroma", "llm", "embedding", "audio", "spotify", "recommender")


def target_label(target: str, lang: str = SOURCE_LANG) -> str:
    return t(lang, f"target.{target}")

_SECRET_FIELDS = (
    "openai_api_key", "llm_api_key", "embedding_api_key", "audio_embedding_api_key",
    "spotify_token", "spotify_client_secret",
)
_PROBE_TEXT = "connection check"


@dataclass(frozen=True, slots=True)
class CheckResult:
    target: str
    status: Status
    message: str


def redact(text: str, settings: RecommenderCoreSettings) -> str:
    secrets = [getattr(settings, name) for name in _SECRET_FIELDS]
    password = urlparse(settings.database_url).password
    for secret in [*secrets, password]:
        if secret and len(secret) >= 4:
            text = text.replace(secret, "***")
    return text


def _describe(exc: BaseException) -> str:
    text = str(exc).strip() or type(exc).__name__
    return f"{type(exc).__name__}: {text}" if not text.startswith(type(exc).__name__) else text


# --- individual checks -----------------------------------------------------------


async def _check_db(s: RecommenderCoreSettings, lang: str) -> CheckResult:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    root = get_project_root()
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()

    engine = create_async_engine(s.database_url, connect_args={"timeout": 5})
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            try:
                current = (await connection.execute(
                    text("SELECT version_num FROM alembic_version_recommender")
                )).scalar()
            except Exception:
                return CheckResult("db", "warning", t(lang, "check.db_no_table"))
    finally:
        await engine.dispose()
    if current != head:
        return CheckResult("db", "warning", t(lang, "check.db_behind", current=current, head=head))
    return CheckResult("db", "ok", t(lang, "check.db_ok", current=current))


def _collection_line(client, config, *, strict: bool, label: str, lang: str) -> tuple[Status, str]:
    from tan_recommender.infrastructure.vector_store.chroma_store import (
        collection_metadata_mismatches,
    )

    try:
        collection = client.get_collection(name=config.collection_name)
    except Exception as exc:
        return "error", t(
            lang, "check.collection_missing",
            label=label, name=config.collection_name, error=_describe(exc),
        )
    mismatches = collection_metadata_mismatches(getattr(collection, "metadata", None), config)
    count = collection.count()
    if mismatches:
        level: Status = "error" if strict else "warning"
        consequence = t(lang, "check.strict_disables" if strict else "check.lenient_uses")
        return level, t(
            lang, "check.collection_mismatch",
            label=label, name=config.collection_name, count=count,
            consequence=consequence, mismatches="; ".join(mismatches),
        )
    return "ok", t(lang, "check.collection_ok", label=label, name=config.collection_name, count=count)


def _check_chroma(s: RecommenderCoreSettings, lang: str) -> CheckResult:
    import chromadb

    from tan_recommender.infrastructure.vector_store.chroma_store import (
        audio_collection_config,
        lyrics_collection_config,
    )

    host = (s.chroma_host or "").strip()
    if host:
        port = s.chroma_port or 8000
        client = chromadb.HttpClient(host=host, port=port)
        client.heartbeat()
        where = f"{host}:{port}"
    else:
        path = Path(s.chroma_persist_path).expanduser()
        if not path.is_absolute():
            path = (get_project_root() / path).resolve()
        if not path.is_dir():
            return CheckResult("chroma", "error", t(lang, "check.chroma_no_dir", path=path))
        client = chromadb.PersistentClient(path=str(path))
        where = str(path)

    strict = s.vector_collection_strict_validation
    lines = [_collection_line(
        client, lyrics_collection_config(s), strict=strict, label=t(lang, "check.lyrics"), lang=lang
    )]
    if s.audio_retrieval_enabled and (s.audio_chroma_collection or "").strip():
        lines.append(_collection_line(
            client, audio_collection_config(s), strict=strict, label=t(lang, "check.audio"),
            lang=lang,
        ))
    order = {"error": 0, "warning": 1, "ok": 2}
    status = min((level for level, _ in lines), key=order.__getitem__)
    details = join(lang, (text for _, text in lines), "clauses")
    return CheckResult("chroma", status, t(lang, "check.chroma_connected", where=where, details=details))


def _check_llm(s: RecommenderCoreSettings, lang: str) -> CheckResult:
    if not s.effective_llm_enabled:
        return CheckResult("llm", "skipped", t(lang, "check.llm_disabled"))
    base = s.effective_llm_base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {s.effective_llm_api_key}"} if s.effective_llm_api_key else {}
    response = httpx.get(f"{base}/models", headers=headers, timeout=min(s.llm_timeout_seconds, 10))
    if response.status_code in (401, 403):
        return CheckResult(
            "llm", "error", t(lang, "check.llm_rejected", base=base, status=response.status_code)
        )
    response.raise_for_status()
    ids = [item.get("id") for item in response.json().get("data", []) if isinstance(item, dict)]
    model = s.effective_llm_model
    if model in ids:
        return CheckResult("llm", "ok", t(lang, "check.llm_ok", base=base, model=model))
    listed = join(lang, ids[:8]) + ("…" if len(ids) > 8 else "")
    return CheckResult(
        "llm", "error",
        t(lang, "check.llm_missing_model", base=base, model=model,
          listed=listed or t(lang, "word.none")),
    )


async def _check_embedder(target: str, create, dimensions: int | None, lang: str) -> CheckResult:
    model = create()
    vector = await model.embed(_PROBE_TEXT)
    if dimensions is not None and len(vector) != dimensions:
        return CheckResult(
            target, "error",
            t(lang, "check.dimension_mismatch",
              model=model.model_id, actual=len(vector), expected=dimensions),
        )
    return CheckResult(
        target, "ok", t(lang, "check.embedder_ok", model=model.model_id, actual=len(vector))
    )


async def _check_embedding(s: RecommenderCoreSettings, lang: str) -> CheckResult:
    from tan_recommender.infrastructure.ai.factory import create_embedding_model

    return await _check_embedder(
        "embedding", lambda: create_embedding_model(s), s.embedding_dimensions, lang
    )


async def _check_audio(s: RecommenderCoreSettings, lang: str) -> CheckResult:
    from tan_recommender.infrastructure.ai.factory import create_audio_embedding_model

    if not s.audio_retrieval_enabled:
        return CheckResult("audio", "skipped", t(lang, "check.audio_disabled"))
    return await _check_embedder(
        "audio", lambda: create_audio_embedding_model(s), s.audio_embedding_dimensions, lang
    )


def _check_spotify(s: RecommenderCoreSettings, recommender_url: str, lang: str) -> CheckResult:
    problems: list[str] = []
    if not s.spotify_client_id:
        problems.append(t(lang, "check.spotify_no_id"))
    if not s.spotify_client_secret:
        problems.append(t(lang, "check.spotify_no_secret"))
    redirect = urlparse(s.spotify_redirect_uri)
    service = urlparse(recommender_url)
    if not redirect.path.endswith("/v1/spotify/callback"):
        problems.append(t(lang, "check.spotify_bad_path", path=redirect.path))
    if (redirect.hostname, redirect.port) != (service.hostname, service.port):
        problems.append(t(
            lang, "check.spotify_bad_host",
            redirect=f"{redirect.hostname}:{redirect.port}",
            service=f"{service.hostname}:{service.port}",
        ))
    if problems:
        return CheckResult(
            "spotify", "warning",
            t(lang, "check.spotify_problems", problems=join(lang, problems, "clauses")),
        )
    return CheckResult("spotify", "ok", t(lang, "check.spotify_ok"))


def recommender_running(url: str, timeout: float = 1.0) -> bool:
    try:
        return httpx.get(f"{url.rstrip('/')}/healthz", timeout=timeout).status_code == 200
    except httpx.HTTPError:
        return False


def _check_recommender(url: str, lang: str) -> CheckResult:
    if recommender_running(url):
        return CheckResult("recommender", "ok", t(lang, "check.recommender_ok", url=url))
    return CheckResult("recommender", "warning", t(lang, "check.recommender_down", url=url))


# --- entry point -------------------------------------------------------------------


def run_check(
    target: str,
    settings: RecommenderCoreSettings,
    *,
    recommender_url: str,
    lang: str = SOURCE_LANG,
) -> CheckResult:
    runners: dict[str, Callable[[], object]] = {
        "db": lambda: asyncio.run(_check_db(settings, lang)),
        "chroma": lambda: _check_chroma(settings, lang),
        "llm": lambda: _check_llm(settings, lang),
        "embedding": lambda: asyncio.run(_check_embedding(settings, lang)),
        "audio": lambda: asyncio.run(_check_audio(settings, lang)),
        "spotify": lambda: _check_spotify(settings, recommender_url, lang),
        "recommender": lambda: _check_recommender(recommender_url, lang),
    }
    try:
        result = runners[target]()
    except Exception as exc:  # every failure is a result, never a crash of the UI
        result = CheckResult(target, "error", _describe(exc))
    return CheckResult(result.target, result.status, redact(result.message, settings))
