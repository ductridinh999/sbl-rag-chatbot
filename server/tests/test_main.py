import httpx
import groq
import pytest
from fastapi.testclient import TestClient

import main
from limits import RateLimiter

SITE = "https://sbl-rag-chatbot.vercel.app"


class FakeBot:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def ask(self, query, history=()):
        self.calls.append((query, history))
        if self.error:
            raise self.error
        return {"answer": "Lift.", "sources": ["a"]}


@pytest.fixture
def bot(monkeypatch):
    fake = FakeBot()
    monkeypatch.setattr(main, "rag_bot", fake)
    monkeypatch.setattr(main, "limiter", RateLimiter(per_minute=2, per_day=3))
    return fake


@pytest.fixture
def client():
    return TestClient(main.app)


def test_answers_a_question(client, bot):
    history = [{"role": "user", "content": "hi"}]
    r = client.post("/chat", json={"query": " squat? ", "history": history})
    assert r.status_code == 200
    assert r.json() == {"answer": "Lift.", "sources": ["a"]}
    assert bot.calls == [("squat?", history)]


@pytest.mark.parametrize("body", [
    {"query": "   "},
    {"query": "x" * 1001},
    {"query": "ok", "history": [{"role": "system", "content": "x"}]},
    {"query": "ok", "history": [{"role": "user", "content": "x"}] * 51},
])
def test_rejects_bad_input_without_calling_the_model(client, bot, body):
    assert client.post("/chat", json=body).status_code == 422
    assert bot.calls == []


def test_visitor_limit(client, bot):
    codes = [client.post("/chat", json={"query": "q"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert len(bot.calls) == 2


def test_errors_do_not_leak_details(client, bot):
    bot.error = RuntimeError("secret-key-123")
    r = client.post("/chat", json={"query": "q"})
    assert r.status_code == 500
    assert "secret" not in r.text


def test_provider_limit_is_reported_as_busy(client, bot):
    response = httpx.Response(429, request=httpx.Request("POST", "https://x"))
    bot.error = groq.RateLimitError("limit", response=response, body=None)
    r = client.post("/chat", json={"query": "q"})
    assert r.status_code == 503
    assert "busy" in r.json()["detail"]


def test_missing_keys_give_a_safe_error(client, bot, monkeypatch):
    monkeypatch.setattr(main, "rag_bot", None)
    monkeypatch.setattr(main, "DEMO_MODE", False)
    r = client.post("/chat", json={"query": "q"})
    assert r.status_code == 503
    assert "GROQ" not in r.text


def test_demo_mode_needs_no_keys(client, bot, monkeypatch):
    monkeypatch.setattr(main, "rag_bot", None)
    monkeypatch.setattr(main, "DEMO_MODE", True)
    r = client.post("/chat", json={"query": "q"})
    assert "Demo mode" in r.json()["answer"]


def test_only_listed_sites_are_allowed(client):
    allowed = client.get("/", headers={"Origin": SITE})
    other = client.get("/", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == SITE
    assert "access-control-allow-origin" not in other.headers
