"""Load / change / save of ``.env`` through the editor, without a browser."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from app.infra.config_editor import editor
from app.infra.config_editor.env_file import read_text
from app.infra.config_editor.presets import (
    MODE_SWITCHES,
    PRESETS,
    detect_mode,
    preset_switches,
)


_EXAMPLE = Path(__file__).resolve().parents[1] / "backend" / ".env.example"


@pytest.fixture
def env_path(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    shutil.copyfile(_EXAMPLE, path)
    return path


def _widgets(snapshot: editor.Snapshot, **changes) -> dict:
    widgets = editor.initial_widget_values(snapshot)
    widgets.update(changes)
    return widgets


def _save(snapshot: editor.Snapshot, changes: dict[str, str], **kwargs) -> editor.SaveResult:
    return editor.save(snapshot, changes, example=_EXAMPLE, **kwargs)


class TestCollectChanges:
    def test_untouched_form_has_no_changes(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        assert editor.collect_changes(snapshot, _widgets(snapshot)) == {}

    def test_toggled_switch_and_edited_text(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        widgets = _widgets(
            snapshot, PLAYBACK_OBSERVATION_ENABLED=True, INTERVENTION_CALM_DOWN_LOW="1.2"
        )
        assert editor.collect_changes(snapshot, widgets) == {
            "PLAYBACK_OBSERVATION_ENABLED": "true",
            "INTERVENTION_CALM_DOWN_LOW": "1.2",
        }

    def test_surrounding_whitespace_is_not_a_change(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        widgets = _widgets(snapshot, APP_ENV="  local ")
        assert editor.collect_changes(snapshot, widgets) == {}

    def test_absent_key_left_at_its_default_is_not_written(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_ENV=dev\n", encoding="utf-8")
        snapshot = editor.load(path)
        widgets = _widgets(snapshot)
        assert widgets["INTERVENTION_CALM_DOWN_LOW"] == "1.0"
        assert editor.collect_changes(snapshot, widgets) == {}

    def test_locked_field_is_never_collected(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        widgets = _widgets(snapshot, INTERVENTION_OBSERVE_TAKEOVER=True)
        assert editor.collect_changes(snapshot, widgets) == {}

    def test_secret_empty_keeps_value_filled_sets_it_clear_empties_it(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("SPOTIFY_CLIENT_SECRET=old-secret\n", encoding="utf-8")
        snapshot = editor.load(path)
        widgets = _widgets(snapshot)
        assert widgets["SPOTIFY_CLIENT_SECRET"] == ""  # never echoed back
        assert editor.collect_changes(snapshot, widgets) == {}
        assert editor.collect_changes(
            snapshot, _widgets(snapshot, SPOTIFY_CLIENT_SECRET="new")
        ) == {"SPOTIFY_CLIENT_SECRET": "new"}
        assert editor.collect_changes(snapshot, widgets, {"SPOTIFY_CLIENT_SECRET": True}) == {
            "SPOTIFY_CLIENT_SECRET": ""
        }

    def test_clearing_an_unset_secret_is_not_a_change(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        assert editor.collect_changes(snapshot, _widgets(snapshot), {"SPOTIFY_TOKEN": True}) == {}

    def test_unparseable_bool_is_kept_and_reported(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("PLAYBACK_OBSERVATION_ENABLED=tru\n", encoding="utf-8")
        snapshot = editor.load(path)
        widgets = _widgets(snapshot)
        assert widgets["PLAYBACK_OBSERVATION_ENABLED"] is False
        changes = editor.collect_changes(snapshot, widgets)
        assert changes == {}
        report = editor.check(snapshot, changes)
        assert [issue.keys for issue in report.errors] == [("PLAYBACK_OBSERVATION_ENABLED",)]


class TestSave:
    def test_writes_backs_up_and_audits(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        result = _save(
            snapshot,
            {"PLAYBACK_OBSERVATION_ENABLED": "true", "SPOTIFY_CLIENT_SECRET": "s3cret"},
            confirmed=False,
        )
        assert editor.load(env_path).values()["PLAYBACK_OBSERVATION_ENABLED"] == "true"
        assert result.restart == ("backend",)
        assert result.backup is not None and result.backup.read_text(encoding="utf-8") == (
            _EXAMPLE.read_text(encoding="utf-8")
        )
        audit = (env_path.parent / ".env.bak" / "audit.jsonl").read_text(encoding="utf-8")
        record = json.loads(audit.splitlines()[-1])
        assert record["changes"]["PLAYBACK_OBSERVATION_ENABLED"] == {"old": "false", "new": "true"}
        assert record["changes"]["SPOTIFY_CLIENT_SECRET"]["new"] == editor.REDACTED
        assert "s3cret" not in audit

    def test_no_changes_writes_nothing(self, env_path: Path) -> None:
        before = env_path.stat().st_mtime_ns
        result = _save(editor.load(env_path), {}, confirmed=False)
        assert result.backup is None
        assert env_path.stat().st_mtime_ns == before
        assert not (env_path.parent / ".env.bak").exists()

    def test_refuses_when_the_file_changed_after_loading(self, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        env_path.write_text("APP_ENV=hand-edited\n", encoding="utf-8")
        with pytest.raises(editor.ConcurrentModificationError):
            _save(snapshot, {"APP_ENV": "dev"}, confirmed=False)
        assert env_path.read_text(encoding="utf-8") == "APP_ENV=hand-edited\n"

    def test_refuses_locked_fields(self, env_path: Path) -> None:
        with pytest.raises(editor.LockedFieldError):
            _save(editor.load(env_path), {"INTERVENTION_OBSERVE_TAKEOVER": "true"}, confirmed=True)

    def test_refuses_invalid_configuration_and_leaves_the_file(self, env_path: Path) -> None:
        before = env_path.read_text(encoding="utf-8")
        with pytest.raises(editor.ValidationFailedError) as caught:
            _save(
                editor.load(env_path),
                {"INTERVENTION_EVALUATION_FIRST_SEC": "70"},
                confirmed=True,
            )
        assert not caught.value.report.ok
        assert env_path.read_text(encoding="utf-8") == before

    def test_high_risk_change_needs_confirmation(self, env_path: Path) -> None:
        changes = {
            "PLAYBACK_OBSERVATION_ENABLED": "true",
            "INTERVENTION_LOOP_ENABLED": "true",
            "INTERVENTION_EXECUTE_ENABLED": "true",
        }
        with pytest.raises(editor.ConfirmationRequiredError) as caught:
            _save(editor.load(env_path), changes, confirmed=False)
        assert caught.value.keys == ("INTERVENTION_EXECUTE_ENABLED",)
        _save(editor.load(env_path), changes, confirmed=True)
        assert editor.load(env_path).values()["INTERVENTION_EXECUTE_ENABLED"] == "true"

    def test_locked_line_is_left_byte_for_byte(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        # Someone set it by hand; the editor warns but must not "fix" it.
        path.write_text(
            "INTERVENTION_OBSERVE_TAKEOVER = True  # hand edit\nAPP_ENV=local\n",
            encoding="utf-8",
        )
        snapshot = editor.load(path)
        widgets = _widgets(snapshot, INTERVENTION_OBSERVE_TAKEOVER=False, APP_ENV="dev")
        changes = editor.collect_changes(snapshot, widgets)
        assert changes == {"APP_ENV": "dev"}
        assert "takeover_enabled" in {
            issue.code for issue in editor.check(snapshot, changes).issues
        }
        _save(snapshot, changes, confirmed=False)
        assert path.read_text(encoding="utf-8") == (
            "INTERVENTION_OBSERVE_TAKEOVER = True  # hand edit\nAPP_ENV=dev\n"
        )

    def test_absent_locked_key_is_not_inserted(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_ENV=local\n", encoding="utf-8")
        snapshot = editor.load(path)
        _save(snapshot, {"APP_ENV": "dev"}, confirmed=False)
        assert "INTERVENTION_OBSERVE_TAKEOVER" not in path.read_text(encoding="utf-8")

    def test_old_backups_are_pruned(self, env_path: Path) -> None:
        for index in range(4):
            snapshot = editor.load(env_path)
            _save(snapshot, {"APP_ENV": f"env{index}"}, confirmed=False, keep=2)
        assert len(list((env_path.parent / ".env.bak").glob("*.env"))) == 2

    def test_restart_targets_follow_the_reading_process(self, env_path: Path) -> None:
        result = _save(
            editor.load(env_path),
            {"TENSION_API_TIMEOUT_MS": "3000", "TENSION_DECISION_COOLDOWN_SEC": "30"},
            confirmed=False,
        )
        assert result.restart == ("tension_bridge", "fusion_probe")


class TestDiff:
    def test_secrets_and_url_passwords_are_masked(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text(
            "SPOTIFY_CLIENT_SECRET=old-secret\n"
            "DATABASE_URL=postgresql+asyncpg://user:dbpass@localhost:5432/db\n",
            encoding="utf-8",
        )
        snapshot = editor.load(path)
        text = editor.diff(
            snapshot,
            {
                "SPOTIFY_CLIENT_SECRET": "new-secret",
                "DATABASE_URL": "postgresql+asyncpg://user:newpass@localhost:5432/db",
            },
            _EXAMPLE,
        )
        for secret in ("old-secret", "new-secret", "dbpass", "newpass"):
            assert secret not in text
        assert f"+SPOTIFY_CLIENT_SECRET={editor.REDACTED} (updated)" in text

    def test_no_changes_no_diff(self, env_path: Path) -> None:
        assert editor.diff(editor.load(env_path), {}, _EXAMPLE) == ""


class TestFindings:
    def test_problems_in_the_file_are_reported(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text(
            "INTERVENTION_EXECUTE_ENABLE=true\n"
            "SOMETHING_ELSE=1\n"
            "APP_ENV=a\n"
            "APP_ENV=b\n"
            "not a binding\n",
            encoding="utf-8",
        )
        found = editor.findings(editor.load(path), environ={"redis_url": "x", "PATH": "y"})
        assert found.unknown_keys == (
            ("INTERVENTION_EXECUTE_ENABLE", "INTERVENTION_EXECUTE_ENABLED"),
            ("SOMETHING_ELSE", None),
        )
        assert found.duplicate_keys == ("APP_ENV",)
        assert found.error_lines == (5,)
        assert found.env_overrides == ("REDIS_URL",)

    def test_retired_keys_are_reported_apart_from_unknown_ones(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("SPOTIFY_REDIRECT_URI=http://127.0.0.1:18080/cb\n", encoding="utf-8")
        found = editor.findings(editor.load(path), environ={})
        assert found.retired_keys == ("SPOTIFY_REDIRECT_URI",)
        assert found.unknown_keys == ()

    def test_values_the_backend_would_expand_are_reported(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_NAME=${USER} app\nAPP_ENV=$plain\n", encoding="utf-8")
        assert editor.findings(editor.load(path), environ={}).expanded_keys == ("APP_NAME",)

    def test_the_example_has_no_findings(self, env_path: Path) -> None:
        found = editor.findings(editor.load(env_path), environ={})
        assert found == editor.Findings((), (), (), ())


def test_create_from_example_never_overwrites(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    snapshot = editor.create_from_example(path, _EXAMPLE)
    # Byte for byte, including the CRLF a Windows checkout gives the example.
    assert snapshot.text == read_text(_EXAMPLE)
    with pytest.raises(FileExistsError):
        editor.create_from_example(path, _EXAMPLE)


def test_missing_file_without_a_template_loads_as_empty(tmp_path: Path) -> None:
    snapshot = editor.load(tmp_path / ".env", template=None)
    assert not snapshot.exists
    assert snapshot.values() == {}


class TestFromScratch:
    """A fresh machine: no .env at all, or one that predates newer settings."""

    def test_missing_file_starts_from_the_example(self, tmp_path: Path) -> None:
        snapshot = editor.load(tmp_path / ".env", _EXAMPLE)
        assert not snapshot.exists
        assert snapshot.values() == editor.load(_EXAMPLE).values()
        assert editor.missing_keys(snapshot) == ()

    def test_first_save_writes_the_whole_example_plus_the_change(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        snapshot = editor.load(path, _EXAMPLE)
        result = _save(snapshot, {"SPOTIFY_CLIENT_ID": "abc"}, confirmed=False)

        assert result.created and result.backup is None
        expected = read_text(_EXAMPLE).replace("SPOTIFY_CLIENT_ID=", "SPOTIFY_CLIENT_ID=abc", 1)
        assert read_text(path) == expected
        # Every process reads a new file for the first time.
        assert set(result.restart) == {"backend", "tension_bridge", "fusion_probe"}
        record = json.loads((tmp_path / ".env.bak" / "audit.jsonl").read_text(encoding="utf-8"))
        assert record["created_from_template"] is True

    def test_saving_without_changes_still_creates_the_file(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        result = _save(editor.load(path, _EXAMPLE), {}, confirmed=False)
        assert result.created
        assert read_text(path) == read_text(_EXAMPLE)

    def test_nothing_is_created_from_nothing(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        result = _save(editor.load(path, template=None), {}, confirmed=False)
        assert not result.created and not path.exists()

    def test_diff_of_a_new_file_is_against_the_template(self, tmp_path: Path) -> None:
        snapshot = editor.load(tmp_path / ".env", _EXAMPLE)
        text = editor.diff(snapshot, {"APP_ENV": "prod"}, _EXAMPLE)
        assert ".env.example (template)" in text
        assert "-APP_ENV=local" in text and "+APP_ENV=prod" in text
        assert text.count("\n+") == 2  # the header and the one changed line

    def test_old_file_reports_what_it_lacks(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_ENV=old\nINTERVENTION_OBSERVE_TAKEOVER\n", encoding="utf-8")
        snapshot = editor.load(path)
        missing = editor.missing_keys(snapshot)
        assert "APP_ENV" not in missing and "DATABASE_URL" in missing
        # Locked keys are never written, so they are not offered either.
        assert "INTERVENTION_OBSERVE_TAKEOVER" not in missing
        assert editor.findings(snapshot, environ={}).missing_keys == missing

    def test_fill_writes_the_values_already_in_effect(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_ENV=old\nSPOTIFY_CLIENT_SECRET=s3cret\n", encoding="utf-8")
        snapshot = editor.load(path)
        result = _save(
            snapshot, {"RECOMMENDER_BASE_URL": "http://r:1"}, confirmed=False, fill_missing=True
        )

        after = editor.load(path)
        assert editor.missing_keys(after) == ()
        values = after.values()
        assert values["APP_ENV"] == "old"
        assert values["SPOTIFY_CLIENT_SECRET"] == "s3cret"
        assert values["RECOMMENDER_BASE_URL"] == "http://r:1"
        assert (
            values["DATABASE_URL"]
            == "postgresql+asyncpg://postgres:postgres@localhost:5432/eos_music"
        )
        assert values["SPOTIFY_TOKEN"] == ""  # a secret goes in empty, to be supplied
        assert values["TENSION_DRIVER_CONTEXT_FILE"] == "config/tension_driver_context.json"
        assert "INTERVENTION_OBSERVE_TAKEOVER" not in values

        # What the backend reads is unchanged apart from the one real change.
        from app.infra.config_editor.validation import typed_values

        def as_text(raw: dict) -> dict:
            # pydantic leaves defaults unvalidated: a missing URL key is a str
            # where a written one is an HttpUrl with a trailing slash, and a
            # float field's default may be the int 5.
            def norm(value: object) -> str:
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    return repr(float(value))
                return str(value).rstrip("/")

            return {name: norm(value) for name, value in typed_values(raw).items()}

        expected = as_text({**snapshot.values(), "RECOMMENDER_BASE_URL": "http://r:1"})
        # Unset optional strings are written empty, as .env.example does.
        expected.update(spotify_token="", spotify_client_id="", llm_base_url="")
        assert as_text(values) == expected
        # Only the real change needs a restart; the fill-ins are recorded.
        assert result.restart == ("backend",)
        assert "RECOMMENDER_BASE_URL" not in result.filled and "DATABASE_URL" in result.filled
        record = json.loads(
            (tmp_path / ".env.bak" / "audit.jsonl").read_text(encoding="utf-8").splitlines()[-1]
        )
        assert "DATABASE_URL" in record["filled"]
        assert list(record["changes"]) == ["RECOMMENDER_BASE_URL"]

    def test_filled_file_loads_in_both_settings_classes(self, tmp_path: Path) -> None:
        from app.infra.settings import Settings
        from app.integrations.tension_config import TensionBridgeSettings

        path = tmp_path / ".env"
        path.write_text("APP_ENV=old\n", encoding="utf-8")
        _save(editor.load(path), {}, confirmed=False, fill_missing=True)
        Settings(_env_file=str(path))  # type: ignore[call-arg]
        TensionBridgeSettings(_env_file=str(path))  # type: ignore[call-arg]

    def test_fill_alone_is_a_save(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_ENV=old\n", encoding="utf-8")
        result = _save(editor.load(path), {}, confirmed=False, fill_missing=True)
        assert result.filled and result.restart == () and result.backup is not None

    def test_fill_follows_the_example_layout(self, tmp_path: Path) -> None:
        path = tmp_path / ".env"
        path.write_text("APP_ENV=old\n", encoding="utf-8")
        _save(editor.load(path), {}, confirmed=False, fill_missing=True)
        keys = list(editor.load(path).values())
        example_keys = [key for key in editor.load(_EXAMPLE).values() if key in keys]
        assert keys == example_keys


class TestPresets:
    @pytest.mark.parametrize("name", list(PRESETS))
    def test_each_preset_is_detected(self, name: str) -> None:
        assert detect_mode(preset_switches(name)) == name

    def test_a_combination_outside_the_table_is_custom(self) -> None:
        switches = dict.fromkeys(MODE_SWITCHES, False)
        switches["intervention_loop_enabled"] = True
        assert detect_mode(switches) is None

    def test_presets_touch_only_the_four_switches(self) -> None:
        for name in PRESETS:
            assert set(preset_switches(name)) == set(MODE_SWITCHES)
        assert "observation_forward_enabled" not in MODE_SWITCHES
        assert "intervention_observe_takeover" not in MODE_SWITCHES

    @pytest.mark.parametrize("name", list(PRESETS))
    def test_every_preset_validates_without_warnings(self, name: str, env_path: Path) -> None:
        snapshot = editor.load(env_path)
        changes = {
            key.upper(): "true" if on else "false" for key, on in preset_switches(name).items()
        }
        assert editor.check(snapshot, changes).issues == ()
