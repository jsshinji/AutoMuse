"""Pytest bootstrap for the TAN_recommender test suite.

The package lives under ``src/`` (``[tool.setuptools.packages.find] where=["src"]``).
When the project is installed editable (``pip install -e .``) this is redundant,
but adding ``src`` to ``sys.path`` lets the suite also run from a bare checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_ROOT = _PROJECT_ROOT / "src"

if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))
