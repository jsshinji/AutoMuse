from __future__ import annotations

from pathlib import Path

import pytest

from service import SettingsAdmin, Source, mask_dsn, mask_secret


def _load(tmp_path: Path, text: str | None, process_env: dict[str, str] | None = None):
    path = tmp_path / ".env"
    if text is not None:
        path.write_text(text, encoding="utf-8", newline="")
    return SettingsAdmin(env_file=path, process_env=process_env or {}).load()


def _messages(loaded) -> list[str]:
    return [issue.message for issue in loaded.issues]


# --- Source resolution ---------------------------------------------------------


def test_unset_field_comes_from_the_default(tmp_path: Path) -> None:
    state = _load(tmp_path, "").fields["recommender_max_per_artist"]

    assert state.source is Source.DEFAULT
    assert state.value == 2
    assert state.is_set is False


def test_env_file_value_is_used_and_located(tmp_path: Path) -> None:
    state = _load(tmp_path, "# x\nRECOMMENDER_MAX_PER_ARTIST=3\n").fields[
        "recommender_max_per_artist"
    ]

    assert state.source is Source.ENV_FILE
    assert state.value == 3
    assert state.line == 2


def test_process_env_wins_and_marks_the_file_value_overridden(tmp_path: Path) -> None:
    loaded = _load(
        tmp_path,
        "RECOMMENDER_MAX_PER_ARTIST=3\n",
        {"RECOMMENDER_MAX_PER_ARTIST": "5"},
    )
    state = loaded.fields["recommender_max_per_artist"]

    assert state.source is Source.PROCESS_ENV
    assert state.value == 5
    assert state.overridden is True
    assert any("不会生效" in message for message in _messages(loaded))


def test_process_env_only_is_not_an_override(tmp_path: Path) -> None:
    state = _load(tmp_path, "", {"RECOMMENDER_MAX_PER_ARTIST": "5"}).fields[
        "recommender_max_per_artist"
    ]

    assert state.source is Source.PROCESS_ENV
    assert state.overridden is False


def test_names_match_case_insensitively(tmp_path: Path) -> None:
    state = _load(tmp_path, "recommender_max_per_artist=4\n").fields["recommender_max_per_artist"]

    assert state.value == 4


def test_legacy_alias_is_used_and_flagged(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "OPENAI_EMBED_MODEL_VERSION=v9\n")
    state = loaded.fields["embedding_model_version"]

    assert state.source is Source.ENV_FILE_ALIAS
    assert state.env_key == "OPENAI_EMBED_MODEL_VERSION"
    assert state.value == "v9"
    assert any("建议改为 EMBEDDING_MODEL_VERSION" in m for m in _messages(loaded))


def test_canonical_name_beats_legacy_alias_in_the_same_file(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "OPENAI_EMBED_MODEL_VERSION=old\nEMBEDDING_MODEL_VERSION=new\n")

    assert loaded.fields["embedding_model_version"].value == "new"
    assert any("别名的值被忽略" in m for m in _messages(loaded))


def test_process_environment_is_not_read_implicitly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RECOMMENDER_MAX_PER_ARTIST", "9")

    state = _load(tmp_path, "", process_env={}).fields["recommender_max_per_artist"]

    assert state.value == 2


def test_fallback_value_is_reported_as_effective(tmp_path: Path) -> None:
    state = _load(tmp_path, "OPENAI_RAG_QUERY_MODEL=gpt-x\n").fields["llm_model"]

    assert state.source is Source.DEFAULT
    assert state.effective_display == "gpt-x"


def test_no_effective_display_when_the_field_itself_is_used(tmp_path: Path) -> None:
    state = _load(tmp_path, "LLM_MODEL=local\nOPENAI_RAG_QUERY_MODEL=gpt-x\n").fields["llm_model"]

    assert state.effective_display is None


# --- Validation ------------------------------------------------------------------


def test_invalid_value_is_an_error_and_does_not_break_other_fields(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "CHROMA_PORT=abc\nRECOMMENDER_MAX_PER_ARTIST=3\n")

    assert loaded.fields["chroma_port"].error
    assert loaded.fields["recommender_max_per_artist"].value == 3
    assert any(i.level == "error" and "CHROMA_PORT" in i.message for i in loaded.issues)


def test_out_of_range_ratio_is_an_error(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "AUDIO_RETRIEVAL_AB_TREATMENT_RATIO=1.5\n")

    assert loaded.fields["audio_retrieval_ab_treatment_ratio"].error


def test_cross_field_rules_run_on_resolved_values(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "AUDIO_RETRIEVAL_AB_ENABLED=true\n")

    assert any("A/B 不会生效" in m for m in _messages(loaded))


def test_issues_are_sorted_by_severity(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "CHROMA_PORT=abc\nAUDIO_RETRIEVAL_AB_ENABLED=true\nFOO=1\n")
    levels = [issue.level for issue in loaded.issues]

    assert levels == sorted(levels, key=["error", "warning", "info"].index)


# --- Secrets -----------------------------------------------------------------------


def test_secret_values_never_reach_the_state(tmp_path: Path) -> None:
    secret = "sk-test-0123456789abcdef"
    loaded = _load(tmp_path, f"OPENAI_API_KEY={secret}\nSPOTIFY_CLIENT_SECRET={secret}\n")

    for state in loaded.fields.values():
        assert secret not in state.display
        assert secret not in (state.effective_display or "")
        assert state.value != secret
    assert secret not in repr(loaded)
    assert loaded.fields["openai_api_key"].display == "已设置（末 4 位 cdef）"


def test_fallback_to_a_secret_is_masked(tmp_path: Path) -> None:
    secret = "sk-test-0123456789abcdef"
    state = _load(tmp_path, f"OPENAI_API_KEY={secret}\n").fields["llm_api_key"]

    assert state.effective_display == "已设置（末 4 位 cdef）"


def test_database_url_password_is_masked(tmp_path: Path) -> None:
    state = _load(tmp_path, "DATABASE_URL=postgresql+asyncpg://app:pw123@db:5432/x\n").fields[
        "database_url"
    ]

    assert state.display == "postgresql+asyncpg://app:***@db:5432/x"


def test_unknown_sensitive_keys_are_masked(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "SOME_API_KEY=abcdefghijklmnop\nSOME_FLAG=on\n")
    displays = {other.key: other.display for other in loaded.unknown}

    assert displays == {"SOME_API_KEY": "已设置（末 4 位 mnop）", "SOME_FLAG": "on"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, "未设置"), ("", "未设置"), ("short", "已设置"), ("0123456789ab", "已设置（末 4 位 89ab）")],
)
def test_mask_secret(value: str | None, expected: str) -> None:
    assert mask_secret(value) == expected


def test_mask_dsn_without_password_is_unchanged() -> None:
    assert mask_dsn("postgresql://db/x") == "postgresql://db/x"


# --- Other keys and file issues ----------------------------------------------------


def test_unknown_key_with_a_near_miss_suggests_the_real_name(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "AUDIO_COLECTION=audio_v1\n")

    assert [other.key for other in loaded.unknown] == ["AUDIO_COLECTION"]
    assert "AUDIO_COLLECTION" in loaded.unknown[0].note


def test_external_keys_are_listed_separately(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "OLLAMA_IMAGE=ollama/ollama:0.13.3\n")

    assert [other.key for other in loaded.external] == ["OLLAMA_IMAGE"]
    assert loaded.unknown == ()


def test_missing_file_uses_defaults_with_a_warning(tmp_path: Path) -> None:
    loaded = _load(tmp_path, None)

    assert loaded.exists is False
    assert all(state.source is Source.DEFAULT for state in loaded.fields.values())
    assert any("不存在" in m for m in _messages(loaded))


def test_duplicate_and_bom_are_reported(tmp_path: Path) -> None:
    loaded = _load(tmp_path, "﻿CHROMA_PORT=1\nCHROMA_PORT=2\n")
    messages = _messages(loaded)

    assert loaded.fields["chroma_port"].value == 2
    assert any("重复定义" in m for m in messages)
    assert any("BOM" in m for m in messages)


def test_undecodable_file_reports_a_load_error(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_bytes(b"A=\xff\xfe\n")

    loaded = SettingsAdmin(env_file=path, process_env={}).load()

    assert loaded.load_error
    assert loaded.fields  # still renders with defaults


def test_every_field_has_a_state(tmp_path: Path) -> None:
    admin = SettingsAdmin(env_file=tmp_path / ".env", process_env={})
    loaded = admin.load()

    assert set(loaded.fields) == {spec.name for group in admin.schema() for spec in group.fields}
