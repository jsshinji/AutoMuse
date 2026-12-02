from tan_recommender.application.recommendation_v2.audio_query_adapter import (
    AUDIO_EFFECT_QUERIES,
    AudioQueryAdapter,
)
from builders import make_decide_request


def test_audio_query_adapter_uses_validated_calm_anchor() -> None:
    query = AudioQueryAdapter().adapt(make_decide_request(target_effect="calm_down"))

    assert query == AUDIO_EFFECT_QUERIES["calm_down"]
    assert "calm" in query
    assert "slow tempo" in query


def test_audio_query_adapter_uses_validated_refresh_anchor() -> None:
    query = AudioQueryAdapter().adapt(make_decide_request(target_effect="refresh_up"))

    assert query == AUDIO_EFFECT_QUERIES["refresh_up"]
    assert "energetic" in query
    assert "driving percussion" in query
