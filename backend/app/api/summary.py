"""Resumen: «¿Qué pasó?». Todo se calcula con código sobre resultados aprobados."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.db import get_db
from aulaplan_agent.schemas import Category, StudentScore
from aulaplan_agent.tools import analytics
from aulaplan_agent.tools.correction import ENTENDIO_MIN, SKILL_MASTERY_PCT, THRESHOLD_VERSION

router = APIRouter(tags=["resumen"])
SUPPRESS_UNDER = 5


def _scores(db: Session, s: m.ClassSession) -> tuple[dict[str, StudentScore], dict[str, StudentScore] | None]:
    if not sv.is_approved(db, s, "reading"):
        return {}, None
    base = sv.score_assessment(s, sv.assessment(db, s, "baseline"))
    fa = sv.assessment(db, s, "followup")
    ap = sv.active_approvals(db, s)
    fu = None
    if fa and any(k.startswith("followup_reading:") for k in ap):
        fu_all = sv.score_assessment(s, fa)
        ok_groups = {int(k.split(":")[1]) for k in ap if k.startswith("followup_reading:")}
        allowed = {gm.student_code for g in sv.groups_of(db, s) if g.id in ok_groups for gm in g.members}
        fu = {c: (v if c in allowed else StudentScore(student_code=c, score=None, category=Category.sin_datos))
              for c, v in fu_all.items()}
    return base, fu


def _error_stats(db: Session, s: m.ClassSession) -> dict[str, tuple[str, int, int]]:
    """Por habilidad: (error más frecuente, alumnos con ese error, evaluados) en el primer examen."""
    a = sv.assessment(db, s, "baseline")
    if not a:
        return {}
    qskill = {q.number: q.skill_code for q in a.questions}
    per: dict[str, Counter] = {}
    evaluated = 0
    for sh in a.sheets:
        if sh.status != "read":
            continue
        evaluated += 1
        seen: dict[str, set[str]] = {}
        for r in sh.responses:
            e = r.final_error
            if e and e not in ("ok",):
                seen.setdefault(qskill.get(r.question_number, "?"), set()).add(e)
        for sk, errs in seen.items():
            per.setdefault(sk, Counter()).update(errs)
    out = {}
    for sk, c in per.items():
        code, n = c.most_common(1)[0]
        out[sk] = (sv.ERROR_TAXONOMY.get(code, code), n, evaluated)
    return out


def _latest_plan(db: Session, s: m.ClassSession) -> m.Plan | None:
    return db.scalar(select(m.Plan).where(m.Plan.session_id == s.id, m.Plan.valid.is_(True)).order_by(m.Plan.id.desc()))


@router.get("/sessions/{sid}/summary")
def summary(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    registered = len(s.classroom.students)
    base, fu = _scores(db, s)
    if not base:
        return {"session_id": s.id, "ready": False, "message": "El resumen aparece cuando apruebes la lectura.",
                "registered": registered, "threshold": ENTENDIO_MIN, "threshold_version": THRESHOLD_VERSION}
    b = {c: v.score for c, v in base.items()}
    f = {c: v.score for c, v in fu.items()} if fu else None
    plan = _latest_plan(db, s)
    gmc = None
    if plan and plan.result.get("groups"):
        mn = min((g["min_minutes"] for g in plan.request["groups"]), default=0)
        gs = plan.result["groups"]
        gmc = (sum(1 for g in gs if g["teacher_minutes"] >= mn), len(gs))
    errs = _error_stats(db, s)
    top = max(errs.items(), key=lambda kv: kv[1][1], default=None)
    a = sv.assessment(db, s, "baseline")
    read = [sh for sh in a.sheets if sh.status == "read"]
    corrected = sum(1 for sh in read if any(r.teacher_changed for r in sh.responses))
    kpis = analytics.classroom_kpis(registered, b, f, groups_min_covered=gmc,
                                    teacher_corrections=(corrected, len(read)),
                                    top_error=(f"{top[1][0]} · en {sv.skill_names(s).get(top[0], top[0])}, primer examen",
                                               top[1][1], top[1][2]) if top else None)
    cur = f if f else b
    paired = [(base[c], fu[c]) for c in base if fu and base[c].score is not None and fu[c].score is not None]
    skills = [k.code for k in s.skills]
    srows = analytics.skill_table(paired, skills) if paired else [
        {"skill_id": k, "evaluated": sum(1 for v in base.values() if v.score is not None),
         "mastery_before": sum(1 for v in base.values() if v.score is not None and v.skill_pct.get(k, 0) >= SKILL_MASTERY_PCT),
         "mastery_now": None, "pct_before": None, "pct_now": None, "gain_pp": None, "need_now": None} for k in skills]
    names = sv.skill_names(s)
    for r in srows:
        r["name"] = names.get(r["skill_id"], r["skill_id"])
        e = errs.get(r["skill_id"])
        r["top_error"] = e[0] if e else None
        r["top_error_n"] = e[1] if e else 0
        r["top_error_den"] = e[2] if e else 0
        if r["pct_before"] is None and r["evaluated"]:
            r["pct_before"] = analytics.pct(r["mastery_before"], r["evaluated"])
    return {
        "session_id": s.id, "ready": True, "topic": s.topic, "classroom": s.classroom.name,
        "registered": registered, "threshold": ENTENDIO_MIN, "threshold_version": THRESHOLD_VERSION,
        "has_followup": f is not None, "paired": len(paired),
        "kpis": [k.as_dict() for k in kpis],
        "distribution": analytics.distribution(cur),
        "students": sv.student_rows(db, s, base, fu),
        "skills": srows,
        "groups": [{"id": g.id, "index": g.index, "name": g.name} for g in sv.groups_of(db, s)],
        "skill_names": names,
    }


def _course_row(db: Session, c: m.Classroom) -> dict | None:
    for s in c.sessions:
        base, fu = _scores(db, s)
        if not base:
            continue
        ev = [x for x in base.values() if x.score is not None]
        row = {"classroom": f"{c.name} · {c.course}", "topic": s.topic, "registered": len(c.students),
               "evaluated": len(ev), "session_id": s.id}
        if fu:
            par = [k for k in base if base[k].score is not None and fu[k].score is not None]
            below = [k for k in par if base[k].score < ENTENDIO_MIN]
            row.update(paired=len(par), mastery_before=sum(1 for k in par if base[k].score >= ENTENDIO_MIN),
                       mastery_now=sum(1 for k in par if fu[k].score >= ENTENDIO_MIN), below=len(below),
                       overcome=sum(1 for k in below if fu[k].score >= ENTENDIO_MIN))
        else:
            row.update(paired=0, mastery_before=sum(1 for x in ev if x.score >= ENTENDIO_MIN), mastery_now=None,
                       below=0, overcome=None)
        return row
    return None


@router.get("/summary/courses")
def courses(db: Session = Depends(get_db)):
    rows = [r for c in db.scalars(select(m.Classroom).order_by(m.Classroom.id)) if (r := _course_row(db, c))]
    return {"rows": rows, "total": analytics.aggregate_classrooms(rows) if rows else None}


@router.get("/sessions/{sid}/export.csv")
def export_csv(sid: int, db: Session = Depends(get_db)):
    """CSV agregado para Gemini Enterprise: sin nombres, fotos ni registros individuales."""
    s = sv.get_session(db, sid)
    base, fu = _scores(db, s)
    if not base:
        raise HTTPException(409, "Aprueba la lectura antes de exportar.")
    plan = _latest_plan(db, s)
    planned = plan.request.get("duration_minutes") if plan else ""
    period = (s.exam_date or date.today()).strftime("%Y-%m")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["period", "classroom_code", "skill_id", "evaluated_n", "mastery_n", "paired_n", "baseline_mastery_n",
                "followup_mastery_n", "planned_minutes", "threshold_version"])
    for k in s.skills:
        ev = [v for v in base.values() if v.score is not None]
        mastery = sum(1 for v in ev if v.skill_pct.get(k.code, 0) >= SKILL_MASTERY_PCT)
        par = [c for c in base if fu and base[c].score is not None and fu[c].score is not None]
        bm = sum(1 for c in par if base[c].skill_pct.get(k.code, 0) >= SKILL_MASTERY_PCT)
        fm = sum(1 for c in par if fu[c].skill_pct.get(k.code, 0) >= SKILL_MASTERY_PCT) if fu else ""

        def sup(n, den):
            return n if den >= SUPPRESS_UNDER else f"<{SUPPRESS_UNDER}"
        w.writerow([period, s.classroom.code, k.code, len(ev), sup(mastery, len(ev)), len(par), sup(bm, len(par)) if par else "",
                    sup(fm, len(par)) if par and fu else "", planned, THRESHOLD_VERSION])
    sv.record_event(db, sid, "Exportar informe", "ok", "CSV agregado por habilidad, sin nombres ni registros individuales")
    db.commit()
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="aulaplan_kpis_{s.classroom.code}.csv"'})
