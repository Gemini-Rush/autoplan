"""Extracción de PDF: texto por página (para el RAG) e imágenes por página (exámenes escaneados)."""
from __future__ import annotations

import io

from pypdf import PdfReader


def page_texts(data: bytes) -> list[str]:
    r = PdfReader(io.BytesIO(data))
    return [(p.extract_text() or "") for p in r.pages]


def page_images(data: bytes) -> list[bytes | None]:
    """Primera imagen incrustada de cada página (típico de un PDF escaneado)."""
    r = PdfReader(io.BytesIO(data))
    out: list[bytes | None] = []
    for p in r.pages:
        try:
            imgs = list(p.images)
            out.append(imgs[0].data if imgs else None)
        except Exception:
            out.append(None)
    return out


def page_count(data: bytes) -> int:
    return len(PdfReader(io.BytesIO(data)).pages)
