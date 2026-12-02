from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Any

import psycopg
from dotenv import load_dotenv


LRC_LINE_RE = re.compile(r"^\[(\d{2}):(\d{2})(?:\.(\d{1,3}))?\]\s*(.*)$")


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    chunk_text: str
    token_count: int
    start_ms: int | None
    end_ms: int | None
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ChunkBuildResult:
    processed_lyrics: int
    inserted_chunks: int
    force: bool
    target_chars: int
    max_chars: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build music.lyrics_chunks from music.lyrics.")
    parser.add_argument("--batch-size", type=int, default=int(os.getenv("LYRICS_CHUNK_BATCH_SIZE", "50")))
    parser.add_argument("--max-lyrics", type=int, default=int(os.getenv("LYRICS_CHUNK_MAX_LYRICS", "500")))
    parser.add_argument("--target-chars", type=int, default=int(os.getenv("LYRICS_CHUNK_TARGET_CHARS", "1200")))
    parser.add_argument("--max-chars", type=int, default=int(os.getenv("LYRICS_CHUNK_MAX_CHARS", "1600")))
    parser.add_argument("--force", action="store_true", help="Rebuild chunks even if lyrics already has chunks.")
    return parser.parse_args()


def load_settings() -> str:
    dotenv_file = os.getenv("DOTENV_FILE", ".env")
    load_dotenv(dotenv_path=dotenv_file)
    dsn = os.getenv("PG_DSN", "").strip()
    if not dsn:
        raise ValueError("Missing PG_DSN")
    return dsn


def estimate_token_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def normalize_block(block: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", block.strip())


def split_plain_text_into_units(text: str) -> list[str]:
    text = normalize_block(text)
    if not text:
        return []

    stanzas = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    units: list[str] = []
    for stanza in stanzas:
        if len(stanza) <= 600:
            units.append(stanza)
            continue

        lines = [line.strip() for line in stanza.splitlines() if line.strip()]
        if len(lines) > 1:
            units.extend(lines)
            continue

        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", stanza) if part.strip()]
        if sentences:
            units.extend(sentences)
        else:
            units.append(stanza)
    return units


def build_plain_text_chunks(text: str, target_chars: int, max_chars: int) -> list[Chunk]:
    units = split_plain_text_into_units(text)
    chunks: list[Chunk] = []
    current_parts: list[str] = []

    def flush() -> None:
        if not current_parts:
            return
        chunk_text = "\n\n".join(current_parts).strip()
        if not chunk_text:
            return
        chunks.append(
            Chunk(
                chunk_index=len(chunks),
                chunk_text=chunk_text,
                token_count=estimate_token_count(chunk_text),
                start_ms=None,
                end_ms=None,
                metadata={"strategy": "plain_text"},
            )
        )

    for unit in units:
        candidate = "\n\n".join([*current_parts, unit]).strip() if current_parts else unit
        if current_parts and len(candidate) > max_chars:
            flush()
            current_parts = [unit]
            continue

        current_parts.append(unit)
        current_text = "\n\n".join(current_parts)
        if len(current_text) >= target_chars:
            flush()
            current_parts = []

    flush()
    return chunks


def parse_lrc_lines(synced_text: str) -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    for raw_line in synced_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = LRC_LINE_RE.match(line)
        if not match:
            continue
        minutes = int(match.group(1))
        seconds = int(match.group(2))
        fraction_raw = match.group(3) or "0"
        if len(fraction_raw) == 1:
            milliseconds = int(fraction_raw) * 100
        elif len(fraction_raw) == 2:
            milliseconds = int(fraction_raw) * 10
        else:
            milliseconds = int(fraction_raw[:3])
        start_ms = minutes * 60_000 + seconds * 1_000 + milliseconds
        lyric_text = match.group(4).strip()
        if lyric_text:
            rows.append((start_ms, lyric_text))
    return rows


def build_synced_text_chunks(synced_text: str, target_chars: int, max_chars: int) -> list[Chunk]:
    rows = parse_lrc_lines(synced_text)
    if not rows:
        return []

    chunks: list[Chunk] = []
    current_rows: list[tuple[int, str]] = []

    def flush() -> None:
        if not current_rows:
            return
        chunk_text = "\n".join(text for _, text in current_rows).strip()
        if not chunk_text:
            return
        chunks.append(
            Chunk(
                chunk_index=len(chunks),
                chunk_text=chunk_text,
                token_count=estimate_token_count(chunk_text),
                start_ms=current_rows[0][0],
                end_ms=current_rows[-1][0],
                metadata={"strategy": "synced_text", "line_count": len(current_rows)},
            )
        )

    for row in rows:
        candidate_rows = [*current_rows, row]
        candidate_text = "\n".join(text for _, text in candidate_rows).strip()
        if current_rows and len(candidate_text) > max_chars:
            flush()
            current_rows = [row]
            continue

        current_rows.append(row)
        current_text = "\n".join(text for _, text in current_rows)
        if len(current_text) >= target_chars:
            flush()
            current_rows = []

    flush()
    return chunks


def build_chunks_for_lyrics(lyrics: dict[str, Any], target_chars: int, max_chars: int) -> list[Chunk]:
    synced_text = str(lyrics.get("synced_text") or "").strip()
    plain_text = str(lyrics.get("plain_text") or "").strip()

    if synced_text:
        chunks = build_synced_text_chunks(synced_text, target_chars, max_chars)
        if chunks:
            return chunks

    if plain_text:
        return build_plain_text_chunks(plain_text, target_chars, max_chars)

    return []


def fetch_candidate_lyrics(
    conn: psycopg.Connection[Any],
    batch_size: int,
    max_lyrics: int,
    force: bool,
) -> list[dict[str, Any]]:
    limit = max(1, min(batch_size, max_lyrics))
    sql = """
    SELECT l.id, l.song_id, l.source, l.plain_text, l.synced_text
    FROM music.lyrics l
    WHERE (
      COALESCE(NULLIF(BTRIM(l.plain_text), ''), NULL) IS NOT NULL
      OR COALESCE(NULLIF(BTRIM(l.synced_text), ''), NULL) IS NOT NULL
    )
    """
    if not force:
        sql += """
        AND NOT EXISTS (
          SELECT 1
          FROM music.lyrics_chunks lc
          WHERE lc.lyrics_id = l.id
        )
        """
    sql += """
    ORDER BY l.id
    LIMIT %s
    """

    with conn.cursor() as cur:
        cur.execute(sql, (limit,))
        columns = [item.name for item in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def replace_chunks_for_lyrics(conn: psycopg.Connection[Any], lyrics_id: int, chunks: list[Chunk]) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM music.lyrics_chunks WHERE lyrics_id = %s", (lyrics_id,))
        for chunk in chunks:
            chunk_hash = hashlib.sha256(chunk.chunk_text.encode("utf-8")).hexdigest()
            cur.execute(
                """
                INSERT INTO music.lyrics_chunks (
                  lyrics_id,
                  chunk_index,
                  chunk_text,
                  token_count,
                  start_ms,
                  end_ms,
                  chunk_hash,
                  metadata
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                """,
                (
                    lyrics_id,
                    chunk.chunk_index,
                    chunk.chunk_text,
                    chunk.token_count,
                    chunk.start_ms,
                    chunk.end_ms,
                    chunk_hash,
                    json.dumps(chunk.metadata, ensure_ascii=False),
                ),
            )


def build_lyrics_chunks_in_db(
    dsn: str,
    *,
    batch_size: int = 50,
    max_lyrics: int = 500,
    target_chars: int = 1200,
    max_chars: int = 1600,
    force: bool = False,
) -> ChunkBuildResult:
    processed_lyrics = 0
    inserted_chunks = 0

    with psycopg.connect(dsn) as conn:
        remaining = max(1, max_lyrics)
        while remaining > 0:
            current_batch_size = min(batch_size, remaining)
            lyrics_rows = fetch_candidate_lyrics(conn, current_batch_size, remaining, force)
            if not lyrics_rows:
                break

            for lyrics in lyrics_rows:
                chunks = build_chunks_for_lyrics(lyrics, target_chars, max_chars)
                replace_chunks_for_lyrics(conn, int(lyrics["id"]), chunks)
                processed_lyrics += 1
                inserted_chunks += len(chunks)

            conn.commit()
            remaining -= len(lyrics_rows)

    return ChunkBuildResult(
        processed_lyrics=processed_lyrics,
        inserted_chunks=inserted_chunks,
        force=force,
        target_chars=target_chars,
        max_chars=max_chars,
    )


def main() -> None:
    args = parse_args()
    dsn = load_settings()
    result = build_lyrics_chunks_in_db(
        dsn,
        batch_size=args.batch_size,
        max_lyrics=args.max_lyrics,
        target_chars=args.target_chars,
        max_chars=args.max_chars,
        force=args.force,
    )

    print(
        json.dumps(
            {
                "processed_lyrics": result.processed_lyrics,
                "inserted_chunks": result.inserted_chunks,
                "force": result.force,
                "target_chars": result.target_chars,
                "max_chars": result.max_chars,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
