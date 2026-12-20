import json
from http.client import HTTPConnection
from threading import Thread

import pytest

from email_assistant.demo_web import create_server


@pytest.fixture
def server(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    instance = create_server(0)
    thread = Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()
    thread.join()


def request(server, method, path, payload=None, headers=None):
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    connection.request(
        method, path,
        body=json.dumps(payload) if payload is not None else None,
        headers=headers or {"Content-Type": "application/json"},
    )
    response = connection.getresponse()
    body = response.read()
    status = response.status
    connection.close()
    return status, json.loads(body) if path.startswith("/api/") else body


def test_frontend_and_samples(server):
    status, body = request(server, "GET", "/")
    assert status == 200
    assert b"Support workspace" in body
    status, samples = request(server, "GET", "/api/samples")
    assert status == 200
    assert len(samples) == 4
    assert {sample["id"] for sample in samples} == {"support", "billing", "spam", "notice"}


@pytest.mark.parametrize("approved,expected", [(True, "simulated_sent"), (False, "rejected")])
def test_triage_and_review(server, approved, expected):
    status, draft = request(server, "POST", "/api/triage", {"sample": "support"})
    assert status == 200
    assert draft["status"] == "awaiting_review"
    assert draft["mock"] is True
    assert draft["draft"]
    payload = {"session_id": draft["session_id"], "approved": approved}
    status, result = request(server, "POST", "/api/review", payload)
    assert status == 200
    assert result["status"] == expected
    assert request(server, "POST", "/api/review", payload)[0] == 409


@pytest.mark.parametrize("sample,expected", [("spam", "ignore"), ("notice", "notify")])
def test_nonresponse(server, sample, expected):
    status, result = request(server, "POST", "/api/triage", {"sample": sample})
    assert status == 200
    assert result["status"] == expected
    assert result["session_id"] is None


@pytest.mark.parametrize("payload", [{"sample": "unknown"}, {"sample": []}, [], {}])
def test_invalid_sample(server, payload):
    assert request(server, "POST", "/api/triage", payload)[0] == 400


def test_review_validation(server):
    assert request(server, "POST", "/api/review", {"approved": "true"})[0] == 400
    assert request(server, "POST", "/api/review", {"session_id": "missing", "approved": True})[0] == 409


def test_cross_origin_rejected(server):
    headers = {"Content-Type": "application/json", "Origin": "https://untrusted.example"}
    assert request(server, "POST", "/api/triage", {"sample": "support"}, headers)[0] == 403


def test_unknown_asset_is_not_served(server):
    assert request(server, "GET", "/.env")[0] == 404
    assert request(server, "GET", "/../pyproject.toml")[0] == 404
