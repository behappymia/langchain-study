"""FastAPI application smoke and health tests."""

from typing import cast

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_liveness(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}
    assert response.headers["X-Request-ID"]


def test_readiness_during_lifespan(client: TestClient) -> None:
    response = client.get("/health/ready")
    app = cast(FastAPI, client.app)

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert app.state.resources.database.is_connected is True
    assert app.state.resources.chroma.collection.count() == 0


def test_safe_client_request_id_is_preserved(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "client-request-42"})

    assert response.headers["X-Request-ID"] == "client-request-42"


def test_unsafe_client_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "bad request id\n"})

    assert response.headers["X-Request-ID"] != "bad request id\n"
