from tan_recommender.app.main import app


def test_app_imports() -> None:
    assert app.title == "EOS Music Recommender Service"
