from __future__ import annotations

import json
from pathlib import Path

import pytest
from dotenv import dotenv_values

from env_file import managed_header
from service import (
    AUDIT_LOG_NAME,
    BACKUP_DIR_NAME,
    BACKUPS_KEPT,
    ChangeSet,
    SaveConflict,
    SaveRefused,
    SettingsAdmin,
)


_BASE = (
    "# Local config\r\n"
    "DATABASE_URL=postgresql+asyncpg://app:s3cret-pw@127.0.0.1:5431/music_reco\r\n"
    "\r\n"
    "# audio\r\n"
    "AUDIO_RETRIEVAL_ENABLED=false  # master switch\r\n"
    "FUSION_WEIGHT_LYRICS=0.5\r\n"
    "FUSION_WEIGHT_AUDIO=0.5\r\n"
    "OPENAI_API_KEY=sk-test-0123456789abcdef\r\n"
    "OPENAI_EMBED_MODEL_VERSION=v1\r\n"
    "STRAY_KEY=1\r\n"
)
_SECRET = "sk-test-0123456789abcdef"


@pytest.fixture
def env(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_bytes(_BASE.encode("utf-8"))
    return path


def _admin(env: Path, process_env: dict[str, str] | None = None) -> SettingsAdmin:
    return SettingsAdmin(env_file=env, process_env=process_env or {})


def _save(env: Path, changes: ChangeSet, **kwargs):
    admin = _admin(env)
    return admin.save(changes, base_sha256=admin.load().sha256, **kwargs)


# --- plan --------------------------------------------------------------------------


def test_changing_an_existing_key_rewrites_only_its_line(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"fusion_weight_lyrics": "0.6", "fusion_weight_audio": "0.4"}))

    assert plan.text == _BASE.replace("LYRICS=0.5", "LYRICS=0.6").replace("AUDIO=0.5", "AUDIO=0.4")
    assert [(line.key, line.kind, line.old, line.new) for line in plan.diff] == [
        ("FUSION_WEIGHT_LYRICS", "change", "0.5", "0.6"),
        ("FUSION_WEIGHT_AUDIO", "change", "0.5", "0.4"),
    ]


def test_trailing_comment_survives_a_toggle(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"audio_retrieval_enabled": "true", "audio_chroma_collection": "a",
                                       "audio_embedding_base_url": "http://127.0.0.1:8091/v1"}))

    assert "AUDIO_RETRIEVAL_ENABLED=true  # master switch\r\n" in plan.text


def test_new_key_goes_to_its_group_section(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"recommender_max_per_artist": "3"}))

    assert plan.text.endswith(f"\r\n{managed_header('推荐与个性化重排')}\r\nRECOMMENDER_MAX_PER_ARTIST=3\r\n")
    assert plan.diff[0].kind == "add"


def test_unchanged_value_is_not_a_change(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"fusion_weight_lyrics": "0.5"}))

    assert plan.diff == ()
    assert plan.text == _BASE


def test_none_removes_the_line_and_restores_the_default(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"fusion_weight_lyrics": None, "fusion_weight_audio": None}))

    assert "FUSION_WEIGHT" not in plan.text
    assert plan.diff[0].new == "（删除，恢复默认值 0.5）"


def test_remove_keys_deletes_unknown_keys(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet(remove_keys=frozenset({"STRAY_KEY"})))

    assert "STRAY_KEY" not in plan.text
    assert [(line.key, line.kind) for line in plan.diff] == [("STRAY_KEY", "remove")]
    assert not plan.after.unknown


def test_migrate_aliases_renames_in_place_of_the_legacy_key(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet(migrate_aliases=True))

    assert "OPENAI_EMBED_MODEL_VERSION" not in plan.text
    assert dotenv_values(stream=__import__("io").StringIO(plan.text))["EMBEDDING_MODEL_VERSION"] == "v1"
    assert plan.diff[0].note == "由别名 OPENAI_EMBED_MODEL_VERSION 改为规范名"


def test_write_to_a_process_env_field_carries_a_note(env: Path) -> None:
    plan = _admin(env, {"RECOMMENDER_MAX_PER_ARTIST": "5"}).plan(
        ChangeSet({"recommender_max_per_artist": "3"})
    )

    assert "不会生效" in plan.diff[0].note


# --- secrets -------------------------------------------------------------------------


def test_secret_never_appears_in_the_diff_or_the_plan_repr(env: Path) -> None:
    new_secret = "sk-new-abcdefghijklmnop"
    plan = _admin(env).plan(ChangeSet({"openai_api_key": new_secret}))

    assert plan.diff[0].old == "已设置（末 4 位 cdef）"
    assert plan.diff[0].new == "已设置（末 4 位 mnop）"
    assert _SECRET not in repr(plan) and new_secret not in repr(plan)
    assert new_secret in plan.text


def test_clearing_a_secret_writes_it_empty(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"openai_api_key": ""}))

    assert "OPENAI_API_KEY=\r\n" in plan.text
    assert plan.diff[0].new == "未设置"


def test_masked_dsn_keeps_its_password(env: Path) -> None:
    masked = "postgresql+asyncpg://app:***@db.internal:5431/music_reco"
    plan = _admin(env).plan(ChangeSet({"database_url": masked}))

    assert "DATABASE_URL=postgresql+asyncpg://app:s3cret-pw@db.internal:5431/music_reco\r\n" in plan.text
    assert "s3cret-pw" not in repr(plan.diff)


def test_dsn_with_a_new_password_is_taken_as_typed(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"database_url": "postgresql+asyncpg://app:newpw@db/x"}))

    assert "app:newpw@db/x" in plan.text


# --- blocking ------------------------------------------------------------------------


def test_a_change_that_adds_an_error_is_blocked(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"fusion_weight_audio": "0.9", "audio_retrieval_enabled": "true",
                                       "audio_chroma_collection": "a",
                                       "audio_embedding_base_url": "http://127.0.0.1:8091/v1"}))

    assert any("必须为 1" in issue.message for issue in plan.blocking)
    assert not plan.can_save(confirmed_high_risk=True)


def test_invalid_value_is_blocked(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"chroma_port": "abc"}))

    assert plan.blocking


def test_interpolation_syntax_is_blocked(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"chroma_host": "${HOST}"}))

    assert any("${" in issue.message for issue in plan.blocking)


def test_existing_error_in_an_untouched_field_does_not_block(env: Path) -> None:
    env.write_bytes((_BASE + "CHROMA_PORT=abc\r\n").encode("utf-8"))

    plan = _admin(env).plan(ChangeSet({"recommender_max_per_artist": "3"}))

    assert plan.blocking == ()
    assert plan.can_save(confirmed_high_risk=False)


def test_high_risk_change_needs_confirmation(env: Path) -> None:
    plan = _admin(env).plan(ChangeSet({"embedding_dimensions": "1024"}))

    assert plan.high_risk == ("Embedding 维度",)
    assert not plan.can_save(confirmed_high_risk=False)
    assert plan.can_save(confirmed_high_risk=True)


# --- save ----------------------------------------------------------------------------


def test_save_writes_backs_up_and_audits(env: Path) -> None:
    result = _save(env, ChangeSet({"recommender_max_per_artist": "3", "openai_api_key": "sk-new-abcdefghijklmnop"}))

    assert dotenv_values(env)["RECOMMENDER_MAX_PER_ARTIST"] == "3"
    assert result.backup is not None and result.backup.read_bytes() == _BASE.encode("utf-8")
    log = (env.parent / BACKUP_DIR_NAME / AUDIT_LOG_NAME).read_text(encoding="utf-8")
    record = json.loads(log.splitlines()[-1])
    assert {change["key"] for change in record["changes"]} == {"RECOMMENDER_MAX_PER_ARTIST", "OPENAI_API_KEY"}
    assert _SECRET not in log and "sk-new-abcdefghijklmnop" not in log
    assert not list(env.parent.glob(".env.tmp-*"))


def test_save_after_an_external_edit_is_a_conflict(env: Path) -> None:
    admin = _admin(env)
    sha = admin.load().sha256
    env.write_bytes((_BASE + "X=1\r\n").encode("utf-8"))

    with pytest.raises(SaveConflict):
        admin.save(ChangeSet({"recommender_max_per_artist": "3"}), base_sha256=sha)
    assert "RECOMMENDER_MAX_PER_ARTIST" not in env.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("changes", "kwargs", "message"),
    [
        (ChangeSet(), {}, "没有需要保存"),
        (ChangeSet({"chroma_port": "abc"}), {}, "阻止保存"),
        (ChangeSet({"embedding_dimensions": "1024"}), {}, "高风险"),
    ],
)
def test_save_refuses(env: Path, changes: ChangeSet, kwargs: dict, message: str) -> None:
    with pytest.raises(SaveRefused, match=message):
        _save(env, changes, **kwargs)
    assert env.read_bytes() == _BASE.encode("utf-8")


def test_confirmed_high_risk_change_saves(env: Path) -> None:
    _save(env, ChangeSet({"embedding_dimensions": "1024"}), confirmed_high_risk=True)

    assert dotenv_values(env)["EMBEDDING_DIMENSIONS"] == "1024"


def test_backups_are_pruned(env: Path) -> None:
    for value in range(BACKUPS_KEPT + 3):
        _save(env, ChangeSet({"recommender_max_per_artist": str(value + 3)}))

    backups = [p for p in (env.parent / BACKUP_DIR_NAME).iterdir() if p.name != AUDIT_LOG_NAME]
    assert len(backups) == BACKUPS_KEPT


def test_save_into_a_missing_file_creates_it(tmp_path: Path) -> None:
    env = tmp_path / ".env"

    result = _save(env, ChangeSet({"recommender_max_per_artist": "3"}))

    assert result.backup is None
    assert dotenv_values(env)["RECOMMENDER_MAX_PER_ARTIST"] == "3"
