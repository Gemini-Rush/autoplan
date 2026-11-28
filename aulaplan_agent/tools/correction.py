"""Corrección y categorías. Todo con código: Gemini no calcula notas.

Política de nota (v1):
- Nota = aciertos ponderados / pesos totales * 20, redondeo half-up al entero.
- Entendió 14–20, En proceso 11–13, En déficit 0–10.
- Hoja «sin datos» no recibe nota.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from aulaplan_agent.schemas import Category

THRESHOLD_VERSION = "v1"
ENTENDIO_MIN = 14
PROCESO_MIN = 11
SKILL_MASTERY_PCT = 70


def round_half_up(x: float) -> int:
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def category(score: int | None) -> Category:
    if score is None:
        return Category.sin_datos
    if score >= ENTENDIO_MIN:
        return Category.entendio
    if score >= PROCESO_MIN:
        return Category.en_proceso
    return Category.en_deficit


def normalize_answer(ans: str | None) -> str | None:
    """Normaliza respuestas: espacios, mayúsculas y fracciones equivalentes simples."""
    if ans is None:
        return None
    a = ans.strip().upper().replace(" ", "")
    if not a:
        return None
    try:
        if "/" in a:
            n, d = a.split("/", 1)
            f = Fraction(int(n), int(d))
            return f"{f.numerator}/{f.denominator}"
    except (ValueError, ZeroDivisionError):
        pass
    return a


@dataclass
class QuestionKey:
    number: int
    skill_id: str
    answer: str
    weight: float = 1.0
    needs_teacher: bool = False  # ítems que requieren criterio docente


@dataclass
class CorrectedItem:
    number: int
    skill_id: str
    observed: str | None
    expected: str
    is_correct: bool | None  # None = requiere revisión docente
    error_code: str | None = None


@dataclass
class SheetScore:
    score: int | None
    category: Category
    items: list[CorrectedItem] = field(default_factory=list)
    skill_pct: dict[str, int] = field(default_factory=dict)
    requires_review: bool = False


def correct_sheet(answers: dict[int, str | None], key: list[QuestionKey], *, exact_fractions: bool = False,
                  error_codes: dict[int, str | None] | None = None, sin_datos: bool = False) -> SheetScore:
    """Compara la lectura aprobada con la clave.

    `exact_fractions`: si es True, 6/16 no es igual a 3/8 (se exige simplificar).
    """
    if sin_datos:
        return SheetScore(score=None, category=Category.sin_datos)
    items: list[CorrectedItem] = []
    got = 0.0
    total = 0.0
    by_skill: dict[str, list[bool]] = {}
    review = False
    for q in key:
        obs = answers.get(q.number)
        total += q.weight
        if q.needs_teacher:
            ok: bool | None = None
            review = True
        else:
            if exact_fractions:
                ok = obs is not None and obs.strip().upper().replace(" ", "") == q.answer.strip().upper().replace(" ", "")
            else:
                ok = obs is not None and normalize_answer(obs) == normalize_answer(q.answer)
        if ok:
            got += q.weight
        by_skill.setdefault(q.skill_id, []).append(bool(ok))
        items.append(CorrectedItem(q.number, q.skill_id, obs, q.answer, ok,
                                   None if ok else (error_codes or {}).get(q.number)))
    score = round_half_up(got / total * 20) if total else None
    skill_pct = {s: round_half_up(sum(v) / len(v) * 100) for s, v in by_skill.items()}
    return SheetScore(score=score, category=category(score), items=items, skill_pct=skill_pct, requires_review=review)
