#!/usr/bin/env python3
"""Map local WAV/MP3 files to main database tracks and validate a build manifest."""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import sys
from pathlib import Path

# Run directly as well as through the installed package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dotenv import dotenv_values
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from tan_audio_vdb.pipeline.local_manifest import (
    generate_manifest,
    initialize_mapping,
    write_catalog_csv,
    write_json_atomic,
    write_manifest_atomic,
)
from tan_audio_vdb.store.main_catalog import CatalogTrack, load_catalog


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--audio-root", type=Path, default=Path("audio"))
    parser.add_argument("--mapping", type=Path, default=None)
    parser.add_argument("--catalog", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument(
        "--init-mapping",
        action="store_true",
        help="write the track catalog and append unmapped files to the CSV",
    )
    parser.add_argument("--expected-seconds", type=float, default=30.0)
    parser.add_argument("--duration-tolerance", type=float, default=5.0)
    return parser


def database_url(env_file: Path) -> str:
    values: dict[str, str | None] = dict(dotenv_values(env_file))
    values.update(os.environ)
    url = (values.get("DATABASE_URL") or "").strip()
    if not url:
        raise ValueError(f"DATABASE_URL is not set in {env_file} or the environment")
    return url


def read_catalog(url: str) -> dict[str, CatalogTrack]:
    async def run() -> dict[str, CatalogTrack]:
        engine = create_async_engine(url)
        try:
            return await load_catalog(engine)
        finally:
            await engine.dispose()

    try:
        catalog = asyncio.run(run())
    except (OSError, SQLAlchemyError) as exc:
        # The driver error, not SQLAlchemy's wrapper, which repeats the whole query.
        cause = getattr(exc, "orig", None) or exc
        detail = (str(cause).splitlines() or [""])[0]
        raise ValueError(
            f"cannot read tracks from the main music database ({type(cause).__name__}: "
            f"{detail}); check DATABASE_URL and that the main database is built"
        ) from exc
    if not catalog:
        raise ValueError("the main music database contains no tracks")
    return catalog


def main() -> int:
    args = make_parser().parse_args()
    mapping = args.mapping or args.audio_root / "tracks.csv"
    catalog_csv = args.catalog or args.audio_root / "catalog.csv"
    manifest = args.manifest or args.audio_root / "manifest.jsonl"
    report = args.report or args.audio_root / "manifest-report.json"
    # Avoid replacing audio, CSV, or manifest with another output through a mistaken argument.
    paths = (mapping.resolve(), catalog_csv.resolve(), manifest.resolve(), report.resolve())
    if len(set(paths)) != len(paths) or any(
        path.suffix.lower() in {".wav", ".mp3"} for path in paths
    ):
        print(
            "ERROR: mapping, catalog, manifest and report must be distinct non-audio paths",
            file=sys.stderr,
        )
        return 2
    try:
        catalog = read_catalog(database_url(args.env_file))
        if args.init_mapping:
            write_catalog_csv(catalog_csv, catalog)
            total, added, named_by_id = initialize_mapping(args.audio_root, mapping, catalog)
            print(f"Catalog ready: tracks={len(catalog)}; catalog={catalog_csv}")
            print(
                f"CSV ready: rows={total} new_files={added} named_by_track_id={named_by_id}; "
                f"mapping={mapping}"
            )
            if total:
                print(
                    "Fill spotify_track_id for each row from the catalog, save as UTF-8 CSV, "
                    "then run without --init-mapping."
                )
            else:
                print("All files are named by track ID; run without --init-mapping.")
            return 0
        result = generate_manifest(
            args.audio_root,
            mapping,
            catalog,
            expected_seconds=args.expected_seconds,
            duration_tolerance=args.duration_tolerance,
        )
        write_json_atomic(report, result.report())
        for warning in result.warnings:
            print(f"WARN: {warning}")
        for error in result.errors:
            print(f"ERROR: {error}")
        if result.errors:
            print(f"Manifest: FAIL; existing manifest was kept; report={report}")
            return 2
        write_manifest_atomic(manifest, result)
        print(
            f"Manifest: {result.status.upper()}; tracks={len(result.entries)} "
            f"tracks_without_audio={len(result.tracks_without_audio)}"
        )
        print(f"manifest={manifest}; report={report}")
        return 0
    except (OSError, ValueError, csv.Error) as exc:
        print(f"ERROR: {exc}; existing manifest was kept", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
