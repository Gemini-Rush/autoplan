"""Grupos (Aprobación 2): propuesta por reglas, renombrar, mover alumnos."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.db import get_db
from aulaplan_agent.tools.correction import ENTENDIO_MIN
from aulaplan_agent.tools.grouping import propose_groups

router = APIRouter(tags=["grupos"])


def _short(name: str) -> str:
    w = name.split()
    return w[0] + (" " + w[1][0] + "." if len(w) > 1 else "")


def _ensure_placeholders(db: Session, s: m.ClassSession) -> None:
    """Alumnos sin hoja: se registran como «sin datos · no se presentó» (no reciben nota)."""
    a = sv.assessment(db, s, "baseline", create=True)
    have = {sh.student_code for sh in a.sheets if sh.student_code}
    for st in s.classroom.students:
        if st.code not in have:
            a.sheets.append(m.Sheet(assessment_id=a.id, student_code=st.code, assigned_by="manual", status="sin_datos",
                                    missing_reason="ausente", overall_confidence="Sin datos", source="placeholder"))
    db.flush()


def _propose(db: Session, s: m.ClassSession) -> None:
    for g in sv.groups_of(db, s):
        db.delete(g)
    db.flush()
    scores = list(sv.score_assessment(s, sv.assessment(db, s, "baseline")).values())
    skills = [k.code for k in s.skills]
    props = propose_groups(scores, skills, sv.skill_names(s))
    for p in props:
        g = m.Group(session_id=s.id, index=p.index, name=p.name, category=p.category.value, reason_skill=p.reason_skill_id)
        db.add(g)
        db.flush()
        for c in p.members:
            db.add(m.GroupMember(group_id=g.id, session_id=s.id, student_code=c))
    sv.record_event(db, s.id, "create_groups", "ok",
                    f"{len(props)} grupos propuestos por reglas: " + "; ".join(f"{p.name} ({len(p.members)})" for p in props))
    db.flush()


def groups_out(db: Session, s: m.ClassSession) -> dict:
    scores = sv.score_assessment(s, sv.assessment(db, s, "baseline"))
    names = sv.names_map(s)
    gs = sv.groups_of(db, s)
    in_group = {gm.student_code for g in gs for gm in g.members}

    def member(c: str) -> dict:
        sc = scores.get(c)
        return {"code": c, "short_name": _short(names.get(c, c)), "name": names.get(c, c),
                "score": sc.score if sc else None, "category": sc.category.value if sc else "sin_datos"}

    base = sv.assessment(db, s, "baseline")
    sheet_by = {sh.student_code: sh for sh in (base.sheets if base else []) if sh.student_code}
    no_group = []
    for st in s.classroom.students:
        if st.code in in_group:
            continue
        sh = sheet_by.get(st.code)
        reason = (sh.missing_reason if sh and sh.missing_reason else ("ilegible" if sh and sh.status in ("sin_datos", "rejected")
                                                                        else "no_rindio"))
        lab, action = sv.MISSING_REASON[reason]
        no_group.append({**member(st.code), "sheet_id": sh.id if sh else None, "missing_reason": reason,
                         "missing_label": lab, "action": action})
    graded = [x for x in scores.values() if x.score is not None and x.student_code in in_group]
    passed = sum(1 for x in graded if x.score >= ENTENDIO_MIN)
    out = []
    for g in gs:
        ms = [member(gm.student_code) for gm in g.members]
        vals = [x["score"] for x in ms if x["score"] is not None]
        out.append({"id": g.id, "index": g.index, "name": g.name, "category": g.category, "reason_skill": g.reason_skill,
                    "members": ms, "avg": round(sum(vals) / len(vals), 1) if vals else None})
    return {"groups": out, "no_group": no_group, "approved": sv.is_approved(db, s, "groups"),
            "evaluated": len(graded), "passed": passed}


@router.get("/sessions/{sid}/groups")
def get_groups(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if not sv.is_approved(db, s, "reading"):
        raise HTTPException(409, "Los grupos se arman con la lectura aprobada.")
    if not sv.groups_of(db, s):
        _ensure_placeholders(db, s)
        _propose(db, s)
        db.commit()
    return groups_out(db, s)


@router.post("/sessions/{sid}/groups/propose")
def repropose(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if sv.is_approved(db, s, "groups"):
        raise HTTPException(409, "Los grupos ya están aprobados. Deshaz la aprobación para cambiarlos.")
    if not sv.is_approved(db, s, "reading"):
        raise HTTPException(409, "Los grupos se arman con la lectura aprobada.")
    _ensure_placeholders(db, s)
    _propose(db, s)
    _invalidate_plans(db, s)
    db.commit()
    return groups_out(db, s)


class GroupEdit(BaseModel):
    id: int
    name: str
    members: list[str]


class GroupsBody(BaseModel):
    groups: list[GroupEdit]


def _invalidate_plans(db: Session, s: m.ClassSession) -> None:
    for p in db.scalars(select(m.Plan).where(m.Plan.session_id == s.id, m.Plan.valid.is_(True))):
        p.valid = False


@router.put("/sessions/{sid}/groups")
def put_groups(sid: int, body: GroupsBody, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if sv.is_approved(db, s, "groups"):
        raise HTTPException(409, "Los grupos ya están aprobados. Deshaz la aprobación para cambiarlos.")
    existing = {g.id: g for g in sv.groups_of(db, s)}
    if set(existing) != {g.id for g in body.groups}:
        raise HTTPException(422, "Debes enviar todos los grupos de la sesión.")
    if not (2 <= len(body.groups) <= 4) and len(existing) >= 2:
        raise HTTPException(422, "Debe haber de 2 a 4 grupos.")
    codes = [c for g in body.groups for c in g.members]
    if len(codes) != len(set(codes)):
        raise HTTPException(422, "Un alumno no puede estar en dos grupos.")
    valid = {st.code for st in s.classroom.students}
    if not set(codes) <= valid:
        raise HTTPException(422, "Hay códigos que no son de esta aula.")
    scores = sv.score_assessment(s, sv.assessment(db, s, "baseline"))
    ungraded = [c for c in codes if scores[c].score is None]
    if ungraded:
        raise HTTPException(422, f"Sin nota no pueden entrar a un grupo: {', '.join(ungraded)}")
    for ge in body.groups:
        g = existing[ge.id]
        g.name = ge.name.strip() or g.name
        for gm in list(g.members):
            db.delete(gm)
    db.flush()
    for ge in body.groups:
        for c in ge.members:
            db.add(m.GroupMember(group_id=ge.id, session_id=s.id, student_code=c))
    _invalidate_plans(db, s)
    db.commit()
    db.expire_all()
    return groups_out(db, s)
