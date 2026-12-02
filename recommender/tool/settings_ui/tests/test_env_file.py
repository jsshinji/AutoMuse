from __future__ import annotations

from pathlib import Path

import pytest
from dotenv import dotenv_values

from env_file import parse_env_text, read_env_file


_SAMPLES = {
    "lf": "# comment\nA=1\n\nB=two words\n",
    "crlf": "# comment\r\nA=1\r\n\r\nB=2\r\n",
    "no_trailing_newline": "A=1\nB=2",
    "quoted": 'SCOPE="streaming user-read-email"\nX=\'single # not a comment\'\n',
    "inline_comment": "A=1 # trailing comment\n",
    "hash_in_value": 'URL="http://h/#frag"\n',
    "export": "export A=1\n",
    "empty_value": "A=\nB=''\n",
    "no_equals": "A\nB=1\n",
    "multiline": 'A="line1\nline2"\nB=1\n',
    "duplicate": "A=1\nB=2\nA=3\n",
    "unparseable": "A=1\n==broken\nB=2\n",
    "unicode": "# 中文注释\nNAME=歌词\n",
    "bom": "﻿A=1\nB=2\n",
}


@pytest.mark.parametrize("name", sorted(_SAMPLES))
def test_render_reproduces_the_file_exactly(name: str) -> None:
    text = _SAMPLES[name]

    assert parse_env_text(text).render() == text


@pytest.mark.parametrize("name", sorted(set(_SAMPLES) - {"bom"}))
def test_values_match_what_python_dotenv_reads(name: str, tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_bytes(_SAMPLES[name].encode("utf-8"))

    assert read_env_file(path).values() == dict(dotenv_values(path))


def test_read_is_byte_exact_and_hashed(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    data = "# x\r\nA=1\r\n".encode("utf-8")
    path.write_bytes(data)

    document = read_env_file(path)

    assert document.render().encode("utf-8") == data
    assert len(document.sha256) == 64


def test_missing_file_is_an_empty_document(tmp_path: Path) -> None:
    document = read_env_file(tmp_path / "missing.env")

    assert document.exists is False
    assert document.values() == {}


def test_duplicates_report_every_line_and_the_last_wins() -> None:
    document = parse_env_text(_SAMPLES["duplicate"])

    assert document.duplicates() == {"A": [1, 3]}
    assert document.values()["A"] == "3"
    assert document.line_of("A") == 3


def test_unparseable_lines_are_reported() -> None:
    document = parse_env_text(_SAMPLES["unparseable"])

    assert [entry.line for entry in document.errors()] == [2]
    assert document.values() == {"A": "1", "B": "2"}


def test_bom_is_detected_and_kept() -> None:
    document = parse_env_text(_SAMPLES["bom"])

    assert document.has_bom is True
    assert document.values() == {"A": "1", "B": "2"}


def test_key_without_equals_has_no_value() -> None:
    assert parse_env_text(_SAMPLES["no_equals"]).values() == {"A": None, "B": "1"}
