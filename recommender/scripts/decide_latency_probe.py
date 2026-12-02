"""Measure /decide latency, broken down by stage.

Phase C is gated on a re-recommendation reaching the driver within ~10 s. The
173-193 s measured on 2026-08-30 was a single end-to-end number with no
breakdown, so it could not tell anyone which stage to attack. The orchestrator
now reports every stage in ``trace.tool_calls``; this walks that trace over N
repeated requests and prints p50/p95 per stage.

Run against a server configured the way the acceptance will be -- the answer
differs by an order of magnitude between the OpenAI and the local Ollama
profile, and that difference is the whole of C1.

    uv run python scripts/decide_latency_probe.py --runs 5

``--context-prefix`` matters: ``context_id`` is the A/B bucketing key, so
repeating one value measures a single arm. The default varies it per run.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from time import perf_counter
from typing import Any

import httpx


# Stage keys the orchestrator writes, in pipeline order, mapped to the tool
# call that carries them.
_BREAKDOWN: list[tuple[str, str, str]] = [
    ("llm_rewrite", "context_builder.compose_and_embed", "llm_rewrite_ms"),
    ("embedding", "context_builder.compose_and_embed", "embedding_ms"),
    ("vector_query", "candidate_provider.chroma_rag_retrieval", "vector_query_ms"),
    (
        "metadata_enrichment",
        "candidate_provider.chroma_rag_retrieval",
        "metadata_enrichment_ms",
    ),
    ("rerank", "reranker.personalize", "latency_ms"),
    ("catalog_persist", "decide.total", "catalog_persist_ms"),
    ("server_total", "decide.total", "latency_ms"),
]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:18090")
    parser.add_argument("--driver-id", default="driver_001")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--target-effect", default="calm_down")
    parser.add_argument("--event-type", default="stress_high")
    parser.add_argument("--context-prefix", default="latency-probe")
    parser.add_argument(
        "--fixed-context",
        action="store_true",
        help="Reuse one context_id for every run, pinning a single A/B arm.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="Seconds. Must exceed the slowest expected run, not the budget.",
    )
    parser.add_argument(
        "--budget-ms",
        type=int,
        default=10_000,
        help="Phase C target. The exit code reflects whether p95 met it.",
    )
    return parser


def _payload(args: argparse.Namespace, run: int) -> dict[str, Any]:
    context_id = (
        args.context_prefix
        if args.fixed_context
        else f"{args.context_prefix}-{run:03d}"
    )
    return {
        "request_id": f"{context_id}-req",
        "context_id": context_id,
        "driver_id": args.driver_id,
        "target_effect": args.target_effect,
        "event_type": args.event_type,
        "safety_context": {
            "unsafe_scene": False,
            "avoid_high_arousal": True,
            "autoplay_allowed": True,
        },
        "music_preferences": {
            "preferred_genres": ["jazz", "lofi"],
            "disliked_genres": ["hard_metal"],
            "familiar_artists": [],
        },
        "state_summary": {
            "emotion_label": "anxious",
            "emotion_score": 0.6,
            "fatigue_score": 0.3,
            "stress_score": 0.8,
            "heart_rate_bpm": 92,
        },
        "driving_summary": {
            "road_type": "urban",
            "traffic_density": "moderate",
            "speed_kmh": 45.0,
            "continuous_drive_min": 35,
            "weather": "clear",
            "cabin_mode": "normal",
            "local_time": "18:30",
        },
        "candidate_policy": {
            "limit": args.limit,
            "allowed_sources": ["item_cf", "cf_seed_fallback"],
        },
    }


def _stage_values(trace: dict[str, Any]) -> dict[str, float]:
    by_name = {
        call.get("name"): call
        for call in trace.get("tool_calls", [])
        if isinstance(call, dict)
    }
    values: dict[str, float] = {}
    for stage, call_name, key in _BREAKDOWN:
        call = by_name.get(call_name)
        if call is None:
            continue
        raw = call.get(key)
        if isinstance(raw, (int, float)):
            values[stage] = float(raw)
    return values


def _percentile(samples: list[float], fraction: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    # Nearest-rank, so a small run count reports a real observation rather
    # than an interpolation between two of them.
    index = max(0, min(len(ordered) - 1, int(round(fraction * len(ordered) + 0.5)) - 1))
    return ordered[index]


def main() -> int:
    args = _build_parser().parse_args()

    collected: dict[str, list[float]] = {}
    wall_clock: list[float] = []
    strategies: set[str] = set()
    arms: set[str] = set()

    with httpx.Client(timeout=args.timeout) as client:
        endpoint = args.base_url.rstrip("/") + "/v1/recommendations/decide"
        for run in range(1, args.runs + 1):
            started = perf_counter()
            try:
                response = client.post(endpoint, json=_payload(args, run))
                response.raise_for_status()
            except Exception as exc:
                print(f"run {run}: FAILED {type(exc).__name__}: {exc}", file=sys.stderr)
                return 2
            elapsed_ms = (perf_counter() - started) * 1000.0
            wall_clock.append(elapsed_ms)

            body = response.json()
            trace = body.get("trace") or {}
            strategies.add(str(trace.get("strategy")))
            for call in trace.get("tool_calls", []):
                if isinstance(call, dict) and call.get("name") == "reranker.effect_arm":
                    arms.add(str(call.get("status")))
            for stage, value in _stage_values(trace).items():
                collected.setdefault(stage, []).append(value)

            print(
                f"run {run}: client_ms={elapsed_ms:.0f} "
                f"recommendations={len(body.get('recommendations') or [])} "
                f"degraded={body.get('degraded')}"
            )

    print()
    print(f"{'stage':<22}{'p50_ms':>10}{'p95_ms':>10}{'max_ms':>10}{'mean_ms':>10}")
    for stage, _, _ in _BREAKDOWN:
        samples = collected.get(stage)
        if not samples:
            continue
        print(
            f"{stage:<22}"
            f"{_percentile(samples, 0.50):>10.0f}"
            f"{_percentile(samples, 0.95):>10.0f}"
            f"{max(samples):>10.0f}"
            f"{statistics.fmean(samples):>10.0f}"
        )
    print(
        f"{'client_end_to_end':<22}"
        f"{_percentile(wall_clock, 0.50):>10.0f}"
        f"{_percentile(wall_clock, 0.95):>10.0f}"
        f"{max(wall_clock):>10.0f}"
        f"{statistics.fmean(wall_clock):>10.0f}"
    )

    print()
    print(f"strategies={sorted(strategies)} ab_arms={sorted(arms)}")

    # The client number is the one the budget is written against: it is what
    # the intervention loop actually waits for.
    p95 = _percentile(wall_clock, 0.95)
    verdict = "PASS" if p95 <= args.budget_ms else "FAIL"
    print(f"budget_ms={args.budget_ms} client_p95_ms={p95:.0f} verdict={verdict}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
