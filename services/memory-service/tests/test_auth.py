import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

SERVICE = Path(__file__).resolve().parents[1]
TOKEN = "dummy-memory-token"
AGENT_TOKEN = "dummy-agent-token"
DUMMY_DSN = "postgresql+psycopg://quantum:dummy-db-password@127.0.0.1:5433/quantumlabs"


@pytest.fixture
def memory(monkeypatch):
    monkeypatch.syspath_prepend(str(SERVICE))
    monkeypatch.setenv("DATABASE_URL", DUMMY_DSN)
    monkeypatch.setenv("API_KEY", AGENT_TOKEN)
    monkeypatch.delenv("MEMORY_SERVICE_API_KEY", raising=False)
    module = importlib.import_module("app.main")
    for name in ("SessionLocal", "embed_text", "get_qdrant"):
        monkeypatch.setattr(module, name, Mock(side_effect=AssertionError(name)))
    return module


@pytest.mark.parametrize(("method", "route", "body"), [
    ("GET", "/db-health", None),
    ("GET", "/db-test", None),
    ("GET", "/vector-health", None),
    ("POST", "/memories", {"user_id": "dummy", "content": "dummy"}),
    ("POST", "/memories-db", {"user_id": "dummy", "content": "dummy"}),
    ("GET", "/memories/dummy", None),
    ("POST", "/memories-semantic", {"user_id": "dummy", "content": "dummy"}),
])
def test_private_routes_fail_closed(memory, monkeypatch, method, route, body):
    with TestClient(memory.app) as client:
        for configured, header, params in [
            (None, f"Bearer {AGENT_TOKEN}", {}),
            (None, f"Bearer {TOKEN}", {}),
            ("", f"Bearer {TOKEN}", {}),
            ("malformed token", "Bearer malformed token", {}),
            (TOKEN, None, {}),
            (TOKEN, None, {"key": TOKEN}),
            (TOKEN, f"Bearer {AGENT_TOKEN}", {}),
            (TOKEN, "Bearer wrong", {}),
        ]:
            if configured is not None:
                monkeypatch.setenv("MEMORY_SERVICE_API_KEY", configured)
            headers = {"Authorization": header} if header else {}
            response = client.request(method, route, json=body, headers=headers, params=params)
            assert response.status_code == 401
            assert response.json() == {"detail": "unauthorized"}
    memory.SessionLocal.assert_not_called()
    memory.embed_text.assert_not_called()
    memory.get_qdrant.assert_not_called()


def test_service_token_authorizes_private_routes_without_real_providers(memory, monkeypatch):
    monkeypatch.setenv("MEMORY_SERVICE_API_KEY", TOKEN)
    memory.SessionLocal.side_effect = None
    memory.get_qdrant.side_effect = None
    memory.get_qdrant.return_value.get_collections.return_value = SimpleNamespace(collections=[])

    with TestClient(memory.app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        assert client.get("/db-health").json() == {"database": "ok"}
        assert client.get("/vector-health").json() == {"vector_db": "ok", "collections": 0}
        payload = {"user_id": "dummy", "content": "dummy"}
        assert client.post("/memories", json=payload).json() == {"status": "stored", **payload}
    memory.SessionLocal.assert_called_once_with()
    memory.get_qdrant.assert_called_once_with()


def test_liveness_is_generic_and_setup_routes_are_gone(memory, monkeypatch):
    with TestClient(memory.app) as client:
        for route in ("/", "/health"):
            response = client.get(route)
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}
        for route in ("/setup-db", "/setup-vector-db", "/docs", "/openapi.json"):
            assert client.get(route).status_code == 404
            monkeypatch.setenv("MEMORY_SERVICE_API_KEY", TOKEN)
            assert client.get(route, headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 404
    memory.SessionLocal.assert_not_called()
    memory.embed_text.assert_not_called()
    memory.get_qdrant.assert_not_called()


@pytest.mark.parametrize("value", [None, "", "not-a-dsn", "postgresql+psycopg://quantum@localhost/ql"])
def test_database_requires_injected_dsn_with_password(memory, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("DATABASE_URL")
    else:
        monkeypatch.setenv("DATABASE_URL", value)
    database = importlib.import_module("app.database")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        database._database_url()
