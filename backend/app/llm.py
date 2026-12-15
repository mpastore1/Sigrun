"""One small client for the AI that writes Sigrun's replies and drafts.

AI_PROVIDER picks where the model runs:
  ollama  a model on this computer through Ollama (nothing leaves the machine)
  hf      Hugging Face Inference Providers (needs HF_TOKEN)
  openai  any other OpenAI-compatible server, e.g. LM Studio (set AI_BASE_URL)
  none    AI off (the family chat will say Sigrun can't reply; the team still sees messages)

Ollama uses its own /api/chat, which handles reasoning models like gpt-oss
properly and can force JSON output. Anything that goes wrong returns None and
records why in `last_error`, which the team dashboard shows.
"""

import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

import httpx

log = logging.getLogger(__name__)

last_error: Optional[str] = None

DEFAULTS = {
    "ollama": {"base": "http://localhost:11434", "model": "qwen2.5:7b-instruct"},
    "hf": {"base": "https://router.huggingface.co/v1", "model": "openai/gpt-oss-20b"},
    "openai": {"base": "http://localhost:1234/v1", "model": "local-model"},
}


def provider() -> str:
    p = (os.getenv("AI_PROVIDER") or "none").strip().lower()
    if p == "hf" and not os.getenv("HF_TOKEN"):
        return "none"
    return p if p in DEFAULTS else "none"


def enabled() -> bool:
    return provider() != "none"


def model() -> str:
    return os.getenv("AI_MODEL") or DEFAULTS.get(provider(), {}).get("model", "")


def base_url() -> str:
    p = provider()
    base = (os.getenv("AI_BASE_URL") or DEFAULTS.get(p, {}).get("base", "")).rstrip("/")
    if p == "ollama" and base.endswith("/v1"):  # accept the OpenAI-style URL too
        base = base[:-3]
    return base


def describe() -> str:
    return f"{provider()} · {model()}" if enabled() else "off"


def is_reasoning() -> bool:
    name = model().lower()
    return any(x in name for x in ("gpt-oss", "deepseek-r1", "qwq", "magistral")) or bool(os.getenv("AI_REASONING_EFFORT"))


def _clean(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def _fail(msg: str) -> None:
    global last_error
    last_error = msg
    log.warning("AI call failed: %s", msg)


def chat(messages: List[Dict[str, str]], system: Optional[str] = None, max_tokens: int = 1200,
         temperature: float = 0.4, timeout: float = 180.0, schema: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Send a conversation, get the model's text back (or None). `schema` asks for JSON in that shape."""
    global last_error
    p = provider()
    if p == "none":
        _fail("AI_PROVIDER is not set in backend/.env")
        return None
    msgs = ([{"role": "system", "content": system}] if system else []) + messages
    reasoning = is_reasoning()
    if reasoning:  # thinking counts against the token budget: leave room for the answer
        max_tokens = max(max_tokens + 2500, 3000)
        timeout = max(timeout, 300.0)
    try:
        if p == "ollama":
            body: Dict[str, Any] = {"model": model(), "messages": msgs, "stream": False,
                                    "options": {"temperature": temperature, "num_predict": max_tokens}}
            if reasoning and "gpt-oss" in model().lower():
                body["think"] = (os.getenv("AI_REASONING_EFFORT") or "low")
            if schema and not reasoning:
                body["format"] = schema  # Ollama structured outputs
            r = httpx.post(f"{base_url()}/api/chat", json=body, timeout=timeout)
            if r.status_code >= 400:
                _fail(f"Ollama answered {r.status_code}: {r.text[:200]}")
                return None
            data = r.json()
            text = _clean(data.get("message", {}).get("content", ""))
            done = data.get("done_reason")
        else:
            headers = {"Content-Type": "application/json"}
            key = os.getenv("HF_TOKEN") if p == "hf" else os.getenv("AI_API_KEY")
            if key:
                headers["Authorization"] = f"Bearer {key}"
            body = {"model": model(), "messages": msgs, "max_tokens": max_tokens, "temperature": temperature, "stream": False}
            if reasoning:
                body["reasoning_effort"] = (os.getenv("AI_REASONING_EFFORT") or "low")
            r = httpx.post(f"{base_url()}/chat/completions", json=body, headers=headers, timeout=timeout)
            if r.status_code >= 400:
                _fail(f"{p} answered {r.status_code}: {r.text[:200]}")
                return None
            choice = r.json()["choices"][0]
            text = _clean(choice["message"].get("content") or "")
            done = choice.get("finish_reason")
        if not text:
            _fail(f"{model()} returned an empty answer (stopped because: {done}). "
                  "If it says 'length', it ran out of room while thinking: set AI_REASONING_EFFORT=low.")
            return None
        last_error = None
        return text
    except httpx.TimeoutException:
        _fail(f"{model()} took longer than {int(timeout)}s to answer")
    except httpx.ConnectError:
        _fail(f"couldn't reach {p} at {base_url()}. Is it running?")
    except Exception as e:  # bad response shape etc.
        _fail(f"{p}: {e}")
    return None


def complete(system: str, prompt: str, max_tokens: int = 1200, temperature: float = 0.4) -> Optional[str]:
    return chat([{"role": "user", "content": prompt}], system=system, max_tokens=max_tokens, temperature=temperature)


# ---------------------------------------------------------------- embeddings (optional, for the knowledge base)

def embed_model() -> str:
    return os.getenv("AI_EMBED_MODEL", "").strip()


def embed_enabled() -> bool:
    return provider() == "ollama" and bool(embed_model())


def embed(texts: List[str]) -> Optional[List[List[float]]]:
    if not embed_enabled() or not texts:
        return None
    try:
        r = httpx.post(f"{base_url()}/api/embed", json={"model": embed_model(), "input": texts}, timeout=120)
        if r.status_code >= 400:
            log.warning("Embedding failed (%s): %s", r.status_code, r.text[:200])
            return None
        vecs = r.json().get("embeddings")
        return vecs if vecs and len(vecs) == len(texts) else None
    except Exception as e:
        log.warning("Embedding failed: %s", e)
        return None


# ---------------------------------------------------------------- dashboard check

def check() -> dict:
    if not enabled():
        why = "HF_TOKEN is missing" if (os.getenv("AI_PROVIDER") or "").lower() == "hf" else "AI_PROVIDER is not set"
        return {"ok": False, "provider": provider(), "model": model(), "error": f"AI is off: {why} in backend/.env"}
    t = time.time()
    out = complete("You are friendly and brief.", "Say hello to a grieving family in under 12 words.", max_tokens=60)
    res = {"ok": bool(out), "provider": provider(), "model": model(), "seconds": round(time.time() - t, 1),
           "sample": out, "error": None if out else last_error}
    if embed_model():
        res["embeddings"] = "working" if embed(["test"]) else f"{embed_model()} not answering (ollama pull {embed_model()}?)"
    return res