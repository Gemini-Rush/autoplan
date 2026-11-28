"""Mis aulas: aulas, alumnos por código y sesiones con el estado de su ciclo."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.api.sessions import session_out
from app.db import get_db
from aulaplan_agent import gemini

router = APIRouter(tags=["aulas"])


@router.get("/health")
def health():
    try:
        import ortools  # noqa: F401
        ort = True
    except ImportError:
        ort = False
    from app.config import settings
    return {"ok": True, "gemini_configured": gemini.is_configured(), "gemini_model": gemini.model_name(),
            "agent_mode": settings.agent_mode, "ortools": ort}


def classroom_out(db: Session, c: m.Classroom) -> dict:
    sessions = []
    for s in c.sessions:
        st = sv.session_state(db, s)
        sessions.append({"id": s.id, "topic": s.topic, "exam_date": s.exam_date.isoformat() if s.exam_date else None,
                         "state": st})
    return {"id": c.id, "code": c.code, "name": c.name, "course": c.course, "shift": c.shift,
            "students": len(c.students), "sessions": sessions}


@router.get("/classrooms")
def list_classrooms(db: Session = Depends(get_db)):
    return [classroom_out(db, c) for c in db.scalars(select(m.Classroom).order_by(m.Classroom.id))]


class StudentIn(BaseModel):
    code: str
    name: str


class ClassroomIn(BaseModel):
    code: str
    name: str
    course: str
    shift: str = "Mañana"
    students: list[StudentIn] = Field(default_factory=list)


@router.post("/classrooms")
def create_classroom(body: ClassroomIn, db: Session = Depends(get_db)):
    if db.scalar(select(m.Classroom).where(m.Classroom.code == body.code)):
        raise HTTPException(409, "Ya existe un aula con ese código")
    c = m.Classroom(code=body.code, name=body.name, course=body.course, shift=body.shift)
    db.add(c)
    db.flush()
    for st in body.students:
        s = m.Student(classroom_id=c.id, code=st.code.upper())
        s.identity = m.StudentIdentity(name=st.name)
        db.add(s)
    db.commit()
    db.refresh(c)
    return classroom_out(db, c)


@router.get("/classrooms/{cid}/students")
def students(cid: int, db: Session = Depends(get_db)):
    c = db.get(m.Classroom, cid)
    if not c:
        raise HTTPException(404, "Aula no encontrada")
    return [{"code": s.code, "name": s.identity.name if s.identity else s.code} for s in c.students]


class SkillIn(BaseModel):
    code: str
    name: str


class SessionIn(BaseModel):
    topic: str
    exam_date: date | None = None
    skills: list[SkillIn] = Field(default_factory=list)


@router.post("/classrooms/{cid}/sessions")
def create_session(cid: int, body: SessionIn, db: Session = Depends(get_db)):
    c = db.get(m.Classroom, cid)
    if not c:
        raise HTTPException(404, "Aula no encontrada")
    s = m.ClassSession(classroom_id=cid, topic=body.topic, exam_date=body.exam_date or date.today())
    db.add(s)
    db.flush()
    for i, k in enumerate(body.skills):
        db.add(m.Skill(session_id=s.id, code=k.code, name=k.name, order=i))
    db.commit()
    db.refresh(s)
    return session_out(db, s)
