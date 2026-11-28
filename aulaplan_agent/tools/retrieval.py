"""RAG en memoria (`search_material`) sobre los fragmentos del PDF que envía el backend.

Usa embeddings de Gemini si están disponibles; si no, búsqueda léxica TF-IDF
como contingencia honesta (el resultado dice qué método se usó).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from aulaplan_agent import gemini
from aulaplan_agent.schemas import Chunk, RetrievalResult, RetrievedChunk

MIN_LEXICAL = 0.05
MIN_EMBED = 0.55
_STOP = set("el la los las un una unos unas de del al y o u a en con por para que se es son su sus lo como más menos "
            "este esta estos estas ese esa eso entre sin sobre cada".split())


def _tokens(text: str) -> list[str]:
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return [w for w in re.findall(r"[a-z0-9/]+", t) if w not in _STOP and len(w) > 1]


class MaterialIndex:
    def __init__(self, chunks: list[Chunk], use_embeddings: bool | None = None):
        self.chunks = chunks
        self.method = "lexical"
        self._emb: list[list[float]] | None = None
        if use_embeddings is None:
            use_embeddings = gemini.is_configured()
        if use_embeddings and chunks:
            try:
                self._emb = gemini.embed([c.text for c in chunks])
                self.method = "embeddings"
            except gemini.GeminiUnavailable:
                self._emb = None
        self._tf = [Counter(_tokens(c.text)) for c in chunks]
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = max(1, len(chunks))
        self._idf = {w: math.log((n + 1) / (d + 0.5)) for w, d in df.items()}

    def _lex(self, query: str) -> list[float]:
        q = Counter(_tokens(query))
        qv = {w: c * self._idf.get(w, 0.0) for w, c in q.items()}
        qn = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        out = []
        for tf in self._tf:
            dv = {w: c * self._idf.get(w, 0.0) for w, c in tf.items()}
            dn = math.sqrt(sum(v * v for v in dv.values())) or 1.0
            out.append(sum(qv[w] * dv.get(w, 0.0) for w in qv) / (qn * dn))
        return out

    def search(self, query: str, k: int = 3) -> RetrievalResult:
        if not self.chunks:
            return RetrievalResult(query=query, method=self.method, chunks=[], sufficient=False)
        if self._emb is not None:
            qe = gemini.embed([query])[0]
            scores = [_cos(qe, e) for e in self._emb]
            thr = MIN_EMBED
        else:
            scores = self._lex(query)
            thr = MIN_LEXICAL
        ranked = sorted(range(len(self.chunks)), key=lambda i: -scores[i])[:k]
        hits = [RetrievedChunk(**self.chunks[i].model_dump(), score=round(scores[i], 4)) for i in ranked if scores[i] >= thr]
        return RetrievalResult(query=query, method=self.method, chunks=hits, sufficient=bool(hits))


def _cos(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def chunk_pages(document: str, pages: list[str], max_chars: int = 900) -> list[Chunk]:
    """Divide el texto por página en fragmentos con id y página."""
    out: list[Chunk] = []
    for pno, text in enumerate(pages, start=1):
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        buf = ""
        part = 0
        for p in paras or [text.strip()]:
            if buf and len(buf) + len(p) > max_chars:
                out.append(Chunk(chunk_id=f"{document}#p{pno}-{part}", document=document, page=pno, text=buf))
                part += 1
                buf = ""
            buf = (buf + "\n" + p).strip()
        if buf:
            out.append(Chunk(chunk_id=f"{document}#p{pno}-{part}", document=document, page=pno, text=buf))
    return out
