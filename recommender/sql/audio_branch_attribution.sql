-- Audio branch attribution: does the text x audio fusion change outcomes?
--
-- This is the query P1 exists to make possible. Before
-- music_recommendation_retrieval_snapshot the fusion breakdown lived only in
-- the /decide response body, so an effect outcome arriving minutes later could
-- not be tied back to the retrieval configuration that produced it.
--
-- Read-only. Substitute the interval in the WHERE clauses before running.
--
-- Primary metric is oriented_gain, per docs/feature/
-- music-tags-audio-embeddings-and-spotify-feasibility.md section 9: the
-- residualised post-playback observation, not accept/skip rate.


-- 1) The headline comparison: outcome distribution per arm, per effect.
--
-- How to read this depends on audio_arm, which query 5 tells you:
--
--   * AUDIO_RETRIEVAL_AB_ENABLED on -- rows carry a real per-request arm, the
--     two groups are concurrent, and the comparison is a genuine A/B.
--   * AB off -- audio_arm is 'treatment' for everything while the master
--     switch is on, so the groups are separated in time and any drift between
--     those periods is confounded with the branch. Directional evidence only.
--
-- Either way, with an 84-track corpus expect no statistical significance; the
-- proposed bar in the rollout plan (section 4.2) is direction plus no regression.
-- Compare by assigned arm (intention-to-treat), retaining treatment failures.
-- Grouping by actual audio_enabled would move failed treatment requests into
-- the control group and bias the experiment. Select a known A/B deployment
-- window: audio_arm alone cannot prove that the A/B switch was enabled.
SELECT
    s.audio_arm,
    s.target_effect,
    COUNT(*)                                        AS plays,
    COUNT(e.oriented_gain)                          AS graded_plays,
    COUNT(*) FILTER (WHERE s.audio_enabled)         AS audio_exposed_plays,
    ROUND(AVG(e.oriented_gain)::numeric, 4)         AS mean_gain,
    ROUND(STDDEV_SAMP(e.oriented_gain)::numeric, 4) AS sd_gain,
    ROUND(AVG(e.completion_ratio)::numeric, 4)      AS mean_completion,
    COUNT(*) FILTER (WHERE e.end_reason = 'skip')   AS skips
FROM music_recommendation_retrieval_snapshot s
JOIN music_track_effect_event e
  ON e.context_id = s.context_id
 AND e.track_id   = s.track_id
 AND e.driver_id  = s.driver_id
 AND e.target_effect IS NOT DISTINCT FROM s.target_effect
WHERE s.created_at >= NOW() - INTERVAL '14 days'
GROUP BY s.audio_arm, s.target_effect
ORDER BY s.target_effect, s.audio_arm;


-- 2) Score dispersion, for the weight question (rollout plan section 4.4).
--
-- A nominal 50:50 is not 50:50 of ranking influence when one branch varies
-- across 0.2-0.26 and the other across 0.0-1.0. Measure the spread on the real
-- query distribution before touching FUSION_WEIGHT_*.
SELECT
    s.target_effect,
    COUNT(*)                                             AS rows_seen,
    ROUND(AVG(s.lyrics_similarity)::numeric, 4)          AS lyrics_mean,
    ROUND(STDDEV_SAMP(s.lyrics_similarity)::numeric, 4)  AS lyrics_sd,
    ROUND(MIN(s.lyrics_similarity)::numeric, 4)          AS lyrics_min,
    ROUND(MAX(s.lyrics_similarity)::numeric, 4)          AS lyrics_max,
    ROUND(AVG(s.audio_similarity)::numeric, 4)           AS audio_mean,
    ROUND(STDDEV_SAMP(s.audio_similarity)::numeric, 4)   AS audio_sd,
    ROUND(MIN(s.audio_similarity)::numeric, 4)           AS audio_min,
    ROUND(MAX(s.audio_similarity)::numeric, 4)           AS audio_max
FROM music_recommendation_retrieval_snapshot s
WHERE s.audio_enabled
  AND s.created_at >= NOW() - INTERVAL '14 days'
GROUP BY s.target_effect
ORDER BY s.target_effect;


-- 3) The union-fusion coverage penalty (rollout plan section 5.1, handoff 7.1).
--
-- Tracks present in the lyrics collection but not the audio one score
-- 0.5 * lyrics under union fusion. This counts how much of what the driver
-- actually saw is carrying that constant discount. NULL audio_similarity here
-- means the audio branch returned no hit for the track, not that it was off --
-- the WHERE clause already restricts to requests where it returned usable hits.
-- Use snapshots recorded after the 2026-09-21 provenance fix; older rows used
-- zero for absent hits and cannot reliably distinguish them from real zeros.
SELECT
    s.target_effect,
    COUNT(*)                                                   AS returned_rows,
    COUNT(*) FILTER (WHERE s.audio_similarity IS NULL)          AS audio_missing,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE s.audio_similarity IS NULL)
        / NULLIF(COUNT(*), 0),
        1
    )                                                          AS audio_missing_pct
FROM music_recommendation_retrieval_snapshot s
WHERE s.audio_enabled
  AND s.created_at >= NOW() - INTERVAL '14 days'
GROUP BY s.target_effect
ORDER BY s.target_effect;


-- 4) Guard against confounding the two experiment layers.
--
-- The reranker runs its own A/B on effect scores. If its arms are not evenly
-- split within each audio group, a difference in query 1 may belong to the
-- reranker rather than to audio. Rollout plan section 6.1 recommends pinning
-- effect_arm for the duration of the audio rollout; this is how you check that
-- it actually is pinned.
SELECT
    s.audio_arm,
    s.effect_arm,
    COUNT(DISTINCT s.context_id) AS decides
FROM music_recommendation_retrieval_snapshot s
WHERE s.created_at >= NOW() - INTERVAL '14 days'
GROUP BY s.audio_arm, s.effect_arm
ORDER BY s.audio_arm, s.effect_arm;


-- 5) Is the split actually a split?
--
-- Tells you which regime query 1 is in, and catches a lopsided assignment
-- before it is mistaken for an effect. With AUDIO_RETRIEVAL_AB_ENABLED on and
-- the ratio at 0.5 the two counts should be close; a large imbalance means
-- either too little traffic or a bucket key that is not varying (for example
-- every request arriving without a context_id, which falls back to driver_id
-- and pins a single driver to one arm forever).
SELECT
    s.audio_arm,
    s.audio_enabled,
    COUNT(DISTINCT s.context_id) AS decides,
    COUNT(DISTINCT s.driver_id)  AS drivers,
    MIN(s.created_at)            AS first_seen,
    MAX(s.created_at)            AS last_seen
FROM music_recommendation_retrieval_snapshot s
WHERE s.created_at >= NOW() - INTERVAL '14 days'
GROUP BY s.audio_arm, s.audio_enabled
ORDER BY s.audio_arm;
