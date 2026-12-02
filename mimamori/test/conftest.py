"""Pytest bootstrap for the TAN_mimamori test suite.

The backend application package lives under ``backend/app`` and is imported
as ``app.*``. This suite sits outside ``backend``, so it puts ``backend`` on
``sys.path`` before collection.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_ROOT = _PROJECT_ROOT / "backend"

if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))
