import json
import os
import tempfile

os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
os.environ["SMS_MODE"] = "dry_run"

import httpx
from fastapi.testclient import TestClient

from app import llm, rag
from app.main import app
from tests.fake_ai import FakeOllama, Resp
from tests.ops import ops_client


def start(c):
    return c.post("/api/family/start", json={"deceased_name": "Rose Tremblay", "organizer_name": "Sam Tremblay"}).json()["token"]


def test_knowledge_search_finds_the_right_sections():
    assert any("Estate Administration Tax" in h.title for h in rag.search("how much is probate tax in ontario")[:2])
    assert rag.search("cpp death benefit amount")[0].title.startswith("Canada Pension Plan")
    assert any("death certificate" in h.title.lower() for h in rag.search("where do I order a death certificate"))
    assert any("obituary" in h.doc.lower() for h in rag.search("what goes in an obituary"))
    assert rag.search("") == []


def test_provider_settings(monkeypatch):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers)
        if "/api/chat" in url:
            return Resp({"message": {"content": "<think>hmm</think>Hello there"}, "done_reason": "stop"})
        return Resp({"choices": [{"message": {"content": "Hi"}, "finish_reason": "stop"}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("AI_PROVIDER", "hf")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    assert llm.provider() == "none"
    monkeypatch.setenv("HF_TOKEN", "hf_x")
    llm.complete("sys", "hi")
    assert seen["url"] == "https://router.huggingface.co/v1/chat/completions" and seen["headers"]["Authorization"] == "Bearer hf_x"
    assert seen["body"]["reasoning_effort"] == "low"  # default hf model is gpt-oss

    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("AI_MODEL", "gpt-oss:20b")
    monkeypatch.setenv("AI_BASE_URL", "http://localhost:11434/v1")  # old-style URL still works
    assert llm.complete("sys", "hi") == "Hello there"
    assert seen["url"] == "http://localhost:11434/api/chat"
    assert seen["body"]["think"] == "low" and seen["body"]["options"]["num_predict"] >= 3000
    monkeypatch.setenv("AI_MODEL", "qwen2.5:7b-instruct")
    llm.chat([{"role": "user", "content": "x"}], schema={"type": "object"})
    assert "think" not in seen["body"] and seen["body"]["format"] == {"type": "object"}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    assert llm.complete("sys", "hi") is None and "Is it running" in llm.last_error


def test_chat_is_ai_written_and_grounded(monkeypatch):
    ai = FakeOllama().install(monkeypatch)
    with TestClient(app) as c:
        tok = start(c)
        page = c.post(f"/api/family/{tok}/greet").json()
        assert page["chat"][0]["body"].startswith("Hi Sam") and not page["ai_error"]

        page = c.post(f"/api/family/{tok}/chat", json={"body": "We need an estate lawyer, is probate expensive?"}).json()
        assert page["chat"][-1]["body"].startswith("Of course") and "•" not in page["chat"][-1]["body"]
        assert [t["title"] for t in page["tasks"]] == ["Find an estate lawyer"]
        system = ai.calls[-1]["body"]["messages"][0]["content"]
        assert "Estate Administration Tax" in system and "$15 for every $1,000" in system  # RAG facts reached the model

        page = c.post(f"/api/family/{tok}/chat", json={"body": "Etobicoke, and yes there's a will"}).json()
        assert len(page["tasks"]) == 1  # didn't open a second lawyer task
        assert any("Details added" in e["text"] for e in page["timeline"])

        page = c.post(f"/api/family/{tok}/chat", json={"body": "Can you also do the obituary?"}).json()
        ob = [t for t in page["tasks"] if t["title"] == "Write the obituary"][0]
        assert ob["status"] == "awaiting_family"


def test_model_down_means_no_canned_reply(monkeypatch):
    ai = FakeOllama().install(monkeypatch)
    with TestClient(app) as c:
        tok = start(c)
        ai.down = True
        page = c.post(f"/api/family/{tok}/chat", json={"body": "hello?"}).json()
        assert page["ai_error"] and page["awaiting_reply"]
        assert [m["role"] for m in page["chat"]] == ["family"]  # nothing pretended to answer
        with ops_client() as ops:
            q = ops.get("/api/ops/queue").json()
            assert any(m["body"] == "hello?" for m in q["messages"])  # the coordinator sees it
        ai.down = False
        page = c.post(f"/api/family/{tok}/retry").json()
        assert not page["awaiting_reply"] and page["chat"][-1]["role"] == "sigrun"


def test_unusable_answers(monkeypatch):
    ai = FakeOllama().install(monkeypatch)
    with TestClient(app) as c:
        tok = start(c)
        ai.override = "I'm so sorry. Tell me a little about what you need first."  # no JSON: still used
        page = c.post(f"/api/family/{tok}/chat", json={"body": "help"}).json()
        assert page["chat"][-1]["body"].startswith("I'm so sorry")
        ai.override = json.dumps({"reply": "Done! I've booked Patel Law for Thursday.", "actions": []})
        page = c.post(f"/api/family/{tok}/chat", json={"body": "book the lawyer"}).json()
        assert "booked Patel" not in json.dumps(page["chat"]) and page["awaiting_reply"]


def test_ai_check(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "none")
    with ops_client() as c:
        r = c.get("/api/ops/ai-check").json()
        assert r["ok"] is False and "AI_PROVIDER" in r["error"]
    FakeOllama().install(monkeypatch)
    with ops_client() as c:
        assert c.get("/api/ops/ai-check").json()["ok"] is True
