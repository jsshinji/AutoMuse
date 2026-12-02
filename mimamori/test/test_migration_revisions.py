from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_revision_ids_fit_alembic_version_column() -> None:
    """PostgreSQL's default Alembic version column is VARCHAR(32)."""
    config = Config()
    config.set_main_option(
        "script_location",
        str(Path(__file__).resolve().parents[1] / "backend" / "migrations"),
    )
    script = ScriptDirectory.from_config(config)

    oversized_revisions = [
        revision.revision
        for revision in script.walk_revisions()
        if len(revision.revision) > 32
    ]

    assert oversized_revisions == []
