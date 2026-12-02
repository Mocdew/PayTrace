"""Chat about a payment: the offline helper, and the Claude path with a stand-in client (no API key needed)."""
from types import SimpleNamespace

import pytest

from paytrace import ask


@pytest.fixture(scope="module")
def report(agent, held):
    return agent.report(held)  # card payment held by Paystack for a risk review


@pytest.mark.parametrize("question,expect", [
    ("Where is my money?", "holding"),
    ("why did this happen", "risk review"),
    ("when will I get it?", "within a week"),
    ("what should I do", "proof of delivery"),
    ("write the letter", "Subject:"),
])
def test_offline_answers_from_the_report(report, question, expect):
    res = ask.offline_answer(report, question)
    assert res["source"] == "offline"
    assert expect.lower() in res["answer"].lower()


class FakeClient:
    """Records the request and returns a canned reply, shaped like the SDK's response."""

    def __init__(self, text="It's held for a risk review.", stop_reason="end_turn", fail=False):
        self.calls = []
        self.text, self.stop_reason, self.fail = text, stop_reason, fail
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise ConnectionError("network down")
        return SimpleNamespace(stop_reason=self.stop_reason,
                               content=[SimpleNamespace(type="text", text=self.text)])


def test_claude_gets_the_report_and_the_conversation(report):
    fake = FakeClient()
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    res = ask.answer(report, "Why is it held?", history, client=fake)
    assert res == {"answer": "It's held for a risk review.", "source": "claude"}
    kw = fake.calls[0]
    assert kw["model"] == ask.MODEL
    charge = next(r["ref"] for r in report["records"] if r["system"] == "gateway")
    assert charge in kw["system"][1]["text"]  # the report is in the prompt
    assert [m["role"] for m in kw["messages"]] == ["user", "assistant", "user"]
    assert kw["messages"][-1]["content"] == "Why is it held?"


@pytest.mark.parametrize("fake", [FakeClient(fail=True), FakeClient(stop_reason="refusal"), FakeClient(text="")])
def test_falls_back_to_offline_when_claude_cannot_answer(report, fake):
    res = ask.answer(report, "Why is it held?", client=fake)
    assert res["source"] == "offline"
    assert "offline helper" in res["note"]


def test_offline_without_api_key(report, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert not ask.claude_available()
    assert ask.answer(report, "where is it")["source"] == "offline"


def test_ask_api(monkeypatch):
    from fastapi.testclient import TestClient
    from paytrace.web.server import app
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with TestClient(app) as c:
        r = c.post("/api/ask", json={"txn_id": "txn111728", "question": "what should I do?"})
        assert r.status_code == 200 and r.json()["source"] == "offline"
        assert c.post("/api/ask", json={"txn_id": "TXN0", "question": "x"}).status_code == 404
        assert c.get("/api/meta").json()["claude"] is False
