#!/usr/bin/env python3
"""Pair recordings with playback logs, validate the audio, and write the manifest.

Every recording session (``<session>_<NN>.wav``) is paired with the playback logs
recorded into it; see ``tan_audio_vdb.pipeline.audio_inventory`` and docs/pipeline.md.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from tan_audio_vdb.pipeline.audio_inventory import inventory_audio, write_json, write_manifest


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-root", type=Path, default=Path("audio"))
    parser.add_argument(
        "--play-log",
        type=Path,
        action="append",
        default=None,
        help="playback log to include (repeatable; default: every audio/logs/play-*.jsonl)",
    )
    parser.add_argument(
        "--pair",
        action="append",
        default=[],
        metavar="LOG=RECORDING_SESSION",
        help=(
            "pair a play log file name with a recording session (the file stem before _NN), "
            "overriding the time rule; repeatable"
        ),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--expected-seconds", type=float, default=30.0)
    parser.add_argument("--duration-tolerance", type=float, default=5.0)
    parser.add_argument("--expected-sample-rate", type=int, default=48_000)
    parser.add_argument("--minimum-tracks", type=int, default=100)
    return parser


def parse_pairs(values: list[str]) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for value in values:
        log_name, sep, session = value.partition("=")
        if not sep or not log_name.strip() or not session.strip():
            raise SystemExit(f"--pair expects LOG=RECORDING_SESSION, got {value!r}")
        pairs[Path(log_name.strip()).name] = session.strip()
    return pairs


def main() -> int:
    args = make_parser().parse_args()
    play_logs = args.play_log
    if play_logs is None:
        play_logs = sorted((args.audio_root / "logs").glob("play-*.jsonl"))
        if not play_logs:
            raise SystemExit("no audio/logs/play-*.jsonl found; pass --play-log explicitly")
    report_path = args.report or args.audio_root / "inventory-report.json"
    manifest_path = args.manifest or args.audio_root / "manifest.jsonl"
    result = inventory_audio(
        args.audio_root,
        play_logs,
        pairs=parse_pairs(args.pair),
        expected_seconds=args.expected_seconds,
        duration_tolerance=args.duration_tolerance,
        expected_sample_rate=args.expected_sample_rate,
        minimum_tracks=args.minimum_tracks,
    )
    write_json(report_path, result.report_payload())
    write_manifest(manifest_path, result.entries)

    summary = result.summary
    durations = summary["duration_seconds"]
    print(f"Audio inventory: {result.status.upper()}")
    print(
        f"  files={summary['audio_file_count']} mapped_files={summary['mapped_file_count']} "
        f"tracks={summary['mapped_track_count']}"
    )
    for session in summary["sessions"]:
        verdict = "ok" if session["accepted"] else "REJECTED"
        print(
            f"  session {session['recording_session']}: {verdict} "
            f"files={session['audio_files']} started={session['started_tracks']} "
            f"mapped={session['mapped']} logs={', '.join(session['play_logs'])}"
        )
    if durations["minimum"] is not None:
        print(
            "  duration(s)="
            f"{durations['minimum']:.3f}/{durations['median']:.3f}/{durations['maximum']:.3f} "
            "(min/median/max)"
        )
    print(
        f"  sample_rates={summary['sample_rates']} channels={summary['channels']} "
        f"sample_width_bits={summary['sample_width_bits']}"
    )
    for warning in result.warnings:
        print(f"  WARN: {warning}")
    for error in result.errors:
        print(f"  ERROR: {error}")
    print(f"  report={report_path}")
    print(f"  manifest={manifest_path}")
    return 2 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
