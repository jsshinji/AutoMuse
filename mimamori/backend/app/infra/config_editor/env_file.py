"""Reading and rewriting ``.env`` without disturbing what a person wrote.

Parsing goes through python-dotenv's own parser, the one pydantic-settings
uses, so the editor and the backend cannot disagree about what a line means.
Rewriting touches only the lines of keys that changed: comments, blank lines,
ordering, unknown keys and inline comments are kept byte for byte.

pydantic-settings reads the file with ``dotenv_values``, which expands
``${VAR}`` in every value, quoted or not, and offers no escape for it. The
editor shows raw text, so it refuses to write ``${`` (it could not mean what
it says) and reports existing values containing it (:func:`has_expansion`).
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv.parser import parse_stream


class EnvRenderError(RuntimeError):
    """A rewrite would not read back as the intended values."""


_SAFE_UNQUOTED = re.compile(r"^[^\s#'\"\r\n](?:[^#'\"\r\n]*[^\s#'\"\r\n])?$")
_LINE_ENDING = re.compile(r"(\r\n|\n|\r)$")
_EXPANSION = "${"


def has_expansion(value: str | None) -> bool:
    """Whether python-dotenv would substitute part of ``value`` when loading."""

    return value is not None and _EXPANSION in value


def render_value(value: str) -> str:
    """Quote ``value`` only when an unquoted form would read back differently.

    Single quotes are used because the only escapes python-dotenv decodes
    inside them are ``\\\\`` and ``\\'``.
    """

    if value == "" or _SAFE_UNQUOTED.match(value):
        return value
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


@dataclass(frozen=True)
class _Segment:
    text: str
    key: str | None  # upper-cased key, or None for comments / blanks / errors
    value: str | None
    error: bool = False
    line: int = 0  # 1-based line in the parsed file; 0 for text the editor added


@dataclass(frozen=True)
class EnvDocument:
    segments: tuple[_Segment, ...]

    @classmethod
    def parse(cls, text: str) -> EnvDocument:
        segments = tuple(
            _Segment(
                text=binding.original.string,
                key=binding.key.upper() if binding.key is not None else None,
                value=binding.value,
                error=binding.error,
                line=binding.original.line,
            )
            for binding in parse_stream(io.StringIO(text))
        )
        document = cls(segments)
        if document.text != text:  # pragma: no cover - parser contract
            raise EnvRenderError("the .env parser did not preserve the file text")
        return document

    @property
    def text(self) -> str:
        return "".join(segment.text for segment in self.segments)

    @property
    def newline(self) -> str:
        for segment in self.segments:
            match = _LINE_ENDING.search(segment.text)
            if match:
                return match.group(1)
        return "\n"

    def values(self) -> dict[str, str | None]:
        """Key -> raw value, the last occurrence winning as in python-dotenv.

        ``None`` means the key is written without ``=`` and so is not set.
        """

        result: dict[str, str | None] = {}
        for segment in self.segments:
            if segment.key is not None:
                result[segment.key] = segment.value
        return result

    def duplicate_keys(self) -> list[str]:
        counts: dict[str, int] = {}
        for segment in self.segments:
            if segment.key is not None:
                counts[segment.key] = counts.get(segment.key, 0) + 1
        return sorted(key for key, count in counts.items() if count > 1)

    def error_lines(self) -> list[int]:
        """1-based line numbers python-dotenv could not parse (and ignores)."""

        return [segment.line for segment in self.segments if segment.error]

    def with_updates(self, updates: Mapping[str, str], order_hint: Iterable[str] = ()) -> str:
        """Return the file text with ``updates`` (upper-case key -> value) applied.

        An existing key is rewritten in place (its last occurrence, the one
        that takes effect). A missing key is inserted after the nearest key
        that precedes it in ``order_hint`` -- normally ``.env.example`` order --
        so the file keeps the example's grouping.
        """

        updates = {key.upper(): value for key, value in updates.items()}
        for key, value in updates.items():
            if has_expansion(value):
                raise EnvRenderError(f"{key}: values containing ${{ are expanded when loaded")
        segments = list(self.segments)
        last_index = {s.key: i for i, s in enumerate(segments) if s.key is not None}

        for key, value in updates.items():
            if key in last_index:
                index = last_index[key]
                segments[index] = _Segment(
                    text=_rewrite(segments[index].text, value),
                    key=key,
                    value=value,
                )

        newline = self.newline
        hint = [key.upper() for key in order_hint]
        missing = [key for key in updates if key not in last_index]
        missing.sort(key=lambda key: hint.index(key) if key in hint else len(hint))
        for key in missing:
            line = _Segment(
                text=f"{key}={render_value(updates[key])}{newline}", key=key, value=updates[key]
            )
            position = _insert_position(segments, key, hint)
            if position > 0 and not _LINE_ENDING.search(segments[position - 1].text):
                previous = segments[position - 1]
                segments[position - 1] = _Segment(
                    previous.text + newline,
                    previous.key,
                    previous.value,
                    previous.error,
                    previous.line,
                )
            segments.insert(position, line)

        rendered = "".join(segment.text for segment in segments)
        _verify(rendered, {**self.values(), **updates})
        return rendered


def _insert_position(segments: list[_Segment], key: str, hint: list[str]) -> int:
    if key in hint:
        position_in_hint = hint.index(key)
        present = {s.key: i for i, s in enumerate(segments) if s.key is not None}
        for earlier in reversed(hint[:position_in_hint]):
            if earlier in present:
                return present[earlier] + 1
        first: dict[str | None, int] = {}
        for i, s in enumerate(segments):
            if s.key is not None:
                first.setdefault(s.key, i)
        for later in hint[position_in_hint + 1 :]:
            if later in first:
                return first[later]
    return len(segments)


def _rewrite(original: str, value: str) -> str:
    """Replace the value in one binding's text, keeping prefix, inline comment
    and line ending."""

    ending_match = _LINE_ENDING.search(original)
    ending = ending_match.group(1) if ending_match else ""
    body = original[: len(original) - len(ending)]

    prefix_match = re.match(r"^(\s*(?:export\s+)?[^=\s]+\s*=[ \t]*)", body)
    if prefix_match is None:
        # ``KEY`` with no ``=``: give it one.
        key = body.strip().removeprefix("export").strip()
        return f"{key}={render_value(value)}{ending}"

    prefix = prefix_match.group(1)
    rest = body[len(prefix) :]
    tail = _tail_after_value(rest)
    return f"{prefix}{render_value(value)}{tail}{ending}"


def _tail_after_value(rest: str) -> str:
    """The whitespace and inline comment that follow a value, if any."""

    if rest[:1] in ("'", '"'):
        quote = rest[0]
        index = 1
        while index < len(rest):
            char = rest[index]
            if char == "\\":
                index += 2
                continue
            if char == quote:
                return rest[index + 1 :]
            index += 1
        return ""
    match = re.search(r"\s+#", rest)
    return rest[match.start() :] if match else ""


def _verify(rendered: str, expected: Mapping[str, str | None]) -> None:
    actual = EnvDocument.parse(rendered).values()
    for key, value in expected.items():
        if actual.get(key) != value:
            raise EnvRenderError(
                f"{key} would read back as {actual.get(key)!r} instead of {value!r}"
            )


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path: Path) -> str | None:
    """File text with line endings untouched, or ``None`` when it is absent."""

    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def write_atomic(path: Path, text: str) -> None:
    """Write via a temporary file in the same directory and ``os.replace``, so
    a crash leaves either the old file or the new one, never half of each."""

    handle = tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(handle.name, path)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise
