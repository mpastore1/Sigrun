"""A stand-in for Ollama so tests can exercise the AI paths without a model."""
import json
from typing import Any, Dict, List

import httpx


class Resp:
    def __init__(self, data: Dict[str, Any], status: int = 200):
        self.status_code = status
        self._data = data
        self.text = json.dumps(data)

    def json(self):
        return self._data


class FakeOllama:
    def __init__(self):
        self.calls: List[Dict[str, Any]] = []
        self.down = False
        self.override = None  # a raw string to return instead of the rules below

    def answer(self, user: str) -> str:
        u = user.lower()
        acts: List[Dict[str, str]] = []
        if "greet" in u and "first time" in u:
            return json.dumps({"reply": "Hi Sam, I'm so sorry about Rose. What would help most right now?", "actions": []})
        if "lawyer" in u:
            acts.append({"type": "find_service", "need": "estate lawyer", "location": "Etobicoke" if "etobicoke" in u else ""})
        if "obituary" in u:
            acts.append({"type": "write_obituary"})
        if "paperwork" in u:
            acts.append({"type": "start_paperwork"})
        if "etobicoke" in u and "lawyer" not in u:
            acts.append({"type": "add_details", "category": "find_service", "note": user})
        reply = "Of course. I'll take care of that and check with you before anything goes out." if acts else "I'm here with you."
        return json.dumps({"reply": reply, "actions": acts})

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "body": json})
        if self.down:
            raise httpx.ConnectError("refused")
        if url.endswith("/api/embed"):
            return Resp({"embeddings": [[1.0, 0.0] for _ in json["input"]]})
        user = [m for m in json["messages"] if m["role"] == "user"][-1]["content"]
        system = next((m["content"] for m in json["messages"] if m["role"] == "system"), "")
        if self.override is not None:
            content = self.override
        elif "You are Sigrun" in system:
            content = self.answer(user)
        else:  # a drafting request (obituary, letter...): echo the facts back as the "draft"
            content = "DRAFT based on: " + user
        return Resp({"message": {"role": "assistant", "content": content}, "done_reason": "stop"})

    def install(self, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "ollama")
        monkeypatch.setenv("AI_MODEL", "qwen2.5:7b-instruct")
        monkeypatch.delenv("AI_EMBED_MODEL", raising=False)
        monkeypatch.setattr(httpx, "post", self.post)
        return self
