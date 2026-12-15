"""Sigrun's knowledge base (RAG).

Markdown files in backend/knowledge/ are split into sections (one per "## "
heading). For each family message we find the most relevant sections and give
them to the model, so answers about probate, CPP, death certificates and so on
come from checked facts instead of the model's memory.

Search works with no setup (BM25 keyword ranking). If AI_EMBED_MODEL is set
(e.g. nomic-embed-text in Ollama), meaning-based search is blended in; the
embeddings are cached in knowledge/.embeddings.json and only recomputed for
sections that changed. Edit or add .md files any time: they're re-read
automatically.
"""

import hashlib
import json
import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import llm

log = logging.getLogger(__name__)

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
CACHE = KNOWLEDGE_DIR / ".embeddings.json"

STOP = set("""a an and are as at be but by can do does for from had has have how i if in into is it its me my of on or our
so that the their them there they this to was we what when where which who why will with you your he she his her him
us about after before need want get just also than then any some""".split())


# How families ask vs. how the documents say it.
SYNONYMS = {
    "expensive": "cost fee tax price", "cost": "fee price tax", "much": "cost fee amount", "price": "cost fee",
    "probate": "estate administration tax certificate appointment trustee", "executor": "estate trustee",
    "money": "benefit payment bank account", "taxes": "tax return cra", "funeral": "funeral home",
    "certificate": "death certificate serviceontario", "pension": "cpp survivor benefit", "tell": "telling people message",
    "text": "message telling people", "lawyer": "lawyer estate", "will": "will executor", "obit": "obituary",
}


@dataclass
class Chunk:
    doc: str
    title: str
    text: str
    tokens: List[str]
    key: str


def _tokens(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9$]+", text.lower())
    out = []
    for w in words:
        if w in STOP or len(w) < 2:
            continue
        for suffix in ("ing", "es", "s"):  # tiny stemmer: lawyers -> lawyer, taxes -> tax
            if w.endswith(suffix) and len(w) - len(suffix) >= 3:
                w = w[: -len(suffix)]
                break
        out.append(w)
    return out


_state: Dict[str, object] = {"sig": None, "chunks": [], "df": {}, "avg": 1.0, "vecs": {}}


def _signature() -> Tuple:
    return tuple(sorted((p.name, p.stat().st_mtime) for p in KNOWLEDGE_DIR.glob("*.md")))


def _load() -> List[Chunk]:
    sig = _signature()
    if sig == _state["sig"]:
        return _state["chunks"]  # type: ignore[return-value]
    chunks: List[Chunk] = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        doc = (re.search(r"^# (.+)$", raw, re.M) or [None, path.stem])[1].strip()
        for part in re.split(r"^## ", raw, flags=re.M)[1:]:
            title, _, body = part.partition("\n")
            body = body.strip()
            if not body:
                continue
            full = f"{doc} > {title.strip()}\n{body}"
            chunks.append(Chunk(doc=doc, title=title.strip(), text=body, tokens=_tokens(full),
                                key=hashlib.sha1(full.encode()).hexdigest()[:16]))
    df: Dict[str, int] = {}
    for c in chunks:
        for t in set(c.tokens):
            df[t] = df.get(t, 0) + 1
    _state.update(sig=sig, chunks=chunks, df=df, avg=(sum(len(c.tokens) for c in chunks) / max(len(chunks), 1)), vecs={})
    log.info("Knowledge base: %d sections from %s", len(chunks), KNOWLEDGE_DIR)
    return chunks


def _bm25(query: List[str], chunks: List[Chunk]) -> List[float]:
    n, df, avg = len(chunks), _state["df"], _state["avg"]
    scores = []
    for c in chunks:
        tf: Dict[str, int] = {}
        for t in c.tokens:
            tf[t] = tf.get(t, 0) + 1
        s = 0.0
        for q in set(query):
            if q not in tf:
                continue
            idf = math.log(1 + (n - df.get(q, 0) + 0.5) / (df.get(q, 0) + 0.5))  # type: ignore[union-attr]
            f = tf[q]
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(c.tokens) / avg))  # type: ignore[operator]
        scores.append(s)
    return scores


def _vectors(chunks: List[Chunk]) -> Optional[Dict[str, List[float]]]:
    if not llm.embed_enabled():
        return None
    vecs: Dict[str, List[float]] = _state["vecs"]  # type: ignore[assignment]
    if not vecs and CACHE.exists():
        try:
            cached = json.loads(CACHE.read_text())
            if cached.get("model") == llm.embed_model():
                vecs.update(cached.get("vectors", {}))
        except ValueError:
            pass
    missing = [c for c in chunks if c.key not in vecs]
    if missing:
        got = llm.embed([f"{c.doc} > {c.title}\n{c.text}" for c in missing])
        if got is None:
            return None
        for c, v in zip(missing, got):
            vecs[c.key] = v
        try:
            CACHE.write_text(json.dumps({"model": llm.embed_model(), "vectors": {c.key: vecs[c.key] for c in chunks}}))
        except OSError:
            pass
    return vecs


def _cos(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def search(query: str, k: int = 5) -> List[Chunk]:
    chunks = _load()
    if not chunks or not query.strip():
        return []
    q = query.lower()
    q += " " + " ".join(v for k, v in SYNONYMS.items() if re.search(rf"\b{k}\b", q))
    kw = _bm25(_tokens(q), chunks)
    top = max(kw) or 1.0
    scores = [s / top for s in kw]
    vecs = _vectors(chunks)
    if vecs:
        qv = llm.embed([query])
        if qv:
            sem = [_cos(qv[0], vecs[c.key]) if c.key in vecs else 0.0 for c in chunks]
            scores = [0.4 * a + 0.6 * max(b, 0.0) for a, b in zip(scores, sem)]
    ranked = sorted(range(len(chunks)), key=lambda i: -scores[i])
    return [chunks[i] for i in ranked[:k] if scores[i] > 0.05]


def context_for(query: str, k: int = 5) -> str:
    """The text block given to the model."""
    hits = search(query, k)
    if not hits:
        return ""
    return "\n\n".join(f"[{c.doc} > {c.title}]\n{c.text}" for c in hits)
