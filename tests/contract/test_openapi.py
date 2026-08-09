"""OpenAPI contract smoke tests."""

from fastapi.testclient import TestClient


def test_health_operations_are_exposed(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()

    assert "/health/live" in schema["paths"]
    assert "/health/ready" in schema["paths"]
