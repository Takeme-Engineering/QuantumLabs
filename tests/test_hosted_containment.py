import json
import re
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from fastapi.testclient import TestClient

import agents.code_agent as code_agent
from api.approvers import WebApprover
from api.main import app

TOKEN = "dummy-agent-token"
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("method", "route", "body"), [
    ("POST", "/tasks", {"task": "dummy"}),
    ("GET", "/tasks", None),
    ("GET", "/tasks/dummy", None),
    ("POST", "/tasks/dummy/messages", {"task": "dummy"}),
    ("POST", "/tasks/dummy/feedback", {"rating": "up"}),
    ("GET", "/tasks/dummy/stream", None),
    ("GET", "/sessions", None),
    ("GET", "/approvals", None),
    ("GET", "/approvals/dummy", None),
    ("POST", "/approvals/dummy/decision", {"approved": True}),
])
def test_agent_routes_fail_closed(monkeypatch, method, route, body):
    with TestClient(app) as http:
        for configured, header, params in [
            (None, f"Bearer {TOKEN}", {}),
            ("", f"Bearer {TOKEN}", {}),
            ("malformed token", "Bearer malformed token", {}),
            (TOKEN, None, {}),
            (TOKEN, None, {"key": TOKEN}),
            (TOKEN, "Bearer wrong", {}),
            (TOKEN, f"Basic {TOKEN}", {}),
        ]:
            if configured is None:
                monkeypatch.delenv("API_KEY", raising=False)
            else:
                monkeypatch.setenv("API_KEY", configured)
            headers = {"Authorization": header} if header else {}
            response = http.request(method, route, json=body, headers=headers, params=params)
            assert response.status_code == 401
            assert response.json() == {"detail": "unauthorized"}


def test_hosted_shell_denied_before_approval_or_subprocess(client, monkeypatch, tmp_path):
    approval = Mock(side_effect=AssertionError("shell must not ask for approval"))
    execute = Mock(side_effect=AssertionError("shell must not start a subprocess"))
    monkeypatch.setattr(WebApprover, "request", approval)
    monkeypatch.setattr(subprocess, "run", execute)
    monkeypatch.setattr(code_agent, "build_memory_context", lambda *_: None)
    monkeypatch.setattr(code_agent, "ingest_session", lambda *_: 0)
    replies = iter([
        '{"tool":"run_command","args":{"command":"echo CONTAINMENT"}}',
        '{"tool":"final","args":{"answer":"done"}}',
    ])
    monkeypatch.setattr(code_agent, "ask_model", lambda *_: next(replies))

    response = client.post("/tasks", json={"task": "dummy", "workspace": str(tmp_path)})
    assert response.status_code == 200
    record = client.get(f"/tasks/{response.json()['task_id']}").json()
    assert record["status"] == "done" and record["result"] == "done"
    events = [
        json.loads(line)
        for line in Path(response.json()["transcript_path"]).read_text().splitlines()
    ]
    assert any(
        event["type"] == "observation" and event["tool"] == "run_command"
        and not event["ok"] and "devre disi" in event["content"]
        for event in events
    )
    approval.assert_not_called()
    execute.assert_not_called()


def test_local_compose_has_loopback_ports_and_no_literal_password():
    compose = ROOT / "infrastructure" / "docker-compose.yml"
    services = yaml.safe_load(compose.read_text())["services"]
    assert services["postgres"]["ports"] == ["127.0.0.1:5433:5432"]
    assert services["qdrant"]["ports"] == ["127.0.0.1:6333:6333", "127.0.0.1:6334:6334"]
    assert re.fullmatch(
        r"\$\{POSTGRES_PASSWORD:\?[^}]+\}",
        services["postgres"]["environment"]["POSTGRES_PASSWORD"],
    )
