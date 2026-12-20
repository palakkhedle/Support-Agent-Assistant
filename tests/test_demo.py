import socket

import pytest
from langgraph.types import Command
from langsmith import tracing_context

from email_assistant.demo import SAMPLES, build_demo


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)

    def block_network(*args, **kwargs):
        raise AssertionError("The mock demo must not access the network")

    monkeypatch.setattr(socket.socket, "connect", block_network)
    with tracing_context(enabled=False):
        yield


@pytest.mark.parametrize("sample", ["support", "billing"])
@pytest.mark.parametrize("approved", [True, False])
def test_response_requires_review(sample, approved):
    graph = build_demo()
    config = {"configurable": {"thread_id": "test"}}
    result = graph.invoke({"email_input": SAMPLES[sample]}, config)
    assert result["classification"] == "respond"
    assert result["draft"]
    assert result["status"] == "awaiting_review"
    assert result["__interrupt__"]
    result = graph.invoke(Command(resume=approved), config)
    assert result["status"] == ("simulated_sent" if approved else "rejected")


@pytest.mark.parametrize("sample,classification", [("spam", "ignore"), ("notice", "notify")])
def test_nonresponse_routes(sample, classification):
    result = build_demo().invoke(
        {"email_input": SAMPLES[sample]},
        {"configurable": {"thread_id": "test"}},
    )
    assert result["classification"] == classification
    assert result["status"] == classification
    assert "__interrupt__" not in result
    assert "draft" not in result


def test_unrecognized_email_uses_generic_draft():
    result = build_demo().invoke(
        {"email_input": {"from": "demo@example.com", "subject": "Hello", "body": "A question"}},
        {"configurable": {"thread_id": "test"}},
    )
    assert "review your request" in result["draft"]
    assert result["status"] == "awaiting_review"
