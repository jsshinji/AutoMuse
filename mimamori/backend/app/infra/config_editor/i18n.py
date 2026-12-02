"""UI text in Japanese, Chinese and English.

Japanese is the default and the fallback: a key missing from the chosen
language falls back to Japanese, then to the key itself. The completeness test
keeps the fallback from ever being needed in practice.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


LANGUAGES: tuple[str, ...] = ("ja", "zh", "en")
DEFAULT_LANGUAGE = "ja"
LANGUAGE_NAMES: dict[str, str] = {"ja": "日本語", "zh": "中文", "en": "English"}

_LOCALE_DIR = Path(__file__).resolve().parent / "locales"


@lru_cache(maxsize=None)
def catalog(language: str) -> dict[str, Any]:
    return json.loads((_LOCALE_DIR / f"{language}.json").read_text(encoding="utf-8"))


def _lookup(tree: dict[str, Any], path: str) -> str | None:
    node: Any = tree
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node if isinstance(node, str) else None


def has(language: str, path: str) -> bool:
    return _lookup(catalog(language), path) is not None


def t(language: str, path: str, /, **params: Any) -> str:
    """Translate the dotted ``path``, e.g. ``t("zh", "group.observation")``."""

    if language not in LANGUAGES:
        language = DEFAULT_LANGUAGE
    text = _lookup(catalog(language), path)
    if text is None:
        text = _lookup(catalog(DEFAULT_LANGUAGE), path)
    if text is None:
        return path
    return text.format(**params) if params else text


def field_label(language: str, name: str) -> str:
    return t(language, f"field.{name}.label")


def field_note(language: str, name: str) -> str | None:
    path = f"field.{name}.note"
    if not has(language, path) and not has(DEFAULT_LANGUAGE, path):
        return None
    return t(language, path)
