"""Re-grade stored playback outcomes under alternative scoring parameters.

Phase 3 of the self-improving reranker. Answers "what would the grades look like
if we moved the threshold / the residualisation floor / the half-life?" without
asking anyone to drive again, which is the whole reason the raw outcome rows are
kept.

Read-only: it never writes to the database.

    uv run python scripts/effect_score_replay.py
    uv run python scripts/effect_score_replay.py --grade-threshold 0.25
    uv run python scripts/effect_score_replay.py --residualize-min-n 5 --json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_ROOT = _PROJECT_ROOT / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))


from tan_recommender.application.recommendation_v2.effect_score_service import (  # noqa: E402
    EffectScoreBundle,
    EffectScoreService,
    build_params,
)
from tan_recommender.application.recommendation_v2.effect_scoring import (  # noqa: E402
    EffectScoringParams,
)


_OVERRIDABLE = (
    "window_days",
    "half_life_days",
    "shrinkage_k",
    "grade_threshold",
    "residualize_min_n",
    "layer_prior_track",
    "layer_prior_artist",
    "layer_prior_genre",
    "layer_credibility_k",
    "personal_k",
    "explore_c",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Replay stored playback outcomes under different effect scoring "
            "parameters. Read-only."
        ),
    )
    parser.add_argument(
        "--window-only",
        action="store_true",
        help="Restrict to the configured window instead of all history.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON.")
    parser.add_argument("--window-days", type=int)
    parser.add_argument("--half-life-days", type=float)
    parser.add_argument("--shrinkage-k", type=float)
    parser.add_argument("--grade-threshold", type=float)
    parser.add_argument("--residualize-min-n", type=float)
    parser.add_argument("--layer-prior-track", type=float)
    parser.add_argument("--layer-prior-artist", type=float)
    parser.add_argument("--layer-prior-genre", type=float)
    parser.add_argument("--layer-credibility-k", type=float)
    parser.add_argument("--personal-k", type=float)
    parser.add_argument("--explore-c", type=float)
    return parser


def overrides_from(args: argparse.Namespace) -> dict[str, Any]:
    return {
        name: getattr(args, name)
        for name in _OVERRIDABLE
        if getattr(args, name, None) is not None
    }


def summarize(bundle: EffectScoreBundle, params: EffectScoringParams) -> dict[str, Any]:
    trace = bundle.trace()
    return {
        "params": {name: getattr(params, name) for name in _OVERRIDABLE},
        "events_in_scope": trace["events_in_window"],
        "events_scored": trace["events_scored"],
        "events_skipped": trace["events_skipped"],
        "grade_distribution": trace["grade_distribution"],
        "grade_shift_from_residualisation": trace[
            "grade_shift_from_residualisation"
        ],
        "baseline_bands": trace["baseline_bands"],
    }


def _render_counts(title: str, counts: dict[str, Any]) -> list[str]:
    lines = [f"  {title}:"]
    if not counts:
        lines.append("    (none)")
        return lines
    total = sum(v for v in counts.values() if isinstance(v, int))
    for key, value in counts.items():
        share = f" ({value / total:.1%})" if total else ""
        lines.append(f"    {key:<24} {value}{share}")
    return lines


def render(baseline: dict[str, Any], candidate: dict[str, Any] | None) -> str:
    lines: list[str] = ["", "=== Effect score replay ===", ""]

    for label, block in (("baseline (current settings)", baseline), ("candidate", candidate)):
        if block is None:
            continue
        lines.append(f"[{label}]")
        changed = {
            key: value
            for key, value in block["params"].items()
            if baseline["params"].get(key) != value
        }
        if changed:
            lines.append(f"  overrides: {changed}")
        lines.append(
            f"  events in scope: {block['events_in_scope']}  "
            f"scored: {block['events_scored']}  skipped: {block['events_skipped']}"
        )
        lines.extend(_render_counts("grade distribution", block["grade_distribution"]))
        lines.extend(
            _render_counts(
                "residualisation moved", block["grade_shift_from_residualisation"]
            )
        )
        lines.append("  baseline bands:")
        if not block["baseline_bands"]:
            lines.append("    (none yet)")
        for band in block["baseline_bands"]:
            flag = "residualising" if band["residualising"] else "below floor"
            lines.append(
                f"    {str(band['target_effect']):<12} band {band['baseline_band']}  "
                f"n={band['n']:<5} mean_gain={band['mean_gain']:+.3f}  {flag}"
            )
        lines.append("")

    if candidate is not None:
        lines.append("[what changed]")
        keys = sorted(
            set(baseline["grade_distribution"]) | set(candidate["grade_distribution"])
        )
        for key in keys:
            before = baseline["grade_distribution"].get(key, 0)
            after = candidate["grade_distribution"].get(key, 0)
            if before != after:
                lines.append(f"  {key:<24} {before} -> {after} ({after - before:+d})")
        if all(
            baseline["grade_distribution"].get(k, 0)
            == candidate["grade_distribution"].get(k, 0)
            for k in keys
        ):
            lines.append("  no change in the grade distribution")
        lines.append("")

    lines.append(
        "Note: an empty result means no outcomes have been stored yet. "
        "Phase 2 must be running and forwarding before this is informative."
    )
    lines.append("")
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> int:
    service = EffectScoreService()
    all_history = not args.window_only

    base_params = build_params()
    baseline_bundle = await service.replay(
        params=base_params, all_history=all_history
    )
    baseline = summarize(baseline_bundle, base_params)

    candidate: dict[str, Any] | None = None
    overrides = overrides_from(args)
    if overrides:
        candidate_params = replace(base_params, **overrides)
        candidate_bundle = await service.replay(
            params=candidate_params, all_history=all_history
        )
        candidate = summarize(candidate_bundle, candidate_params)

    if args.json:
        print(
            json.dumps(
                {
                    "all_history": all_history,
                    "baseline": baseline,
                    "candidate": candidate,
                },
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )
    else:
        print(render(baseline, candidate))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
