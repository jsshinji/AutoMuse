"""Rewriting ``.env`` must touch only what changed and read back exactly.

The editor's promise is "a person's file survives": comments, ordering, CRLF
line endings, inline comments, unknown keys. And whatever it writes must mean
the same thing to pydantic-settings as it does to the editor, or the UI would
show one value while the backend runs with another.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from dotenv import dotenv_values

from app.infra.config_editor.env_file import (
    EnvDocument,
    EnvRenderError,
    read_text,
    render_value,
    write_atomic,
)
from app.infra.settings import Settings


_EXAMPLE = Path(__file__).resolve().parents[1] / "backend" / ".env.example"

_TRICKY = (
    "# header comment\r\n"
    "\r\n"
    "A=1\r\n"
    "export B = 'x y' # quoted with comment\r\n"
    "C=plain # inline\r\n"
    "D\r\n"
    "this line is not valid\r\n"
    "UNKNOWN_KEY=keep me\r\n"
    "A=2\r\n"
    "LAST=no-newline"
)


@pytest.mark.parametrize(
    "text", [_TRICKY, _EXAMPLE.read_text(encoding="utf-8")], ids=["tricky", "example"]
)
def test_parse_and_render_without_changes_is_byte_identical(text: str) -> None:
    document = EnvDocument.parse(text)
    assert document.text == text
    assert document.with_updates({}) == text


def test_values_follow_python_dotenv() -> None:
    document = EnvDocument.parse(_TRICKY)
    values = document.values()
    assert values["A"] == "2"  # last occurrence wins
    assert values["B"] == "x y"
    assert values["C"] == "plain"
    assert values["D"] is None
    assert document.duplicate_keys() == ["A"]
    assert document.error_lines() == [7]


def test_updating_one_key_changes_only_its_line() -> None:
    before = _EXAMPLE.read_text(encoding="utf-8")
    after = EnvDocument.parse(before).with_updates({"INTERVENTION_LOOP_ENABLED": "true"})
    changed = [
        (old, new)
        for old, new in zip(before.splitlines(), after.splitlines(), strict=True)
        if old != new
    ]
    assert changed == [("INTERVENTION_LOOP_ENABLED=false", "INTERVENTION_LOOP_ENABLED=true")]


def test_prefix_inline_comment_and_crlf_are_kept() -> None:
    after = EnvDocument.parse(_TRICKY).with_updates({"B": "z", "C": "new"})
    assert "export B = z # quoted with comment\r\n" in after
    assert "C=new # inline\r\n" in after


def test_the_effective_duplicate_is_the_one_rewritten() -> None:
    after = EnvDocument.parse(_TRICKY).with_updates({"A": "3"})
    assert after.startswith("# header comment\r\n\r\nA=1\r\n")
    assert "A=3\r\n" in after
    assert EnvDocument.parse(after).values()["A"] == "3"


def test_key_without_equals_gets_a_value() -> None:
    after = EnvDocument.parse(_TRICKY).with_updates({"D": "4"})
    assert "D=4\r\n" in after


def test_missing_key_is_inserted_after_its_example_predecessor() -> None:
    text = "FIRST=1\nTHIRD=3\n"
    after = EnvDocument.parse(text).with_updates({"SECOND": "2"}, ["FIRST", "SECOND", "THIRD"])
    assert after == "FIRST=1\nSECOND=2\nTHIRD=3\n"


def test_missing_key_goes_before_its_successor_when_nothing_precedes_it() -> None:
    after = EnvDocument.parse("THIRD=3\n").with_updates({"FIRST": "1"}, ["FIRST", "THIRD"])
    assert after == "FIRST=1\nTHIRD=3\n"


def test_appending_to_a_file_without_trailing_newline() -> None:
    after = EnvDocument.parse("LAST=x").with_updates({"NEW": "y"})
    assert after == "LAST=x\nNEW=y\n"


def test_new_lines_use_the_file_line_ending() -> None:
    after = EnvDocument.parse("A=1\r\n").with_updates({"B": "2"})
    assert after == "A=1\r\nB=2\r\n"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "simple",
        "with spaces inside",
        "has # hash",
        "  leading and trailing  ",
        "it's quoted",
        'double "quotes"',
        "a lone $ sign",
        r"C:\path\to\file",
        r"back\\slash and \' quote",
        "multi\nline",
    ],
)
def test_rendered_values_read_back_identically(value: str, tmp_path: Path) -> None:
    rendered = EnvDocument.parse("KEY=old\n").with_updates({"KEY": value})
    path = tmp_path / ".env"
    path.write_text(rendered, encoding="utf-8", newline="")
    # python-dotenv with interpolation, exactly as pydantic-settings reads it.
    assert dotenv_values(path)["KEY"] == value


def test_unquoted_form_is_used_when_it_is_safe() -> None:
    assert render_value("http://127.0.0.1:18081") == "http://127.0.0.1:18081"
    assert render_value("streaming user-read-email") == "streaming user-read-email"
    assert render_value("a#b").startswith("'")


def test_pydantic_settings_reads_what_the_editor_wrote(tmp_path: Path) -> None:
    text = EnvDocument.parse(_EXAMPLE.read_text(encoding="utf-8")).with_updates(
        {"INTERVENTION_CALM_DOWN_LOW": "1.25", "APP_NAME": "name with # hash"}
    )
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8", newline="")
    settings = Settings(_env_file=str(path))  # type: ignore[call-arg]
    assert settings.intervention_calm_down_low == 1.25
    assert settings.app_name == "name with # hash"


def test_values_that_would_be_expanded_are_refused() -> None:
    """python-dotenv expands ${VAR} inside every kind of quote and has no
    escape for it, so such a value cannot be written to mean what it says."""

    with pytest.raises(EnvRenderError, match="KEY"):
        EnvDocument.parse("KEY=old\n").with_updates({"KEY": "path ${HOME}/x"})


def test_render_verification_catches_a_value_that_would_not_read_back(monkeypatch) -> None:
    from app.infra.config_editor import env_file

    monkeypatch.setattr(env_file, "render_value", lambda value: value)  # no quoting at all
    with pytest.raises(EnvRenderError):
        EnvDocument.parse("KEY=old\n").with_updates({"KEY": "broken # comment"})


def test_write_atomic_replaces_the_file_and_leaves_no_temporaries(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("A=1\n", encoding="utf-8")
    write_atomic(path, "A=2\r\n")
    assert read_text(path) == "A=2\r\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == [".env"]


def test_read_text_of_a_missing_file_is_none(tmp_path: Path) -> None:
    assert read_text(tmp_path / "absent") is None
