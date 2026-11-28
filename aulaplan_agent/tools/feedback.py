"""Columna «Qué le falta o qué logró».

Versión determinista (la del diseño): error más frecuente por habilidad para
En proceso y En déficit; texto de logro para Entendió; «Falta su hoja» para sin
datos. Gemini puede redactar una versión más rica a partir de las preguntas
falladas, pero siempre con esta como respaldo verificable.
"""
from __future__ import annotations

from aulaplan_agent.schemas import Category
from aulaplan_agent.tools.correction import SKILL_MASTERY_PCT, category


def what_is_missing(score: int | None, skill_pct: dict[str, int], skill_names: dict[str, str],
                    error_counts: dict[str, int] | None = None, error_names: dict[str, str] | None = None) -> str:
    cat = category(score)
    if cat == Category.sin_datos:
        return "Falta su hoja. No hay evidencia para calificar."
    order = list(skill_names)
    if cat == Category.entendio:
        mastered = [s for s in order if skill_pct.get(s, 0) >= SKILL_MASTERY_PCT]
        if len(mastered) == len(order):
            return "Logró: domina las " + _num(len(order)) + " habilidades del tema."
        weak = min(order, key=lambda s: skill_pct.get(s, 0))
        best = [skill_names[s].lower() for s in mastered][:2]
        return "Logró: " + " y ".join(best) + "; afianzar " + skill_names[weak].lower() + "."
    weak = min(order, key=lambda s: (skill_pct.get(s, 0), order.index(s)))
    txt = "Le falta: " + skill_names[weak].lower()
    if error_counts:
        code = max(error_counts, key=lambda k: error_counts[k])
        if error_names and code in error_names:
            txt += " (" + error_names[code].lower() + ")"
    return txt + "."


def _num(n: int) -> str:
    return {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco"}.get(n, str(n))
