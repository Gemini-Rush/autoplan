"""Lógica de dominio del backend: estado de la sesión, aprobaciones, diagnóstico y eventos."""
from __future__ import annotations

from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from aulaplan_agent.schemas import CATEGORY_LABEL, Category, StudentScore
from aulaplan_agent.tools.correction import QuestionKey, category, correct_sheet
from aulaplan_agent.tools.feedback import what_is_missing

# Taxonomía pequeña de errores (acordada para fracciones; ampliable por tema).
ERROR_TAXONOMY: dict[str, str] = {
    "ok": "Procedimiento correcto",
    "suma": "Suma numeradores y denominadores",
    "simpl": "No simplifica el resultado",
    "calc": "Error de cálculo",
    "equiv": "Multiplica solo el numerador",
    "plantea": "Plantea mal la operación del problema",
    "sin": "Sin procedimiento visible",
}

MISSING_REASON = {
    "ilegible": ("Hoja ilegible", "Vuelve a escanear su hoja o sube una foto nueva; luego entra a un grupo."),
    "ausente": ("No se presentó", "Tomará el examen de rezagados. Cuando lo subas, AulaPlan lo ubica en un grupo."),
    "no_rindio": ("No pudo rendir", "Falta justificada: tomará el examen de rezagados cuando pueda."),
}

STEP_NAMES = ["Subir", "Revisar lectura", "Grupos", "Plan de refuerzo", "Material", "Seguimiento"]
CASCADE = ["reading", "groups", "material", "followup"]


def get_session(db: Session, session_id: int) -> m.ClassSession:
    s = db.get(m.ClassSession, session_id)
    if not s:
        raise HTTPException(404, "Sesión no encontrada")
    return s


def assessment(db: Session, s: m.ClassSession, kind: str, create: bool = False) -> m.Assessment | None:
    a = db.scalar(select(m.Assessment).where(m.Assessment.session_id == s.id, m.Assessment.kind == kind))
    if a is None and create:
        a = m.Assessment(session_id=s.id, kind=kind, date=date.today())
        db.add(a)
        db.flush()
        if kind == "followup":
            base = assessment(db, s, "baseline")
            if base:
                for q in base.questions:
                    db.add(m.Question(assessment_id=a.id, number=q.number, prompt=q.prompt, answer=q.answer,
                                      skill_code=q.skill_code, weight=q.weight, needs_teacher=q.needs_teacher))
                db.flush()
    return a


def names_map(s: m.ClassSession) -> dict[str, str]:
    return {st.code: (st.identity.name if st.identity else st.code) for st in s.classroom.students}


def skill_names(s: m.ClassSession) -> dict[str, str]:
    return {k.code: k.name for k in s.skills}


# ---------------- Aprobaciones ----------------

def active_approvals(db: Session, s: m.ClassSession) -> dict[str, m.Approval]:
    rows = db.scalars(select(m.Approval).where(m.Approval.session_id == s.id, m.Approval.undone_at.is_(None))).all()
    return {r.kind: r for r in rows}


def is_approved(db: Session, s: m.ClassSession, kind: str) -> bool:
    return kind in active_approvals(db, s)


def approve(db: Session, s: m.ClassSession, kind: str, target_id: int | None = None) -> m.Approval:
    cur = active_approvals(db, s).get(kind)
    if cur:
        return cur
    a = m.Approval(session_id=s.id, kind=kind, target_id=target_id)
    db.add(a)
    step_key = {"reading": "2", "groups": "3", "material": "5"}.get(kind)
    if step_key:
        s.step_dates = {**(s.step_dates or {}), step_key: date.today().isoformat()}
    record_event(db, s.id, "Aprobación", "ok", f"Docente aprobó: {kind}")
    return a


def undo(db: Session, s: m.ClassSession, kind: str) -> list[str]:
    """Deshace una aprobación y todo lo que depende de ella. Devuelve lo invalidado."""
    base = kind.split(":")[0]
    idx = CASCADE.index("followup" if base.startswith("followup") else base)
    undone: list[str] = []
    for k, a in active_approvals(db, s).items():
        kb = "followup" if k.startswith("followup") else k
        same_group_results = base == "followup_reading" and k == kind.replace("followup_reading", "followup_results")
        if k == kind or same_group_results or (base not in ("followup_reading", "followup_results")
                                               and CASCADE.index(kb) > idx):
            a.undone_at = datetime.now()
            undone.append(k)
    if base in ("reading", "groups"):
        for p in db.scalars(select(m.Plan).where(m.Plan.session_id == s.id)):
            p.valid = False
        undone.append("plan")
    if base == "reading" and s.skipped_reinforcement:
        s.skipped_reinforcement = False
    if base != "followup_results":
        s.closed = False
    record_event(db, s.id, "Deshacer", "ok", "Se deshizo: " + ", ".join(undone))
    return undone


# ---------------- Diagnóstico ----------------

def keys(a: m.Assessment) -> list[QuestionKey]:
    return [QuestionKey(q.number, q.skill_code, q.answer, q.weight, q.needs_teacher) for q in a.questions]


def score_assessment(s: m.ClassSession, a: m.Assessment | None) -> dict[str, StudentScore]:
    """Notas por alumno (código). Los alumnos sin hoja o con hoja «sin datos» quedan sin nota."""
    out: dict[str, StudentScore] = {}
    codes = [st.code for st in s.classroom.students]
    if a is None:
        return {c: StudentScore(student_code=c, score=None, category=Category.sin_datos) for c in codes}
    k = keys(a)
    by_code = {sh.student_code: sh for sh in a.sheets if sh.student_code}
    for c in codes:
        sh = by_code.get(c)
        if sh is None or sh.status in ("sin_datos", "rejected", "pending"):
            out[c] = StudentScore(student_code=c, score=None, category=Category.sin_datos)
            continue
        answers = {r.question_number: r.final_answer for r in sh.responses}
        errs = {r.question_number: r.final_error for r in sh.responses}
        res = correct_sheet(answers, k, exact_fractions=s.exact_fractions, error_codes=errs)
        ec: dict[str, int] = {}
        for it in res.items:
            if it.is_correct is False and it.error_code and it.error_code != "ok":
                ec[it.error_code] = ec.get(it.error_code, 0) + 1
        out[c] = StudentScore(student_code=c, score=res.score, category=res.category, skill_pct=res.skill_pct,
                              error_counts=ec)
    return out


def student_rows(db: Session, s: m.ClassSession, base: dict[str, StudentScore] | None = None,
                 fu: dict[str, StudentScore] | None = None) -> list[dict]:
    """Filas para Resumen y Resultados: antes, ahora, estado y «qué le falta o qué logró».

    `fu` solo debe traer resultados de seguimiento con lectura aprobada.
    """
    if base is None:
        base = score_assessment(s, assessment(db, s, "baseline"))
    nm = names_map(s)
    sk = skill_names(s)
    gmap = {gm.student_code: g for g in groups_of(db, s) for gm in g.members}
    rows = []
    for c, b in base.items():
        now = fu[c] if fu else b
        delta = (now.score - b.score) if (fu and now.score is not None and b.score is not None) else None
        g = gmap.get(c)
        rows.append({
            "code": c, "name": nm.get(c, c),
            "group_id": g.id if g else None, "group_index": g.index if g else None, "group_name": g.name if g else None,
            "before": b.score, "now": now.score if fu else None, "delta": delta,
            "category": (now if fu else b).category.value, "category_label": CATEGORY_LABEL[(now if fu else b).category],
            "skills_before": b.skill_pct, "skills_now": now.skill_pct if fu else None,
            "feedback": what_is_missing((now if fu else b).score, (now if fu else b).skill_pct, sk,
                                        (now if fu else b).error_counts, ERROR_TAXONOMY),
        })
    return rows


def groups_of(db: Session, s: m.ClassSession) -> list[m.Group]:
    return list(db.scalars(select(m.Group).where(m.Group.session_id == s.id).order_by(m.Group.index)))


# ---------------- Estado de la sesión ----------------

def session_state(db: Session, s: m.ClassSession) -> dict:
    ap = active_approvals(db, s)
    base = assessment(db, s, "baseline")
    sheets = base.sheets if base else []
    has_plan = db.scalar(select(m.Plan.id).where(m.Plan.session_id == s.id, m.Plan.valid.is_(True),
                                                 m.Plan.status.in_(["OPTIMAL", "FEASIBLE"])).limit(1)) is not None
    gs = groups_of(db, s)
    fu_done = bool(gs) and all(f"followup_results:{g.id}" in ap for g in gs)
    if s.closed or s.skipped_reinforcement or (fu_done and "material" in ap):
        step = 7
    elif not sheets:
        step = 1
    elif "reading" not in ap:
        step = 2
    elif "groups" not in ap:
        step = 3
    elif not has_plan:
        step = 4
    elif "material" not in ap:
        step = 5
    else:
        step = 6
    block = {
        2: "Aprueba la lectura para calcular las notas y seguir.",
        3: "Aprueba los grupos para planificar el refuerzo.",
        4: "Genera un plan de tiempo factible para seguir.",
        5: "Aprueba el material para pasar al seguimiento.",
    }.get(step)
    pending_sheets = sum(1 for sh in sheets if sh.status == "pending")
    doubtful = sum(1 for sh in sheets if sh.overall_confidence in ("Baja", "Sin datos") or sh.status == "sin_datos")
    unassigned = sum(1 for sh in sheets if not sh.student_code)
    if step == 1:
        msg = "Paso 1 de 6. Sube los exámenes, la clave y los PDF de la sesión."
    elif step == 2:
        msg = f"Paso 2 de 6. Hay {doubtful} hojas dudosas para revisar antes de calcular las notas."
    elif step == 3:
        msg = "Paso 3 de 6. Los grupos están propuestos y falta que los apruebes."
    elif step == 4:
        msg = "Paso 4 de 6. Falta generar el plan de tiempo de la clase de refuerzo."
    elif step == 5:
        msg = "Paso 5 de 6. Falta crear y aprobar el material de refuerzo."
    elif step == 6:
        msg = "Paso 6 de 6. Falta subir el examen de seguimiento para comparar antes y ahora."
    else:
        msg = ("Ciclo cerrado sin refuerzo: todos aprobaron." if s.skipped_reinforcement
               else "Ciclo terminado. Ya puedes ver quién mejoró y qué le falta a cada alumno.")
    waiting = step in (2, 3, 5)
    return {
        "step": step, "max_step": min(step, 6), "blocked_reason": block,
        "approvals": {k: v.created_at.isoformat() for k, v in ap.items()},
        "status_label": "Cerrada" if step == 7 else ("Esperando tu aprobación" if waiting else
                                                      "En seguimiento" if step == 6 else "En curso"),
        "waiting_approval": waiting, "message": msg,
        "counts": {"sheets": len(sheets), "pending": pending_sheets, "doubtful": doubtful, "unassigned": unassigned},
        "step_dates": s.step_dates or {},
    }


def record_event(db: Session, session_id: int | None, tool: str, status: str, detail: str,
                 sources: list[str] | None = None, latency_ms: int | None = None, via: str = "backend") -> None:
    db.add(m.AgentEvent(session_id=session_id, tool=tool, status=status, detail=detail, sources=sources or [],
                        latency_ms=latency_ms, via=via))


def category_of(score: int | None) -> str:
    return category(score).value
