from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any


_SYNC_SOURCE_CHOICES = (
    "recently_played",
    "saved_tracks",
    "playlists",
    "top_tracks",
)


def _bootstrap_python_path() -> None:
    """Allow running this script directly in IDE debug without editable install."""
    repo_root = Path(__file__).resolve().parent.parent
    src_root = (repo_root / "src").resolve()
    if src_root.exists():
        src_root_str = str(src_root)
        if src_root_str not in sys.path:
            sys.path.insert(0, src_root_str)


_bootstrap_python_path()

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine
from tan_recommender.schemas.sync_models import SpotifySyncRequest
from tan_recommender.application.core.spotify_user_data_sync_service import SpotifyUserDataSyncService
from tan_recommender.application.track_features.builder import TrackFeatureBuilderService


def _parse_sources(raw: str) -> list[str]:
    values = [part.strip() for part in raw.split(",") if part.strip()]
    if not values:
        return list(_SYNC_SOURCE_CHOICES)
    invalid = sorted({value for value in values if value not in _SYNC_SOURCE_CHOICES})
    if invalid:
        valid = ", ".join(_SYNC_SOURCE_CHOICES)
        raise ValueError(f"invalid sync sources: {invalid}. valid values: {valid}")
    # preserve order while dedupe
    unique: list[str] = []
    for value in values:
        if value not in unique:
            unique.append(value)
    return unique


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Manage and run TrackFeature pipeline from IDE debug.\n"
            "Typical flow after Spotify sync: seed -> index -> build."
        )
    )
    parser.add_argument(
        "--mode",
        choices=("pipeline", "sync", "seed", "index", "build", "status"),
        default="pipeline",
        help="Execution mode. Default: pipeline",
    )
    parser.add_argument("--driver-id", default="driver_001", help="Target driver ID")
    parser.add_argument(
        "--driver-scoped",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Use driver-scoped seed/index selection. Default: true",
    )
    parser.add_argument(
        "--with-sync",
        action="store_true",
        help="For pipeline mode, run Spotify sync before seed/index/build.",
    )
    parser.add_argument(
        "--sync-sources",
        default="recently_played,saved_tracks,playlists,top_tracks",
        help="Comma-separated sync sources",
    )
    parser.add_argument(
        "--sync-limit",
        type=int,
        default=50,
        help="Spotify sync limit (1-200)",
    )
    parser.add_argument(
        "--seed-limit",
        type=int,
        default=400,
        help="Seed known metadata limit",
    )
    parser.add_argument(
        "--index-limit",
        type=int,
        default=800,
        help="Index-ready upsert limit",
    )
    parser.add_argument(
        "--build-limit",
        type=int,
        default=200,
        help="Build missing limit per round",
    )
    parser.add_argument(
        "--build-rounds",
        type=int,
        default=1,
        help="Build rounds for mode=build/pipeline (>=1)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output pure JSON only",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Return non-zero when sync/build has failed records",
    )
    return parser


def _validate_args(args: argparse.Namespace) -> None:
    if args.sync_limit < 1 or args.sync_limit > 200:
        raise ValueError("--sync-limit must be between 1 and 200")
    if args.seed_limit < 1:
        raise ValueError("--seed-limit must be >= 1")
    if args.index_limit < 1:
        raise ValueError("--index-limit must be >= 1")
    if args.build_limit < 1:
        raise ValueError("--build-limit must be >= 1")
    if args.build_rounds < 1:
        raise ValueError("--build-rounds must be >= 1")


async def _run_sync(driver_id: str, sources: list[str], limit: int) -> dict[str, Any]:
    payload = SpotifySyncRequest(driver_id=driver_id, sources=sources, limit=limit)
    response = await SpotifyUserDataSyncService().sync(payload)
    return response.model_dump(mode="json")


async def _run_build_rounds(builder: TrackFeatureBuilderService, *, limit: int, rounds: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx in range(rounds):
        stats = await builder.build_missing(limit)
        row = {"round": idx + 1, **asdict(stats)}
        rows.append(row)
        # no more queued work, stop early
        if stats.processed < limit:
            break
    return rows


async def _load_feature_status_snapshot() -> dict[str, Any]:
    sql = text(
        """
        SELECT feature_status, COUNT(*)::BIGINT AS cnt
        FROM music_track_feature
        GROUP BY feature_status
        ORDER BY feature_status
        """
    )
    status_counts: dict[str, int] = {}
    try:
        async with get_engine().connect() as conn:
            result = await conn.execute(sql)
            for row in result.fetchall():
                status = str(row[0] or "")
                if status:
                    status_counts[status] = int(row[1] or 0)
    except Exception as exc:
        return {"status_counts": {}, "error": str(exc)}

    return {"status_counts": status_counts}


async def _execute(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    sources = _parse_sources(args.sync_sources)
    result: dict[str, Any] = {
        "mode": args.mode,
        "driver_id": args.driver_id,
        "driver_scoped": bool(args.driver_scoped),
    }

    driver_for_scope = args.driver_id if args.driver_scoped else None
    failed = False
    builder: TrackFeatureBuilderService | None = None

    def ensure_builder() -> TrackFeatureBuilderService:
        nonlocal builder
        if builder is None:
            builder = TrackFeatureBuilderService()
        return builder

    if args.mode == "sync":
        sync_result = await _run_sync(args.driver_id, sources, args.sync_limit)
        result["sync"] = sync_result
        failed = sync_result.get("status") == "failed"
    elif args.mode == "seed":
        result["seeded_tracks"] = await ensure_builder().seed_known_metadata(
            limit=args.seed_limit,
            driver_id=driver_for_scope,
        )
    elif args.mode == "index":
        result["indexed_tracks"] = await ensure_builder().index_ready(
            limit=args.index_limit,
            driver_id=driver_for_scope,
        )
    elif args.mode == "build":
        build_rounds = await _run_build_rounds(
            ensure_builder(),
            limit=args.build_limit,
            rounds=args.build_rounds,
        )
        result["build_rounds"] = build_rounds
        failed = any(int(row.get("failed", 0)) > 0 for row in build_rounds)
    elif args.mode == "status":
        sql = text(
            """
            SELECT COUNT(*)::INTEGER
            FROM music_track_feature
            WHERE embedding_vector_json IS NULL
              AND feature_status IN ('pending', 'failed')
            """
        )
        try:
            async with get_engine().connect() as conn:
                query_result = await conn.execute(sql)
                value = query_result.scalar_one_or_none()
                result["missing_after"] = int(value or 0)
        except Exception:
            result["missing_after"] = 0
    else:
        # mode == pipeline
        if args.with_sync:
            sync_result = await _run_sync(args.driver_id, sources, args.sync_limit)
            result["sync"] = sync_result
            failed = failed or sync_result.get("status") == "failed"

        service = ensure_builder()
        result["seeded_tracks"] = await service.seed_known_metadata(
            limit=args.seed_limit,
            driver_id=driver_for_scope,
        )
        result["indexed_tracks"] = await service.index_ready(
            limit=args.index_limit,
            driver_id=driver_for_scope,
        )
        build_rounds = await _run_build_rounds(
            service,
            limit=args.build_limit,
            rounds=args.build_rounds,
        )
        result["build_rounds"] = build_rounds
        failed = failed or any(int(row.get("failed", 0)) > 0 for row in build_rounds)

    if "missing_after" not in result:
        result["missing_after"] = await ensure_builder().count_missing()
    result["feature_snapshot"] = await _load_feature_status_snapshot()

    exit_code = 1 if (args.fail_fast and failed) else 0
    return exit_code, result


def _print_output(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    print("=== Feature Builder Runner ===")
    print(f"mode           : {payload.get('mode')}")
    print(f"driver_id      : {payload.get('driver_id')}")
    print(f"driver_scoped  : {payload.get('driver_scoped')}")

    if "sync" in payload:
        sync = payload["sync"]
        print(
            "sync           : "
            f"status={sync.get('status')} upserted_tracks={sync.get('upserted_tracks')} "
            f"inserted_events={sync.get('inserted_events')}"
        )
    if "seeded_tracks" in payload:
        print(f"seeded_tracks  : {payload.get('seeded_tracks')}")
    if "indexed_tracks" in payload:
        print(f"indexed_tracks : {payload.get('indexed_tracks')}")
    if "build_rounds" in payload:
        for row in payload["build_rounds"]:
            print(
                "build_round    : "
                f"#{row.get('round')} processed={row.get('processed')} "
                f"succeeded={row.get('succeeded')} failed={row.get('failed')}"
            )
    print(f"missing_after  : {payload.get('missing_after')}")
    snapshot = payload.get("feature_snapshot", {})
    print(f"feature_status : {snapshot.get('status_counts', {})}")
    if snapshot.get("error"):
        print(f"feature_error  : {snapshot.get('error')}")
    print("\n--- JSON payload ---")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main() -> int:
    parser = _make_parser()
    args = parser.parse_args()
    try:
        _validate_args(args)
    except ValueError as exc:
        parser.error(str(exc))

    try:
        exit_code, payload = asyncio.run(_execute(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"runner failed: {exc}", file=sys.stderr)
        return 1

    _print_output(payload, as_json=bool(args.json))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
