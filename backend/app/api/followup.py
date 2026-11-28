"""Seguimiento por grupo: subir hojas, revisar lectura y aprobar resultados (antes vs ahora)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.api.sessions import _reading_blockers, session_out
from app.db import get_db
from aulaplan_agent.tools.correction import category

router = APIRouter(tags=["seguimiento"])
GIDX = {"en_deficit": 0, "en_proceso": 1, "entendio": 2}


def _group(db: Session, s: m.ClassSession, gid: int) -> m.Group:
    g = db.get(m.Group, gid)
    if not g or g.session_id != s.id:
        raise HTTPException(404, "Grupo no encontrado")
    return g


def group_results(db: Session, s: m.ClassSession, g: m.Group, groups: list[m.Group]) -> dict:
    base = sv.score_assessment(s, sv.assessment(db, s, "baseline"))
    fa = sv.assessment(db, s, "followup")
    fu = sv.score_assessment(s, fa)
    names = sv.names_map(s)
    by_cat = {gg.category: gg for gg in groups}
    rows = []
    for gm in g.members:
        c = gm.student_code
        a, h = base[c].score, fu[c].score
        cat = category(h)
        if h is None:
            sug = "Pendiente: tomar examen de rezagados"
        else:
            target = by_cat.get(cat.value)
            if target is None or target.id == g.id:
                sug = "Sigue en este grupo"
            else:
                verb = "Pasa" if GIDX.get(cat.value, 0) > GIDX.get(g.category, 0) else "Vuelve"
                sug = f"{verb} al Grupo {target.index + 1} · {target.name}"
        rows.append({"code": c, "name": names.get(c, c), "before": a, "now": h,
                     "delta": (h - a) if (a is not None and h is not None) else None,
                     "category": cat.value, "suggestion": sug})
    pa = [r["before"] for r in rows if r["before"] is not None and r["now"] is not None]
    ph = [r["now"] for r in rows if r["before"] is not None and r["now"] is not None]
    avg = (lambda xs: round(sum(xs) / len(xs), 1) if xs else None)
    return {"rows": rows, "avg_before": avg(pa), "avg_now": avg(ph), "paired": len(pa)}


@router.get("/sessions/{sid}/followup")
def followup(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if not sv.is_approved(db, s, "groups"):
        raise HTTPException(409, "El seguimiento empieza después de aprobar los grupos.")
    ap = sv.active_approvals(db, s)
    groups = sv.groups_of(db, s)
    fa = sv.assessment(db, s, "followup")
    sheets = {sh.student_code: sh for sh in (fa.sheets if fa else []) if sh.student_code}
    out = []
    for g in groups:
        codes = {gm.student_code for gm in g.members}
        n_sheets = sum(1 for c in codes if c in sheets)
        out.append({"id": g.id, "index": g.index, "name": g.name, "category": g.category,
                    "members": len(codes), "sheets": n_sheets,
                    "reading_approved": f"followup_reading:{g.id}" in ap,
                    "results_approved": f"followup_results:{g.id}" in ap,
                    "blockers": _reading_blockers(s, fa, codes) if fa else ["Sube las hojas del seguimiento."],
                    "results": group_results(db, s, g, groups) if f"followup_reading:{g.id}" in ap else None})
    return {"groups": out, "closed": s.closed}


@router.post("/sessions/{sid}/followup/{gid}/approve-high")
def approve_high(sid: int, gid: int, db: Session = Depends(get_db)):
    """Aprueba de una vez los ejercicios con confianza alta del grupo."""
    s = sv.get_session(db, sid)
    g = _group(db, s, gid)
    fa = sv.assessment(db, s, "followup")
    codes = {gm.student_code for gm in g.members}
    n = 0
    for sh in (fa.sheets if fa else []):
        if sh.student_code in codes:
            for r in sh.responses:
                if r.confidence == "Alta" and not r.item_approved:
                    r.item_approved = True
                    n += 1
    db.commit()
    return {"approved_items": n}


@router.post("/sessions/{sid}/followup/{gid}/approve-reading")
def approve_reading(sid: int, gid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    g = _group(db, s, gid)
    fa = sv.assessment(db, s, "followup")
    codes = {gm.student_code for gm in g.members}
    b = _reading_blockers(s, fa, codes) if fa else ["Sube las hojas del seguimiento."]
    missing = [sh for sh in (fa.sheets if fa else []) if sh.student_code in codes and sh.status == "read"
               for r in sh.responses if not r.item_approved]
    if missing:
        b.append(f"Faltan {len(missing)} ejercicios por aprobar.")
    if b:
        raise HTTPException(409, {"message": "Faltan revisiones en este grupo.", "blockers": b})
    sv.approve(db, s, f"followup_reading:{g.id}", g.id)
    db.commit()
    return followup(sid, db)


@router.post("/sessions/{sid}/followup/{gid}/approve-results")
def approve_results(sid: int, gid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    g = _group(db, s, gid)
    if not sv.is_approved(db, s, f"followup_reading:{g.id}"):
        raise HTTPException(409, "Primero aprueba la lectura del seguimiento de este grupo.")
    sv.approve(db, s, f"followup_results:{g.id}", g.id)
    ap = sv.active_approvals(db, s)
    if all(f"followup_results:{gg.id}" in ap for gg in sv.groups_of(db, s)):
        s.closed = True
        s.step_dates = {**(s.step_dates or {}), "6": date.today().isoformat()}
        sv.record_event(db, s.id, "calculate_kpis", "ok", "Ciclo cerrado: KPIs antes y después calculados con código")
    db.commit()
    return followup(sid, db)


@router.post("/sessions/{sid}/new-cycle")
def new_cycle(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    ns = m.ClassSession(classroom_id=s.classroom_id, topic=f"{s.topic} (nuevo ciclo)", exam_date=date.today(),
                        exact_fractions=s.exact_fractions)
    db.add(ns)
    db.flush()
    for k in s.skills:
        db.add(m.Skill(session_id=ns.id, code=k.code, name=k.name, order=k.order))
    db.commit()
    return session_out(db, ns)
