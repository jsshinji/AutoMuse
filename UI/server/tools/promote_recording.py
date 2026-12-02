"""Cut a raw recording into a library scenario (04-demo-mode §4).

    uv run python tools/promote_recording.py rec_20261210_051200 \
        --id calm_down_switch_then_success --title "リラックス：曲を切り替えて目標へ" \
        [--from 12s] [--to 640s] [--speed 4] [--keep-images] [--force]

Reads ``scenarios/recorded/<recording>.jsonl``, writes ``scenarios/<id>.jsonl``
and prints what a reviewer still has to check. Nothing is uploaded anywhere;
commit the new file only after that review.
"""

from __future__ import annotations

import argparse
import json
import sys

from tan_ui.promote import cut, review_notes
from tan_ui.scenario import ScenarioError, load_scenario, parse_scenario
from tan_ui.settings import get_settings


def parse_ms(value: str) -> int:
    """``90s``, ``1m30s``, ``90000`` (ms)."""
    text = value.strip().lower()
    if text.endswith("ms"):
        return int(text[:-2])
    if "m" in text or text.endswith("s"):
        minutes, _, rest = text.partition("m") if "m" in text else ("0", "", text)
        seconds = float(rest.rstrip("s") or 0)
        return round((int(minutes) * 60 + seconds) * 1000)
    return int(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recording", help="file name in scenarios/recorded/, without .jsonl")
    parser.add_argument("--id", required=True, help="new scenario id (also the file name)")
    parser.add_argument("--title", required=True, help="title shown to the operator")
    parser.add_argument("--from", dest="start", default="0", help="cut start (e.g. 12s, 1m05s)")
    parser.add_argument("--to", dest="end", default=None, help="cut end; default: the end")
    parser.add_argument("--speed", type=float, default=4.0, help="default replay speed")
    parser.add_argument("--keep-images", action="store_true", help="keep album art URLs")
    parser.add_argument("--notes", default=None)
    parser.add_argument("--force", action="store_true", help="overwrite an existing scenario")
    args = parser.parse_args()

    settings = get_settings()
    source = settings.recordings_dir / f"{args.recording}.jsonl"
    target = settings.scenarios_dir / f"{args.id}.jsonl"
    if target.exists() and not args.force:
        print(f"{target} exists; pass --force to replace it", file=sys.stderr)
        return 1
    try:
        recording = load_scenario(source)
        rows = cut(
            recording,
            scenario_id=args.id,
            title=args.title,
            start_ms=parse_ms(args.start),
            end_ms=parse_ms(args.end) if args.end else None,
            default_speed=args.speed,
            keep_images=args.keep_images,
            notes=args.notes,
        )
        text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        parse_scenario(text, name=target.name)
    except (OSError, ScenarioError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    target.write_text(text, encoding="utf-8")
    print(f"wrote {target}")
    for line in review_notes(rows):
        print(line)
    print("before committing: watch it once at its default speed (operator console),")
    print("add captions to the markers if the stage texts are not enough, and confirm")
    print("the people recorded agreed to it being shown (04-demo-mode section 4).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
