from __future__ import annotations

from fastapi.testclient import TestClient

from tan_recommender.clap_service.api import ServiceConfig, create_app, load_config


class FakeRuntime:
    def __init__(self, *, api_key: str = "") -> None:
        self.config = ServiceConfig("model", 2, api_key, None, 4)
        self.loaded = True

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(index), 1.0] for index, _ in enumerate(texts)]


def test_embedding_endpoint_is_openai_compatible() -> None:
    client = TestClient(create_app(FakeRuntime()))
    response = client.post(
        "/v1/embeddings",
        json={"model": "model", "input": ["calm music", "upbeat music"], "dimensions": 2},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "list"
    assert body["model"] == "model"
    assert [row["index"] for row in body["data"]] == [0, 1]
    assert body["data"][1]["embedding"] == [1.0, 1.0]


def test_embedding_endpoint_validates_model_dimension_and_auth() -> None:
    client = TestClient(create_app(FakeRuntime(api_key="secret")))
    assert client.post(
        "/v1/embeddings", json={"model": "model", "input": "text"}
    ).status_code == 401
    headers = {"Authorization": "Bearer secret"}
    assert client.post(
        "/v1/embeddings",
        headers=headers,
        json={"model": "other", "input": "text"},
    ).status_code == 400
    assert client.post(
        "/v1/embeddings",
        headers=headers,
        json={"model": "model", "input": "text", "dimensions": 3},
    ).status_code == 400
    assert client.post(
        "/v1/embeddings",
        headers=headers,
        json={"model": "model", "input": "text"},
    ).status_code == 200


def test_healthz_reports_model_without_loading_it() -> None:
    client = TestClient(create_app(FakeRuntime()))
    assert client.get("/healthz").json() == {
        "status": "ok",
        "model": "model",
        "dimensions": 2,
        "model_loaded": True,
    }


def test_config_falls_back_to_recommender_client_settings(monkeypatch) -> None:
    for name in (
        "CLAP_SERVICE_MODEL",
        "CLAP_SERVICE_DIMENSIONS",
        "CLAP_SERVICE_API_KEY",
        "CLAP_SERVICE_DEVICE",
        "CLAP_SERVICE_MAX_BATCH_SIZE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AUDIO_EMBEDDING_MODEL", "laion/larger_clap_general")
    monkeypatch.setenv("AUDIO_EMBEDDING_DIMENSIONS", "512")
    monkeypatch.setenv("AUDIO_EMBEDDING_API_KEY", "shared")

    assert load_config() == ServiceConfig("laion/larger_clap_general", 512, "shared", None, 64)

    monkeypatch.setenv("CLAP_SERVICE_API_KEY", "service-only")
    assert load_config().api_key == "service-only"
