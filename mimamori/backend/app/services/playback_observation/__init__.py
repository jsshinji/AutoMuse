"""Playback observation for the self-improving reranker (Phase 1).

Design: ``docs/design/self-improving-reranker/``.

This package measures whether a recommended track achieved its intended effect.
It produces measurement facts only. Residualisation, final grading and score
aggregation belong to TAN_recommender, because they need baseline statistics
across all drivers.
"""
