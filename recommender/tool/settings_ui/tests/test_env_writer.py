from __future__ import annotations

import io

import pytest
from dotenv import dotenv_values

from env_file import UnwritableValue, apply_changes, encode_value, managed_header, parse_env_text


_TRICKY = [
    "",
    "plain",
    "0.35",
    "http://127.0.0.1:8080/v1",
    "postgresql+asyncpg://app:p@ss@db:5432/x",
    "two words",
    "streaming user-read-email user-top-read",
    "has # hash",
    "a#b",
    "trailing space ",
    " leading space",
    "dollar $HOME",
    "almost $ {HOME}",
    "back\\slash",
    "ends with backslash\\",
    "single ' quote",
    'double " quote',
    "mixed '\" \\' \\\\",
    "中文值",
    "tab\there",
    "line1\nline2",
]


def _read(text: str) -> dict[str, str | None]:
    return dict(dotenv_values(stream=io.StringIO(text)))


@pytest.mark.parametrize("value", _TRICKY)
def test_encoded_value_reads_back_unchanged(value: str) -> None:
    assert _read(f"KEY={encode_value(value)}\n") == {"KEY": value}


@pytest.mark.parametrize("value", _TRICKY)
def test_rewritten_value_reads_back_unchanged(value: str) -> None:
    document = parse_env_text("A=1\nKEY=old\nB=2\n")

    assert _read(apply_changes(document, set_values={"KEY": value})) == {
        "A": "1", "KEY": value, "B": "2",
    }


@pytest.mark.parametrize("value", ["${HOME}", "x${A:-b}y"])
def test_interpolation_syntax_is_refused(value: str) -> None:
    with pytest.raises(UnwritableValue):
        encode_value(value)


def test_rewrite_touches_only_the_target_line() -> None:
    text = "# header\r\nA=1\r\n\r\n# about B\r\nB=2\r\nC=3\r\n"

    result = apply_changes(parse_env_text(text), set_values={"B": "20"})

    assert result == "# header\r\nA=1\r\n\r\n# about B\r\nB=20\r\nC=3\r\n"


def test_rewrite_keeps_export_spacing_and_trailing_comment() -> None:
    text = "export  A = 1   # the answer\nB=2"

    result = apply_changes(parse_env_text(text), set_values={"A": "2", "B": "3"})

    assert result == "export  A = 2   # the answer\nB=3"


def test_hash_inside_quotes_is_not_taken_for_a_comment() -> None:
    result = apply_changes(parse_env_text("A='x # y'\n"), set_values={"A": "z"})

    assert result == "A=z\n"


def test_comment_after_a_quoted_value_is_kept() -> None:
    result = apply_changes(parse_env_text('A="x" # note\n'), set_values={"A": "y"})

    assert result == "A=y # note\n"


def test_multiline_value_is_replaced_whole() -> None:
    text = 'A="l1\nl2"\nB=2\n'

    result = apply_changes(parse_env_text(text), set_values={"A": "one"})

    assert result == "A=one\nB=2\n"


def test_duplicate_rewrites_only_the_effective_last_line() -> None:
    result = apply_changes(parse_env_text("A=1\nB=2\nA=3\n"), set_values={"A": "9"})

    assert result == "A=1\nB=2\nA=9\n"
    assert _read(result)["A"] == "9"


def test_key_match_is_case_insensitive_and_keeps_the_file_spelling() -> None:
    result = apply_changes(parse_env_text("chroma_port=1\n"), set_values={"CHROMA_PORT": "2"})

    assert result == "chroma_port=2\n"


def test_remove_drops_every_line_of_the_key() -> None:
    result = apply_changes(parse_env_text("A=1\nB=2\nA=3\n"), set_values={}, remove={"A"})

    assert result == "B=2\n"


def test_new_key_gets_a_managed_section_at_the_end() -> None:
    result = apply_changes(
        parse_env_text("A=1\n"), set_values={"NEW": "x"}, sections={"NEW": "音频检索与融合"}
    )

    assert result == f"A=1\n\n{managed_header('音频检索与融合')}\nNEW=x\n"


def test_new_keys_join_an_existing_section_in_order() -> None:
    header = managed_header("audio")
    text = f"A=1\n\n{header}\nX=1\n\n# unrelated\nZ=9\n"

    result = apply_changes(
        parse_env_text(text), set_values={"Y": "2"}, sections={"Y": "audio"}
    )

    assert result == f"A=1\n\n{header}\nX=1\nY=2\n\n# unrelated\nZ=9\n"


def test_new_key_uses_the_file_line_ending_and_fixes_a_missing_final_newline() -> None:
    result = apply_changes(parse_env_text("A=1\r\nB=2"), set_values={"C": "3"}, sections={"C": "s"})

    assert result == f"A=1\r\nB=2\r\n\r\n{managed_header('s')}\r\nC=3\r\n"


def test_new_key_into_an_empty_file() -> None:
    result = apply_changes(parse_env_text(""), set_values={"A": "1"}, sections={"A": "s"})

    assert result == f"{managed_header('s')}\nA=1\n"


def test_bom_is_preserved_on_write() -> None:
    result = apply_changes(parse_env_text("﻿A=1\n"), set_values={"A": "2"})

    assert result == "﻿A=2\n"


def test_no_changes_is_the_identity() -> None:
    text = "# x\r\nexport A = 1 # c\r\n\r\nB='q'\r\nbroken line\r\n"

    assert apply_changes(parse_env_text(text), set_values={}) == text
