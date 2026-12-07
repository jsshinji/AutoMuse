# Changelog

Notable changes to `TAN_recommender`.

This file starts on 2026-08-03. For earlier history, see `git log`.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Repository

- **Moved into the `prompt-generation-app` monorepo as `recommender/`** (snapshot of
  `TAN_recommender@b8bd26d`, 2026-11-13; history stays in the old repository). Nothing
  in the code depends on the location. Docs keep calling this directory the repo root;
  paths that pointed at the sibling `../TAN_mimamori` checkout now point at
  `../mimamori/`.
- **The monorepo is renamed `AutoMuse`** (formerly `prompt-generation-app`, 2026-12-08;
  remote `github.com/jsshinji/AutoMuse`). Docs and example paths, including the deployment
  directory `C:\deploy\AutoMuse` and the audio tutorial's `C:\AutoMuse`, use the new name.

### Added

- **`tool/audio_vdb_builder/`: the audio vector index builder now lives in this repo.**
  The standalone `TAN_audio_VDBBuilder` repository (at `39fce91`) was merged in as an
  independent uv project, like `tool/lyric_vdb_builder/`: manifest generation, index build,
  ledger, evaluation scripts, capture tools and docs, with its own `pyproject.toml`,
  `uv.lock` and `.env`. Git history was not migrated.

  - The CLAP query endpoint is not duplicated: `src/tan_recommender/clap_service/`
    (`scripts/serve_clap_embeddings.py`, `clap_start.bat`) stays the only copy, and the
    builder's `service/` package, serve script and `service` extra were dropped.
  - The builder's customer ZIP packaging (`scripts/package_delivery.py`) was removed;
    the tool ships with this repository.
  - `docs/operations/deployment.md` gained section 11 (optional audio index and audio
    retrieval). Settings text now names the builder `audio_vdb_builder`.

### Changed

- **Renamed `tool/db_tool/` to `tool/lyric_vdb_builder/`**, next to
  `tool/audio_vdb_builder/`. Paths in code comments, settings text, env examples and
  current docs follow; the default `LRCLIB_USER_AGENT` now says
  `TAN_recommender-lyric_vdb_builder`. The compose project name stays `tool`, so the
  Docker volumes (`tool_pgdata`, `tool_chroma_data`, `tool_chroma_local_data`) are
  unchanged. Dated records under `docs/plans/done/` and `docs/quality/` keep the old name.

- **Squashed the migration chain into a single baseline.** `20260531_0001`,
  `20260608_01`, `20260721_01` and `20260803_01` are replaced by
  `20260812_0001_initial_schema.py`, which declares the seven `public.music_*`
  tables the service actually uses. `sql/schema.sql` is kept in sync with it.

  - The chain now records its revision in `public.alembic_version_recommender`
    rather than the default `alembic_version`. The same database also carries
    the `tool/backend/db/postgres` chain, which owns the `music` schema; the two
    share no revision, so one shared version row meant either chain could
    overwrite the other's marker. The squash made that unavoidable rather than
    merely latent.
  - The baseline is purely declarative, so it only runs against a database that
    does not already have these tables. Existing databases transition with
    `alembic stamp 20260812_0001`. See `docs/operations/deployment.md` §6.

### Removed

- **Three tables left over from superseded specifications.**
  `music_item_similarity` and `music_recommendation_model_run` were dropped from
  `sql/schema.sql` in 9b5ee53 along with the item-CF pipeline, but no migration
  ever dropped them, so databases provisioned before then still carry them.
  `music_user_tag_profile` was never read by any code, and its only writer,
  `ProfileRepository`, lost its last caller in that same commit.

  `ProfileRepository` is deleted and `music_user_tag_profile` is removed from
  the `db-viewer` whitelist. The tables themselves are dropped by
  `sql/drop_deprecated_tables.sql`, run manually against existing databases;
  all three are expected to be empty.

### Added

- **Effect reranking (Phase 4).** The first stage that actually changes
  recommendations. `PersonalizationReranker` now blends a measured-effect term
  and a UCB exploration term alongside the existing semantic, track and artist
  terms. Default off (`RECOMMENDER_EFFECT_RERANK_ENABLED=false`).

  - The personalisation and effect gates are now independent. Previously
    `count < min_feedback_events` skipped reranking entirely, which would have
    blocked the effect signal on the absence of unrelated legacy accept/skip
    history. `reason` reports which path ran: `personalized`,
    `personalized_with_effect`, `effect_only`, `effect_disabled`.
  - Deterministic A/B bucketing on `context_id`, falling back to `driver_id`.
    Not random: a retried `/decide` has to land in the same arm and the
    assignment must be reproducible. The arm is recorded on every decide as the
    `reranker.effect_arm` trace entry, including while the flag is off, so the
    two groups can be compared from stored snapshots later.
  - Explanations distinguish evidence levels: only track-layer evidence claims
    "this one measurably helped you before"; artist- or genre-layer evidence says
    "similar tracks helped you before". Generalised evidence must not be
    presented as a measurement of this track.
  - An effect-score failure degrades to personalisation-only with a warning
    rather than failing the request.
  - `RECOMMENDER_EFFECT_WEIGHT`, `RECOMMENDER_EFFECT_SCALE`,
    `RECOMMENDER_EXPLORE_WEIGHT`, `RECOMMENDER_EFFECT_AB_ENABLED` and
    `RECOMMENDER_EFFECT_AB_TREATMENT_RATIO`. The values are the design
    document's starting points, not tuned ones — tuning requires observed
    outcomes that do not exist yet.
  - 19 new reranker tests; the 10 existing ones pass unchanged.

  Note on magnitude: at the default weight a saturated effect term contributes
  about 0.27, so it can flip a semantic gap of ~0.25 but not 0.4. With these
  defaults the effect term is a correction, not the dominant signal.

### Fixed

- **Reranked candidates could be returned in an arbitrary order.**
  `_clamp01` was applied to the blended score itself, so once more than one
  candidate blended above 1.0 they all collapsed onto the same value and the
  ordering was whatever the sort happened to leave. Ordering now uses the
  unclamped blend, with the reported `score` a logistic map of it and both values
  kept in `score_detail` (`rerank_raw`, `rerank_score`).

  A min-max normalisation would also have fixed the ordering but pinned the top
  candidate's score at 1.0, which pins the confidence the orchestrator derives
  from it and makes a score depend on the rest of the candidate set. The logistic
  is monotone and set-independent.

  This changes reported score *values* on the reranked path — a blend of 0.7 now
  reports ~0.80 rather than 0.70 — and therefore shifts `confidence` slightly.
  Ordering is strictly improved.

- **Effect score aggregation (Phase 3).** Turns a window of stored outcomes into
  one score per candidate track. Computed and exposed for inspection only —
  nothing is on the `/decide` path, and ranking stays unaffected until Phase 4.

  `application/recommendation_v2/effect_scoring.py` holds the whole pipeline as
  pure functions: residualise against the baseline-band mean, grade and score
  from the residual, decay by age, shrink toward zero, fall back
  track → artist → genre, add a UCB bonus. Each step exists to counter a
  specific failure mode, documented at the top of the module.

  - Residualisation is the point of the phase. Recommendations fire at stress
    peaks, so the driver settles regardless of what plays; without subtracting
    the average gain of other playbacks from the same Fusion band, every track
    earns a +1 and the ranking learns "was played at a peak" rather than "works".
  - `provisional_grade` from TAN_mimamori is treated as advisory. A row labelled
    `bad` whose gain is strongly positive scores as good — the reason for
    recomputing rather than trusting the sender.
  - Grading is deliberately independent of the window: an event too old to weigh
    still gets graded, weighing zero. Otherwise the replay's grade distribution
    would silently depend on the window it was run with.
  - The genre layer averages a track's genres instead of summing them, so a
    many-tag track cannot accumulate more apparent evidence than a single-tag one.
  - Future timestamps are clamped to full weight, so clock skew between the two
    services cannot inflate a score above its maximum.
  - `grade_shift_from_residualisation` reports how many grades the debiasing
    actually moved. If nothing moves, the correction is not paying for its
    complexity — that is the number to check before keeping it.
  - `GET /v1/debug/effect-scores` returns each score with its per-layer evidence,
    the parameters in effect, and the trace behind it. Phase 3's acceptance
    criterion is that a score can be followed back to raw observations by hand,
    and this is what that reads.
  - `scripts/effect_score_replay.py` re-grades stored history under alternative
    parameters, printing the current configuration and a candidate side by side.
    Read-only; never writes to the database. This is the reason the raw outcome
    rows are kept.
  - `RECOMMENDER_EFFECT_*` and `RECOMMENDER_EXPLORE_C` settings, following the
    existing `RECOMMENDER_RERANKER_*` convention of living as settings defaults
    rather than in `.env.example`.
  - 84 tests: 56 for the scoring math, 22 for composition and replay, 6 for the
    endpoint.

  All arithmetic is in Python rather than SQL. At PoC volume that costs nothing
  and buys testability, re-parameterisation and a hand-checkable trace, all of
  which Phase 3's acceptance criteria ask for. If the event count outgrows a
  single process, residualisation and decay are the steps to push into SQL.

  The inspection endpoint is `/v1/debug/effect-scores`, not
  `/v1/recommendations/effect-scores` as the design sketched: it is a debug
  surface and belongs with this repository's other `/v1/debug/*` endpoints.

- **Effect outcome ingest for the self-improving reranker (Phase 2).**
  `POST /v1/recommendations/effect-outcome` receives one observed playback
  outcome from TAN_mimamori — whether a recommended track actually moved the
  driver toward the intended state. Design lives in
  `../TAN_mimamori/docs/design/self-improving-reranker/`.

  This is an observation period. Nothing here feeds ranking yet; the reranker
  starts consuming these rows in Phase 4, after Phase 3 adds residualisation and
  aggregation.

  - Migration `20260803_01` adds `music_track_effect_event`, kept in sync with
    `sql/schema.sql`. Deliberately separate from `music_user_track_event`: that
    table's weights use a LIKE=4.0 / DISLIKE=-3.0 / SKIP=-1.0 scale,
    incompatible with the -2..+1 effect scale, and mixing them would contaminate
    the existing reranker's track and artist signals. `baseline_band` and
    `target_effect` also need to be real columns because Phase 3 groups on them.
  - `RecommendationEffectOutcomeRequest` / `Response` in
    `schemas/recommender_service_models.py`, duplicated verbatim in
    TAN_mimamori's copy of that module. The two must change together.
  - `application/recommendation_v2/effect_outcome_recorder.py` and
    `infrastructure/repositories/track_effect_event_repository.py`.
  - Idempotent on `play_session_id` (`event_key = outcome:<id>`). The sender
    retries after an ambiguous timeout, so a conflict updates the row and the
    response reports `duplicate` rather than creating a second event.
  - A storage failure returns 503, never a success: the sender decides whether to
    retry from the status code, and silently dropping a measurement is worse than
    an error. This repository's other writes are best-effort by design; this one
    deliberately is not.
  - `baseline_band` is derived here from `baseline_mean` rather than accepted from
    the caller, so the residualisation grouping key stays consistent with the
    aggregation that will consume it.
  - `GET /v1/debug/effect-outcomes` exposes recent rows, the grade and
    unknown-reason distribution, and `baseline_band_stats` — the mean and spread
    of `oriented_gain` per `(target_effect, baseline_band)`. That is the statistic
    Phase 3's residualisation subtracts, surfaced early so the
    regression-to-the-mean bias can be measured before anything depends on it.
  - 24 unit tests and 12 integration tests.

  The column is named `provisional_grade`, not `grade` as the design document
  sketched: the skip, unknown and discarded cases are terminal, but the
  physiological grades are recomputed from residualised gain in Phase 3, and
  `grade` would invite reading them as final.
