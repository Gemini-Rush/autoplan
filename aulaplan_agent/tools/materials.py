"""`generate_material`: contenido de material desde los PDF del docente, con página citada.

Gemini redacta el JSON; Python valida las citas (deben ser fragmentos recuperados)
y las cuentas simples con fracciones o enteros.
"""
from __future__ import annotations

import re
from fractions import Fraction

from aulaplan_agent import gemini, prompts
from aulaplan_agent.schemas import MATERIAL_LABEL, MaterialContent, RetrievalResult

_EXPR = re.compile(r"(-?\d+(?:/\d+)?)\s*([+\-−])\s*(-?\d+(?:/\d+)?)")


def _frac(s: str) -> Fraction:
    return Fraction(s)


def check_arithmetic(text: str, answer: str | None) -> bool | None:
    """Verifica «a/b + c/d» contra la respuesta. None = no aplica (no es una cuenta simple)."""
    if not answer:
        return None
    m = _EXPR.search(text)
    if not m:
        return None
    a, op, b = m.groups()
    try:
        val = _frac(a) + _frac(b) if op == "+" else _frac(a) - _frac(b)
        ans = re.search(r"-?\d+(?:/\d+)?", answer.replace(" ", ""))
        return ans is not None and _frac(ans.group(0)) == val
    except (ValueError, ZeroDivisionError):
        return None


def validate_material(content: MaterialContent, retrieval: RetrievalResult) -> tuple[MaterialContent, list[str]]:
    """Comprueba citas y cuentas. Devuelve el contenido anotado y advertencias."""
    by_id = {c.chunk_id: c for c in retrieval.chunks}
    warnings: list[str] = []
    for i, it in enumerate(content.items, start=1):
        if it.source_chunk_id is not None:
            ch = by_id.get(it.source_chunk_id)
            if ch is None:
                warnings.append(f"Ítem {i}: cita un fragmento que no se recuperó; se quitó la fuente.")
                it.source_chunk_id = None
            else:
                it.page, it.document = ch.page, ch.document
        if it.source_chunk_id is None:
            warnings.append(f"Ítem {i}: sin fuente en tus PDF. Revísalo o agrega material.")
        it.verified = check_arithmetic(it.text, it.answer)
        if it.verified is False:
            warnings.append(f"Ítem {i}: la respuesta no coincide con la cuenta. Corrígela antes de aprobar.")
    return content, warnings


def generate_material(kind: str, audience: str, group_reason: str | None, retrieval: RetrievalResult,
                      *, n_items: int = 3, change_request: str | None = None,
                      accessible: bool = False) -> tuple[MaterialContent, list[str], int]:
    if not retrieval.sufficient:
        raise ValueError("No hay evidencia en tus PDF para este material. Sube más material de la sesión.")
    frags = "\n\n".join(f"[{c.chunk_id}] (pág. {c.page} de {c.document})\n{c.text}" for c in retrieval.chunks)
    ask = (f"Tipo de material: {kind} ({MATERIAL_LABEL.get(kind, kind)}).\n"
           f"Para: {audience}.\nMotivo del grupo: {group_reason or 'aula completa'}.\n"
           f"Cantidad de ítems: {n_items}.\n"
           + ("Versión accesible: letra grande, describe cada paso con palabras.\n" if accessible else "")
           + (f"Cambios pedidos por el docente: {change_request}\n" if change_request else "")
           + f"\nFragmentos recuperados:\n{frags}")
    content, ms = gemini.generate_json(ask, MaterialContent, system=prompts.GENERATE_MATERIAL, temperature=0.4)
    if kind == "infografia" and not (3 <= len(content.key_ideas) <= 5):
        raise gemini.GeminiInvalidOutput("La infografía debe tener de 3 a 5 ideas clave.")
    content, warnings = validate_material(content, retrieval)
    return content, warnings, ms
