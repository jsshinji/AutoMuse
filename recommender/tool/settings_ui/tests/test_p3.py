from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from dotenv import dotenv_values

import checks
from service import ChangeSet, SaveConflict, SaveRefused, SettingsAdmin, _IsolatedSettings


_CLOSED = "http://127.0.0.1:1"  # nothing listens on port 1


def _settings(**values: str):
    return _IsolatedSettings(**values)


def _run(target: str, **values: str) -> checks.CheckResult:
    return checks.run_check(target, _settings(**values), recommender_url=_CLOSED)


# --- checks ----------------------------------------------------------------------


def test_failures_become_results_and_are_redacted() -> None:
    result = _run("db", DATABASE_URL="postgresql+asyncpg://app:hunter2secret@127.0.0.1:1/x")

    assert result.status == "error"
    assert "hunter2secret" not in result.message


def test_redact_hides_every_secret_field_and_the_dsn_password() -> None:
    settings = _settings(
        OPENAI_API_KEY="sk-live-abcdef", DATABASE_URL="postgresql://u:pw-1234@h/db"
    )

    assert checks.redact("key sk-live-abcdef pw pw-1234", settings) == "key *** pw ***"


def test_recommender_not_running_is_a_warning() -> None:
    assert _run("recommender").status == "warning"
    assert checks.recommender_running(_CLOSED) is False


def test_disabled_features_are_skipped() -> None:
    assert _run("llm", LLM_ENABLED="false").status == "skipped"
    assert _run("audio", AUDIO_RETRIEVAL_ENABLED="false").status == "skipped"


def test_llm_model_must_be_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    listing = {"data": [{"id": "qwen3-4b-instruct-2507"}]}
    monkeypatch.setattr(
        checks.httpx, "get",
        lambda url, **kwargs: httpx.Response(200, json=listing, request=httpx.Request("GET", url)),
    )

    ok = _run("llm", LLM_ENABLED="true", LLM_BASE_URL="http://127.0.0.1:8080/v1",
              LLM_MODEL="qwen3-4b-instruct-2507")
    missing = _run("llm", LLM_ENABLED="true", LLM_BASE_URL="http://127.0.0.1:8080/v1",
                   LLM_MODEL="other")

    assert ok.status == "ok"
    assert missing.status == "error" and "--alias" in missing.message


def test_embedding_dimension_mismatch_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import tan_recommender.infrastructure.ai.factory as factory

    class _Fake:
        model_id = "fake-embed"

        async def embed(self, text: str) -> list[float]:
            return [0.0] * 8

    monkeypatch.setattr(factory, "create_embedding_model", lambda settings: _Fake())

    assert _run("embedding", EMBEDDING_DIMENSIONS="8").status == "ok"
    result = _run("embedding", EMBEDDING_DIMENSIONS="16")
    assert result.status == "error" and "8 维" in result.message


def test_spotify_redirect_must_point_at_the_service() -> None:
    result = checks.run_check(
        "spotify",
        _settings(SPOTIFY_CLIENT_ID="id", SPOTIFY_CLIENT_SECRET="secret",
                  SPOTIFY_REDIRECT_URI="http://127.0.0.1:18090/v1/spotify/callback"),
        recommender_url="http://127.0.0.1:18090",
    )
    moved = checks.run_check(
        "spotify",
        _settings(SPOTIFY_CLIENT_ID="id", SPOTIFY_CLIENT_SECRET="secret",
                  SPOTIFY_REDIRECT_URI="http://127.0.0.1:18090/v1/spotify/callback"),
        recommender_url="http://127.0.0.1:8188",
    )

    assert result.status == "ok"
    assert moved.status == "warning" and "不一致" in moved.message


def test_missing_local_chroma_directory_is_reported_not_created(tmp_path: Path) -> None:
    missing = tmp_path / "no-chroma"

    result = _run("chroma", CHROMA_PERSIST_PATH=str(missing))

    assert result.status == "error"
    assert not missing.exists()


def _local_chroma(tmp_path: Path, metadata: dict) -> Path:
    import chromadb

    path = tmp_path / "chroma"
    client = chromadb.PersistentClient(path=str(path))
    client.create_collection(name="lyrics", metadata=metadata)
    return path


_LYRICS = {
    "CHROMA_COLLECTION": "lyrics",
    "EMBEDDING_PROVIDER": "openai_compatible",
    "EMBEDDING_MODEL": "m",
    "EMBEDDING_MODEL_VERSION": "v1",
    "EMBEDDING_PROMPT_VERSION": "lyrics-v1",
    "EMBEDDING_DIMENSIONS": "8",
}


def test_chroma_collection_metadata_is_compared(tmp_path: Path) -> None:
    from tan_recommender.infrastructure.vector_store.chroma_store import (
        expected_collection_metadata,
        lyrics_collection_config,
    )

    good = expected_collection_metadata(lyrics_collection_config(_settings(**_LYRICS)))
    path = _local_chroma(tmp_path, good)

    ok = _run("chroma", CHROMA_PERSIST_PATH=str(path), **_LYRICS)
    strict = _run("chroma", CHROMA_PERSIST_PATH=str(path), VECTOR_COLLECTION_STRICT_VALIDATION="true",
                  **{**_LYRICS, "EMBEDDING_DIMENSIONS": "16"})
    lenient = _run("chroma", CHROMA_PERSIST_PATH=str(path), **{**_LYRICS, "EMBEDDING_DIMENSIONS": "16"})

    assert ok.status == "ok" and "metadata 一致" in ok.message
    assert strict.status == "error" and "embedding_dimensions" in strict.message
    assert lenient.status == "warning"


def test_chroma_check_does_not_create_missing_collections(tmp_path: Path) -> None:
    import chromadb

    path = _local_chroma(tmp_path, {"hnsw:space": "cosine"})

    result = _run("chroma", CHROMA_PERSIST_PATH=str(path), CHROMA_COLLECTION="absent")

    assert result.status == "error"
    names = [c.name for c in chromadb.PersistentClient(path=str(path)).list_collections()]
    assert names == ["lyrics"]


def test_admin_check_uses_unsaved_values(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("LLM_ENABLED=true\n", encoding="utf-8")
    admin = SettingsAdmin(env_file=env, process_env={})

    (result,) = admin.check(["llm"], ChangeSet({"llm_enabled": "false"}), recommender_url=_CLOSED)

    assert result.status == "skipped"


# --- presets ---------------------------------------------------------------------


def test_presets_are_the_repository_examples(tmp_path: Path) -> None:
    names = [p.name for p in SettingsAdmin(tmp_path / ".env", {}).profiles()]

    assert {"local", "openai"} <= set(names)


def test_presets_are_described_by_their_first_comment(tmp_path: Path) -> None:
    profiles = {p.name: p for p in SettingsAdmin(tmp_path / ".env", {}).profiles()}

    assert profiles["local"].description == "Fully local recommender configuration"


def test_retrieval_presets_follow_the_files(tmp_path: Path) -> None:
    admin = SettingsAdmin(tmp_path / ".env", {})
    names = [p.name for p in admin.profiles()]

    assert names[-3:] == ["rag-lyrics", "rag-audio", "rag-hybrid"]
    audio = admin.profile("rag-audio")
    assert audio.path is None and audio.description == "检索模式 · 纯音频 RAG"
    assert audio.fill_if_empty == {"audio_chroma_collection", "audio_embedding_base_url"}
    changes, plan = admin.profile_plan("rag-audio")
    assert changes.values["fusion_weight_lyrics"] == "0"
    assert not plan.blocking


def test_preset_plan_diffs_against_the_file_and_never_clears_secrets(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("SPOTIFY_CLIENT_SECRET=real-secret-value\nLLM_MODEL=old\n", encoding="utf-8")
    admin = SettingsAdmin(env_file=env, process_env={})

    changes, plan = admin.profile_plan("local")

    assert "spotify_client_secret" not in changes.values  # empty in the preset
    assert changes.values["llm_model"] == "qwen3:4b-instruct"
    assert any(line.key == "LLM_MODEL" and line.old == "old" for line in plan.diff)
    assert "real-secret-value" not in repr(plan)


def test_unknown_preset_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        SettingsAdmin(tmp_path / ".env", {}).profile_plan("../../etc")


def test_typed_value_parses_like_the_service(tmp_path: Path) -> None:
    admin = SettingsAdmin(tmp_path / ".env", {})

    assert admin.typed_value("audio_retrieval_enabled", "TRUE") is True
    assert admin.typed_value("embedding_dimensions", "2560") == 2560


# --- backups and restore ---------------------------------------------------------------


@pytest.fixture
def saved_twice(tmp_path: Path) -> SimpleNamespace:
    env = tmp_path / ".env"
    env.write_text("# keep\nRECOMMENDER_MAX_PER_ARTIST=1\n", encoding="utf-8")
    admin = SettingsAdmin(env_file=env, process_env={})
    for value in ("2", "3"):
        admin.save(ChangeSet({"recommender_max_per_artist": value}), base_sha256=admin.load().sha256)
    return SimpleNamespace(env=env, admin=admin)


def test_backups_are_listed_newest_first(saved_twice: SimpleNamespace) -> None:
    backups = saved_twice.admin.backups()

    assert len(backups) == 2
    first = (saved_twice.admin.backup_dir / backups[-1].name).read_text(encoding="utf-8")
    assert "RECOMMENDER_MAX_PER_ARTIST=1" in first


def test_restore_preview_and_restore(saved_twice: SimpleNamespace) -> None:
    admin = saved_twice.admin
    oldest = admin.backups()[-1].name

    preview = admin.restore_preview(oldest)
    assert [(line.key, line.old, line.new) for line in preview.diff] == [
        ("RECOMMENDER_MAX_PER_ARTIST", "3", "1")
    ]

    result = admin.restore(oldest, base_sha256=preview.base_sha256)

    assert dotenv_values(saved_twice.env)["RECOMMENDER_MAX_PER_ARTIST"] == "1"
    assert result.backup is not None  # the file being replaced is backed up too
    log = (admin.backup_dir / "settings-audit.log").read_text(encoding="utf-8")
    assert f'"restored_from": "{oldest}"' in log


def test_restore_refuses_unknown_names_and_conflicts(saved_twice: SimpleNamespace) -> None:
    admin = saved_twice.admin
    name = admin.backups()[-1].name

    with pytest.raises(SaveRefused):
        admin.restore_preview("../.env")
    with pytest.raises(SaveConflict):
        admin.restore(name, base_sha256="stale")


def test_restore_preview_validates_the_backup(saved_twice: SimpleNamespace) -> None:
    admin = saved_twice.admin
    bad = admin.backup_dir / f"{saved_twice.env.name}.bad"
    bad.write_text("CHROMA_PORT=abc\n", encoding="utf-8")

    preview = admin.restore_preview(bad.name)

    assert preview.after.counts()["error"] == 1
