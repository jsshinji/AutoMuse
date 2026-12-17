"""The Gradio wiring of tools/settings_ui.py, driven without a browser.

The handlers are called the way Gradio calls them: positional values in the
order of each event's inputs. This catches wiring mistakes -- an output list
that does not match what a handler returns, a handler that drops the user's
edits on a language switch -- that unit tests of config_editor cannot see.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("gradio")

from app.infra.config_editor import editor, preflight  # noqa: E402
from app.infra.config_editor.presets import MODE_SWITCHES  # noqa: E402
from tools import settings_ui  # noqa: E402


_EXAMPLE = Path(__file__).resolve().parents[1] / "backend" / ".env.example"


@pytest.fixture
def env_path(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    shutil.copyfile(_EXAMPLE, path)
    return path


@pytest.fixture
def demo(env_path: Path) -> Any:
    return settings_ui.build_ui(env_path=env_path, example_path=_EXAMPLE)


def _fn(demo: Any, name: str) -> Any:
    matches = [block_fn for block_fn in demo.fns.values() if block_fn.name == name]
    assert matches, name
    return matches[0]


def _form(demo: Any, snapshot: editor.Snapshot, **overrides: Any) -> list[Any]:
    widgets = editor.initial_widget_values(snapshot)
    widgets.update(overrides)
    return [widgets[key] for key in demo.form_field_keys] + [False for _ in demo.form_clear_keys]


def _switches(snapshot: editor.Snapshot) -> list[bool]:
    widgets = editor.initial_widget_values(snapshot)
    return [widgets[name.upper()] for name in MODE_SWITCHES]


def _markdown(outputs: list[Any]) -> str:
    return "\n".join(value for value in outputs if isinstance(value, str))


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Replace the deployment check's probes; records the values it was given."""

    seen: list[dict] = []

    def fake_run(raw: dict, **_: Any) -> list[preflight.Check]:
        seen.append(dict(raw))
        return [preflight.Check("database", "ok", "db_at_head", {"database": "d", "revision": "r"})]

    monkeypatch.setattr(settings_ui.preflight, "run", fake_run)
    return seen


def test_every_handler_returns_one_value_per_output(
    demo: Any, env_path: Path, no_network: list
) -> None:
    snapshot = editor.load(env_path)
    cases = {
        "on_refresh": ["ja"],
        "on_create": ["ja"],
        "on_language": ["en", snapshot, *_switches(snapshot)],
        "on_preset": ["phase_a_shadow", "ja", *_switches(snapshot)],
        "on_switch": ["ja", *_switches(snapshot)],
        "on_validate": [snapshot, "ja", False, *_form(demo, snapshot)],
        "on_preflight": [snapshot, "ja", False, *_form(demo, snapshot)],
        "on_save": [snapshot, "ja", False, False, *_form(demo, snapshot)],
    }
    for name, args in cases.items():
        block_fn = _fn(demo, name)
        assert len(args) == len(block_fn.inputs), name
        result = block_fn.fn(*args)
        result = list(result) if isinstance(result, (list, tuple)) else [result]
        assert len(result) == len(block_fn.outputs), name


def test_refresh_starts_in_japanese_and_reports_the_file(demo: Any, env_path: Path) -> None:
    outputs = _fn(demo, "on_refresh").fn("ja")
    assert outputs[0] == "ja"
    text = _markdown(outputs)
    assert str(env_path) in text
    assert "問題は見つかりませんでした" in text


def test_language_switch_relabels_without_touching_values(demo: Any, env_path: Path) -> None:
    snapshot = editor.load(env_path)
    outputs = _fn(demo, "on_language").fn("en", snapshot, *_switches(snapshot))
    assert outputs[0] == "en"
    field_updates = outputs[2 : 2 + len(demo.form_field_keys)]
    assert all("value" not in update for update in field_updates)
    labels = {update["label"] for update in field_updates}
    assert any(label.startswith("Execute interventions") for label in labels)


def test_preset_sets_the_switches_and_names_the_mode(demo: Any, env_path: Path) -> None:
    snapshot = editor.load(env_path)
    *switches, mode = _fn(demo, "on_preset").fn("phase_b_execute", "en", *_switches(snapshot))
    assert tuple(switches) == (True, True, True, False)
    assert "Phase B" in mode


def test_save_needs_confirmation_for_execute_then_writes(demo: Any, env_path: Path) -> None:
    snapshot = editor.load(env_path)
    form = _form(
        demo,
        snapshot,
        PLAYBACK_OBSERVATION_ENABLED=True,
        INTERVENTION_LOOP_ENABLED=True,
        INTERVENTION_EXECUTE_ENABLED=True,
    )
    save = _fn(demo, "on_save").fn

    refused = save(snapshot, "en", False, False, *form)
    assert "Tick the confirmation box" in _markdown(refused)
    assert env_path.read_text(encoding="utf-8") == _EXAMPLE.read_text(encoding="utf-8")

    saved = save(snapshot, "en", True, False, *form)
    text = _markdown(saved)
    assert "Saved." in text and "Restart required to take effect: backend" in text
    assert editor.load(env_path).values()["INTERVENTION_EXECUTE_ENABLED"] == "true"


def test_save_refuses_after_an_outside_edit(demo: Any, env_path: Path) -> None:
    snapshot = editor.load(env_path)
    env_path.write_text("APP_NAME=hand\n", encoding="utf-8")
    outputs = _fn(demo, "on_save").fn(
        snapshot, "en", False, False, *_form(demo, snapshot, APP_NAME="x")
    )
    assert "changed outside the editor" in _markdown(outputs)
    assert env_path.read_text(encoding="utf-8") == "APP_NAME=hand\n"


def test_locked_field_is_rendered_read_only(demo: Any) -> None:
    locked = [
        block
        for block in demo.blocks.values()
        if getattr(block, "info", None) and "INTERVENTION_OBSERVE_TAKEOVER" in str(block.info)
    ]
    assert locked and all(block.interactive is False for block in locked)


def test_secrets_are_password_boxes(demo: Any) -> None:
    secret_boxes = [
        block for block in demo.blocks.values() if getattr(block, "type", None) == "password"
    ]
    assert len(secret_boxes) == 1


# ---------------------------------------------------------------------------
# Deployment from scratch
# ---------------------------------------------------------------------------


def test_a_missing_file_is_created_complete_by_a_plain_save(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    demo = settings_ui.build_ui(env_path=env_path, example_path=_EXAMPLE)
    outputs = _fn(demo, "on_refresh").fn("en")
    assert "The form below shows .env.example" in _markdown(outputs)
    assert outputs[-1]["visible"] is False  # nothing to fill in a new file

    snapshot = editor.load(env_path, _EXAMPLE)
    form = _form(demo, snapshot, APP_NAME="prod")
    report, _ = _fn(demo, "on_validate").fn(snapshot, "en", False, *form)
    assert "Saving creates .env" in report

    saved = _markdown(_fn(demo, "on_save").fn(snapshot, "en", False, False, *form))
    assert "Created .env." in saved
    assert "backend, TAN_tension bridge, Fusion coverage probe" in saved
    # Byte for byte, line endings included: the example with one line changed.
    expected = editor.load(_EXAMPLE).text.replace("APP_NAME=EOS Music PoC API", "APP_NAME=prod")
    assert editor.load(env_path).text == expected


def test_an_old_file_is_offered_and_given_the_keys_it_lacks(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("APP_NAME=old\n", encoding="utf-8")
    demo = settings_ui.build_ui(env_path=env_path, example_path=_EXAMPLE)

    outputs = _fn(demo, "on_refresh").fn("en")
    assert "keys are not in the file" in _markdown(outputs)
    assert outputs[-1]["visible"] is True

    snapshot = editor.load(env_path)
    form = _form(demo, snapshot)
    report, diff = _fn(demo, "on_validate").fn(snapshot, "en", True, *form)
    assert "will be added with the values in effect now" in report
    assert "+DATABASE_URL=" in diff

    saved = _markdown(_fn(demo, "on_save").fn(snapshot, "en", False, True, *form))
    assert "Keys added:" in saved and "Restart required" not in saved
    assert editor.missing_keys(editor.load(env_path)) == ()


def test_the_deployment_check_sees_unsaved_edits(
    demo: Any, env_path: Path, no_network: list
) -> None:
    snapshot = editor.load(env_path)
    url = "postgresql+asyncpg://u:p@db:5432/x"
    text = _fn(demo, "on_preflight").fn(
        snapshot, "en", False, *_form(demo, snapshot, DATABASE_URL=url)
    )
    assert no_network[-1]["DATABASE_URL"] == url
    assert "Database" in text and "OK 1" in text
    assert editor.load(env_path).values()["DATABASE_URL"] != url  # nothing saved


@pytest.mark.parametrize("language", ["ja", "zh", "en"])
def test_header_names_a_retired_key_as_deletable(language: str, tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("SPOTIFY_REDIRECT_URI=http://127.0.0.1:18080/cb\n", encoding="utf-8")
    snapshot = editor.load(path)
    text = settings_ui.header_markdown(language, snapshot, editor.findings(snapshot, environ={}))
    assert "`SPOTIFY_REDIRECT_URI`" in text
    assert "retired." not in text and "ui.retired_key" not in text


@pytest.mark.parametrize("language", ["ja", "zh", "en"])
def test_preflight_markdown_fills_every_placeholder(language: str) -> None:
    checks = [
        preflight.Check(
            "database",
            "error",
            "db_unreachable",
            {"host": "h", "port": "5432", "database": "d", "user": "u", "container": "c"},
            "db_start",
        ),
        preflight.Check(
            "driver_context",
            "warning",
            "driver_context_missing",
            {"path": r"C:\b\config\x.json", "example": r"C:\b\config\e.json"},
            "driver_context_copy",
        ),
    ]
    text = settings_ui.preflight_markdown(language, checks)
    assert "{" not in text and "preflight." not in text
    # The fix's code block gets the raw path; the message shows it as code.
    assert r'Copy-Item "C:\b\config\e.json" "C:\b\config\x.json"' in text
    assert r"`C:\b\config\x.json`" in text
    assert "docker run" in text and "POSTGRES_DB=d" in text
