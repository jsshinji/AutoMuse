-- Drop tables that no longer exist in any specification, for databases
-- provisioned before revision 20260812_0001.
--
-- The squashed initial migration is purely declarative and never runs against
-- an existing database, so this cleanup is a separate manual step:
--
--   psql "$env:DATABASE_URL" -f .\sql\drop_deprecated_tables.sql
--
-- All three are expected to be empty. Check before running:
--
--   SELECT 'music_item_similarity'          AS t, count(*) FROM music_item_similarity
--   UNION ALL SELECT 'music_recommendation_model_run', count(*) FROM music_recommendation_model_run
--   UNION ALL SELECT 'music_user_tag_profile',         count(*) FROM music_user_tag_profile;

-- Item-CF pipeline. Removed in 9b5ee53 together with CfRepository,
-- CfRecommendationEngine and POST /v1/recommender/rebuild. Semantic retrieval
-- through Chroma replaced it; nothing has written to these since.
DROP TABLE IF EXISTS public.music_item_similarity;
DROP TABLE IF EXISTS public.music_recommendation_model_run;

-- Tag-weight profile. Its only writer, ProfileRepository, lost its last caller
-- (recommender_core_service.py) in the same commit, and no code ever read the
-- table. Driver preference now comes from music_user_track_score and
-- music_track_effect_event.
DROP TABLE IF EXISTS public.music_user_tag_profile;
