from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DbViewerTableInfo(BaseModel):
    table_name: str
    row_count: int = 0


class DbViewerTablesResponse(BaseModel):
    generated_at_utc: datetime
    tables: list[DbViewerTableInfo] = Field(default_factory=list)


class DbViewerTableRowsResponse(BaseModel):
    generated_at_utc: datetime
    table_name: str
    limit: int
    offset: int
    total_rows: int = 0
    rows: list[dict[str, Any]] = Field(default_factory=list)


class DbViewerChromaItem(BaseModel):
    track_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    document: str | None = None
    embedding_dim: int | None = None
    embedding_preview: list[float] | None = None


class DbViewerChromaRecordsResponse(BaseModel):
    generated_at_utc: datetime
    limit: int
    offset: int
    include_embeddings: bool = False
    available: bool = False
    init_error: str | None = None
    persist_path: str
    collection_name: str
    total_rows: int | None = None
    rows: list[DbViewerChromaItem] = Field(default_factory=list)

