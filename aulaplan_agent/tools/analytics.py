"""KPIs deterministas. Nunca los calcula Gemini.

Cada KPI devuelve numerador y denominador explícitos.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from aulaplan_agent.schemas import Category, StudentScore
from aulaplan_agent.tools.correction import ENTENDIO_MIN, SKILL_MASTERY_PCT, category


def pct(a: int, b: int) -> int | None:
    return round(a / b * 100) if b else None


@dataclass
class Kpi:
    key: str
    title: str
    num: int | None
    den: int | None
    value: str
    definition: str

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def classroom_kpis(registered: int, baseline: dict[str, int | None], followup: dict[str, int | None] | None,
                   *, groups_min_covered: tuple[int, int] | None = None,
                   teacher_corrections: tuple[int, int] | None = None,
                   top_error: tuple[str, int, int] | None = None) -> list[Kpi]:
    """`baseline`/`followup`: código -> nota (None = sin datos)."""
    ev_base = [c for c, n in baseline.items() if n is not None]
    out: list[Kpi] = []
    current = followup if followup else baseline
    ev_cur = [c for c, n in current.items() if n is not None]
    out.append(Kpi("coverage", "Cobertura de evaluación", len(ev_cur), registered,
                   f"{pct(len(ev_cur), registered) or 0}%", "Alumnos con evidencia suficiente entre los registrados."))
    if followup:
        paired = [c for c in ev_base if followup.get(c) is not None]
        dom_a = sum(1 for c in paired if baseline[c] >= ENTENDIO_MIN)
        dom_h = sum(1 for c in paired if followup[c] >= ENTENDIO_MIN)
        below = [c for c in paired if baseline[c] < ENTENDIO_MIN]
        sup = sum(1 for c in below if followup[c] >= ENTENDIO_MIN)
        n = len(paired)
        pa, ph = pct(dom_a, n), pct(dom_h, n)
        diff = (ph - pa) if (pa is not None and ph is not None) else None
        out += [
            Kpi("mastery_now", "Dominio ahora", dom_h, n, f"{ph or 0}%", f"Alcanzan el umbral (nota {ENTENDIO_MIN}) en el seguimiento."),
            Kpi("need_now", "Necesidad de refuerzo", n - dom_h, n, f"{pct(n - dom_h, n) or 0}%", "Siguen bajo el umbral en el seguimiento."),
            Kpi("mastery_gain", "Mejora del dominio", diff, n, (f"{diff:+d} pp" if diff is not None else "—"),
                "Diferencia en puntos porcentuales, mismos alumnos antes y ahora."),
            Kpi("deficit_overcome", "Superación del déficit", sup, len(below), f"{pct(sup, len(below)) or 0}%",
                "Estaban bajo el umbral y ahora lo alcanzan."),
        ]
    else:
        n = len(ev_base)
        dom = sum(1 for c in ev_base if baseline[c] >= ENTENDIO_MIN)
        out += [
            Kpi("mastery_now", "Dominio", dom, n, f"{pct(dom, n) or 0}%", f"Alcanzan el umbral (nota {ENTENDIO_MIN})."),
            Kpi("need_now", "Necesidad de refuerzo", n - dom, n, f"{pct(n - dom, n) or 0}%", "Bajo el umbral."),
        ]
    if groups_min_covered:
        a, b = groups_min_covered
        out.append(Kpi("min_attention", "Atención mínima cubierta", a, b, f"{pct(a, b) or 0}%",
                       "Grupos que recibieron su mínimo de minutos con el docente."))
    if top_error:
        label, a, b = top_error
        out.append(Kpi("top_error", "Error más frecuente", a, b, f"{a} de {b}", label))
    if teacher_corrections:
        a, b = teacher_corrections
        out.append(Kpi("teacher_corrections", "Correcciones docentes", a, b, str(a),
                       "Extracciones de la IA que el docente revisó y modificó."))
    return out


def distribution(scores: dict[str, int | None]) -> dict[str, int]:
    c = Counter(category(n).value for n in scores.values())
    return {k.value: c.get(k.value, 0) for k in Category}


def skill_table(paired: list[tuple[StudentScore, StudentScore]], skills: list[str]) -> list[dict]:
    rows = []
    n = len(paired)
    for s in skills:
        ma = sum(1 for a, _ in paired if a.skill_pct.get(s, 0) >= SKILL_MASTERY_PCT)
        mh = sum(1 for _, b in paired if b.skill_pct.get(s, 0) >= SKILL_MASTERY_PCT)
        rows.append({"skill_id": s, "evaluated": n, "mastery_before": ma, "mastery_now": mh,
                     "pct_before": pct(ma, n), "pct_now": pct(mh, n),
                     "gain_pp": (pct(mh, n) - pct(ma, n)) if n else None,
                     "need_now": n - mh})
    return rows


def aggregate_classrooms(rows: list[dict]) -> dict:
    """Suma numeradores y denominadores; no promedia porcentajes."""
    with_f = [r for r in rows if r.get("mastery_now") is not None]
    tot = {k: sum(r[k] for r in with_f) for k in ("paired", "mastery_before", "mastery_now", "below", "overcome")}
    tot["registered"] = sum(r["registered"] for r in rows)
    tot["evaluated"] = sum(r["evaluated"] for r in rows)
    return tot


def is_mastered(cat: Category) -> bool:
    return cat == Category.entendio
