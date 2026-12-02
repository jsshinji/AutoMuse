from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Chinese working edition -> Japanese edition handed to customers.
JAPANESE_EDITIONS = {
    "readme.md": "readme.ja.md",
    "docs/tutorial.md": "docs/tutorial.ja.md",
}
HEADING = re.compile(r"^#{2,3} ", re.MULTILINE)
POWERSHELL_BLOCK = re.compile(r"^```powershell\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _commands(text: str) -> list[str]:
    return [
        line
        for block in POWERSHELL_BLOCK.findall(text)
        for line in block.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


@pytest.mark.parametrize("chinese", sorted(JAPANESE_EDITIONS))
def test_japanese_edition_keeps_structure_and_commands_of_chinese_one(chinese: str) -> None:
    # The Chinese editions are maintained first; a change there must reach the
    # Japanese edition as well.
    source = (ROOT / chinese).read_text(encoding="utf-8")
    japanese = (ROOT / JAPANESE_EDITIONS[chinese]).read_text(encoding="utf-8")
    assert len(HEADING.findall(japanese)) == len(HEADING.findall(source))
    assert _commands(japanese) == _commands(source)
