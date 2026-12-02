"""Lossless reading of a .env file.

Parsing goes through python-dotenv's own ``parse_stream``, the parser that
pydantic-settings uses, so keys and values here are exactly what the service
reads. Each binding keeps its original text, so joining the originals
reproduces the file byte for byte -- the property the P2 writer relies on to
touch nothing but the lines it changes.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv.parser import parse_stream


_BOM = "﻿"


@dataclass(frozen=True, slots=True)
class EnvEntry:
    """One binding, comment, blank line or unparseable line of the file."""

    key: str | None
    value: str | None
    raw: str
    line: int
    error: bool

    @property
    def is_assignment(self) -> bool:
        return self.key is not None and not self.error


@dataclass(frozen=True, slots=True)
class EnvDocument:
    path: Path
    exists: bool
    entries: tuple[EnvEntry, ...]
    sha256: str
    has_bom: bool

    def render(self) -> str:
        return (_BOM if self.has_bom else "") + "".join(entry.raw for entry in self.entries)

    def values(self) -> dict[str, str | None]:
        """Key -> value as the service sees it; a later duplicate wins."""
        return {entry.key: entry.value for entry in self.assignments()}

    def assignments(self) -> list[EnvEntry]:
        return [entry for entry in self.entries if entry.is_assignment]

    def errors(self) -> list[EnvEntry]:
        return [entry for entry in self.entries if entry.error]

    def duplicates(self) -> dict[str, list[int]]:
        lines: dict[str, list[int]] = {}
        for entry in self.assignments():
            lines.setdefault(entry.key, []).append(entry.line)
        return {key: found for key, found in lines.items() if len(found) > 1}

    def line_of(self, key: str) -> int | None:
        """Line of the binding that takes effect for ``key``."""
        found = [entry.line for entry in self.assignments() if entry.key == key]
        return found[-1] if found else None


# Written bare only if python-dotenv reads it back unchanged: no whitespace,
# quotes, '#', '$' (``${VAR}`` interpolation) or backslash.
_BARE_VALUE = re.compile(r"[A-Za-z0-9_.,:/@+=%*?&~^!|<>()\[\]{}-]*")
_ASSIGNMENT = re.compile(
    r"^(?P<prefix>\s*(?:export\s+)?(?P<key>[^=\s]+)\s*=[ \t]*)"
    r"(?P<value>.*?)"
    r"(?P<comment>[ \t]+#[^'\"\r\n]*)?"
    r"(?P<newline>\r\n|\n|\r)?$",
    re.S,
)


class UnwritableValue(ValueError):
    """The value cannot be stored so that python-dotenv reads it back as is."""


def encode_value(value: str) -> str:
    """Spell ``value`` so python-dotenv (and so the service) reads it back as is.

    Anything not trivially safe is single-quoted; python-dotenv only decodes
    ``\\\\`` and ``\\'`` there. ``${`` is refused: python-dotenv expands
    ``${VAR}`` in every quoting style and has no escape for it, so such a
    value cannot reach the service unchanged however it is written.
    """
    if "${" in value:
        raise UnwritableValue("值中包含 ${，读取 .env 时会被当作变量展开，无法原样保存")
    if _BARE_VALUE.fullmatch(value):
        return value
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _newline_of(document: EnvDocument) -> str:
    for entry in document.entries:
        if entry.raw.endswith("\r\n"):
            return "\r\n"
        if entry.raw.endswith("\n"):
            return "\n"
    return "\n"


def _rewrite(entry: EnvEntry, value: str) -> str:
    match = _ASSIGNMENT.match(entry.raw)
    if match is None:  # pragma: no cover - parse_stream only yields such lines
        raise ValueError(f"cannot rewrite line {entry.line}")
    # The comment group cannot contain a quote, so a '#' inside a quoted value
    # never matches it; what does match is a real trailing comment.
    return f"{match['prefix']}{encode_value(value)}{match['comment'] or ''}{match['newline'] or ''}"


def _is_assignment_text(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and not stripped.startswith("#")


def managed_header(section: str) -> str:
    return f"# --- managed by settings UI: {section} ---"


def apply_changes(
    document: EnvDocument,
    *,
    set_values: dict[str, str],
    remove: set[str] = frozenset(),
    sections: dict[str, str] | None = None,
) -> str:
    """Return the file text with ``set_values`` written and ``remove`` deleted.

    Keys are env names as spelled in the file. An existing key is rewritten
    in place on the line that takes effect (the last duplicate), keeping its
    ``export`` prefix, spacing, trailing comment and line ending. Earlier
    duplicates of a set key are left alone; a removed key loses every line.
    A new key goes under a ``managed by settings UI`` header for its section
    (``sections[key]``), which is created at the end of the file if missing.
    Every other line is kept byte for byte.
    """
    sections = sections or {}
    newline = _newline_of(document)
    removed = {key.upper() for key in remove}
    pending = {key.upper(): (key, value) for key, value in set_values.items()}
    effective_line = {
        key.upper(): document.line_of(key) for key in document.values()
    }

    lines: list[str] = []
    for entry in document.entries:
        upper = entry.key.upper() if entry.is_assignment else None
        if upper is not None and upper in removed:
            continue
        if upper is not None and upper in pending and effective_line[upper] == entry.line:
            _, value = pending.pop(upper)
            lines.append(_rewrite(entry, value))
            continue
        lines.append(entry.raw)

    for key, value in pending.values():
        header = managed_header(sections.get(key, "other"))
        new_line = f"{key}={encode_value(value)}{newline}"
        # python-dotenv folds blank lines and comments into one entry, so the
        # header is looked for among the lines of each entry.
        header_at = next(
            (index for index, text in enumerate(lines) if header in text.splitlines()), None
        )
        if header_at is None:
            if lines and not lines[-1].endswith(("\n", "\r")):
                lines[-1] += newline
            if lines and lines[-1].strip():
                lines.append(newline)
            lines += [header + newline, new_line]
            continue
        # After the last assignment of that section's block.
        insert_at = header_at + 1
        while insert_at < len(lines) and _is_assignment_text(lines[insert_at]):
            insert_at += 1
        if not lines[insert_at - 1].endswith(("\n", "\r")):
            lines[insert_at - 1] += newline
        lines.insert(insert_at, new_line)

    return (_BOM if document.has_bom else "") + "".join(lines)


def parse_env_text(text: str, *, path: Path = Path(".env"), sha256: str = "") -> EnvDocument:
    has_bom = text.startswith(_BOM)
    body = text[1:] if has_bom else text
    entries = tuple(
        EnvEntry(
            key=binding.key,
            value=binding.value,
            raw=binding.original.string,
            line=binding.original.line,
            error=binding.error,
        )
        for binding in parse_stream(io.StringIO(body, newline=""))
    )
    return EnvDocument(path=path, exists=True, entries=entries, sha256=sha256, has_bom=has_bom)


def read_env_file(path: Path) -> EnvDocument:
    if not path.is_file():
        return EnvDocument(path=path, exists=False, entries=(), sha256="", has_bom=False)
    data = path.read_bytes()
    # newline="" semantics: keep CRLF/LF exactly as stored.
    text = data.decode("utf-8")
    return parse_env_text(text, path=path, sha256=hashlib.sha256(data).hexdigest())
