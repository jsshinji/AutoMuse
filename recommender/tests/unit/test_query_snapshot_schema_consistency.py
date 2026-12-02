"""Fresh schema, migration and query-snapshot INSERT must stay aligned."""

from __future__ import annotations

import re
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_TABLE = "music_recommendation_query_snapshot"
_SERVER_MANAGED = {"created_at"}


def _schema_columns() -> set[str]:
    body = re.search(
        rf"CREATE TABLE IF NOT EXISTS {_TABLE} \((.*?)\n\);",
        (_PROJECT_ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"),
        re.DOTALL,
    )
    assert body is not None
    skip = ("--", "CONSTRAINT", "UNIQUE", "PRIMARY", "FOREIGN", "CHECK")
    return {
        line.strip().split()[0]
        for line in body.group(1).splitlines()
        if line.strip() and not line.strip().startswith(skip)
    }


def _migration_columns() -> set[str]:
    source = (
        _PROJECT_ROOT / "alembic" / "versions" / "20260922_0003_query_snapshot.py"
    ).read_text(encoding="utf-8")
    return set(re.findall(r'sa\.Column\(\s*"([a-z_]+)"', source))


def _insert_columns() -> set[str]:
    source = (
        _PROJECT_ROOT
        / "src"
        / "tan_recommender"
        / "infrastructure"
        / "repositories"
        / "recommendation_query_snapshot_repository.py"
    ).read_text(encoding="utf-8")
    body = re.search(
        rf"INSERT INTO {_TABLE} \((.*?)\)\s*\n\s*VALUES",
        source,
        re.DOTALL,
    )
    assert body is not None
    return {part.strip() for part in body.group(1).split(",") if part.strip()}


def test_schema_migration_insert_and_row_agree() -> None:
    from tan_recommender.infrastructure.repositories.recommendation_query_snapshot_repository import (
        QuerySnapshotRow,
    )

    assert _schema_columns() == _migration_columns()
    assert _insert_columns() == _schema_columns() - _SERVER_MANAGED
    assert set(QuerySnapshotRow.__annotations__) == _insert_columns()
