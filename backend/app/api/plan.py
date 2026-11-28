"""Plan de tiempo (OR-Tools) y turno del agente con function calling."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.agent_client import get_agent
from app.db import get_db
from aulaplan_agent import gemini
from aulaplan_agent.schemas import Chunk, ScheduleGroupInput, ScheduleRequest

router = APIRouter(tags=["plan"])

AUTONOMOUS = {
    "en_deficit": "ejemplos resueltos y ficha de refuerzo con apoyo de audio.",
    "en_proceso": "ficha de práctica guiada del error más frecuente.",
    "entendio": "retos de problemas en parejas.",
}


class PlanBody(BaseModel):
    class_date: date | None = None
    label: str = "Clase de refuerzo 1"
    duration_minutes: int = Field(90, ge=5, le=240)
    min_minutes: int = Field(15, ge=0, le=120)
    closing_minutes: int = Field(10, ge=0, le=60)
    priority_mode: str = "need"


def build_request(db: Session, s: m.ClassSession, body: PlanBody) -> ScheduleRequest:
    if not sv.is_approved(db, s, "groups"):
        raise HTTPException(409, "Aprueba los grupos antes de planificar.")
    scores = sv.score_assessment(s, sv.assessment(db, s, "baseline"))
    groups = []
    for g in sv.groups_of(db, s):
        vals = [scores[gm.student_code].score for gm in g.members if scores[gm.student_code].score is not None]
        avg = sum(vals) / len(vals) if vals else 20
        groups.append(ScheduleGroupInput(group_id=g.id, name=g.name, size=len(vals), gap=round(max(0.0, 20 - avg), 2),
                                         min_minutes=body.min_minutes))
    return ScheduleRequest(duration_minutes=body.duration_minutes, closing_minutes=body.closing_minutes,
                           priority_mode="even" if body.priority_mode == "even" else "need", groups=groups)


def plan_out(db: Session, s: m.ClassSession, p: m.Plan) -> dict:
    gmap = {g.id: g for g in sv.groups_of(db, s)}
    res = p.result
    for gr in res.get("groups", []):
        g = gmap.get(gr["group_id"])
        gr["name"] = g.name if g else "Grupo eliminado"
        gr["index"] = g.index if g else None
        gr["category"] = g.category if g else None
        gr["autonomous_activity"] = AUTONOMOUS.get(g.category if g else "", "")
    return {"id": p.id, "label": p.label, "class_date": p.class_date.isoformat() if p.class_date else None,
            "status": p.status, "valid": p.valid, "request": p.request, "result": res,
            "created_at": p.created_at.isoformat(timespec="seconds")}


def _save(db: Session, s: m.ClassSession, body: PlanBody, req: ScheduleRequest, res) -> m.Plan:
    feasible = res.status in ("OPTIMAL", "FEASIBLE")
    if feasible:  # un intento inviable no borra el último plan válido
        for old in db.scalars(select(m.Plan).where(m.Plan.session_id == s.id, m.Plan.label == body.label,
                                                    m.Plan.valid.is_(True))):
            old.valid = False
    p = m.Plan(session_id=s.id, class_date=body.class_date, label=body.label, request=req.model_dump(),
               result=res.model_dump(), status=res.status, valid=feasible)
    db.add(p)
    if p.valid:
        s.step_dates = {**(s.step_dates or {}), "4": date.today().isoformat()}
    db.flush()
    return p


@router.post("/sessions/{sid}/plans")
def create_plan(sid: int, body: PlanBody, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    req = build_request(db, s, body)
    res = get_agent().optimize_schedule(req)
    st = {"OPTIMAL": "optimal", "FEASIBLE": "feasible", "INFEASIBLE": "infeasible"}.get(res.status, "error")
    sv.record_event(db, sid, "optimize_schedule", st,
                    (f"{req.duration_minutes} min, {len(req.groups)} grupos" if st in ("optimal", "feasible")
                     else res.conflict or res.status), latency_ms=int((res.wall_time_s or 0) * 1000))
    if res.checks:
        ok = sum(c.ok for c in res.checks)
        sv.record_event(db, sid, "validate_schedule", "ok" if ok == len(res.checks) else "error",
                        f"{ok} de {len(res.checks)} restricciones verificadas")
    p = _save(db, s, body, req, res)
    db.commit()
    return plan_out(db, s, p)


@router.get("/sessions/{sid}/plans")
def list_plans(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    plans = db.scalars(select(m.Plan).where(m.Plan.session_id == sid).order_by(m.Plan.id.desc())).all()
    return {"plans": [plan_out(db, s, p) for p in plans], "timeline": timeline(db, s)}


def timeline(db: Session, s: m.ClassSession) -> list[dict]:
    ap = sv.active_approvals(db, s)
    out = [{"date": s.exam_date.isoformat() if s.exam_date else None, "title": "Examen diagnóstico",
            "tag": "Aplicado", "state": "done"}]
    if "groups" in ap:
        out.append({"date": ap["groups"].created_at.date().isoformat(), "title": "Lectura y grupos aprobados",
                    "tag": "Listo", "state": "done"})
    valid = db.scalars(select(m.Plan).where(m.Plan.session_id == s.id, m.Plan.valid.is_(True))
                       .order_by(m.Plan.class_date)).all()
    for p in valid:
        out.append({"date": p.class_date.isoformat() if p.class_date else None,
                    "title": f"{p.label} · {p.request.get('duration_minutes')} min", "tag": "Planificada", "state": "done"})
    out.append({"date": None, "title": "Examen de seguimiento", "tag": "Paso 6",
                "state": "done" if s.closed else "next"})
    return out


class AgentBody(PlanBody):
    message: str


@router.post("/sessions/{sid}/agent/plan")
def agent_plan(sid: int, body: AgentBody, db: Session = Depends(get_db)):
    """El agente decide cuándo llamar a optimize_schedule (function calling real con Gemini)."""
    s = sv.get_session(db, sid)
    base = build_request(db, s, body)
    if not gemini.is_configured():
        sv.record_event(db, sid, "Agente", "error", "Gemini no está configurado: el agente no corrió.")
        db.commit()
        raise HTTPException(503, "Gemini no está configurado: agrega GEMINI_API_KEY para usar el agente.")
    chunks = [Chunk(chunk_id=c.chunk_id, document=c.document, page=c.page, text=c.text)
              for c in db.scalars(select(m.Chunk).join(m.Upload).where(m.Upload.session_id == sid))]
    try:
        turn = get_agent().planning_turn(base, body.message, chunks)
    except Exception as e:
        sv.record_event(db, sid, "Agente", "error", f"El agente falló: {e}")
        db.commit()
        raise HTTPException(502, f"El agente falló: {e}") from e
    for ev in turn.events:
        sv.record_event(db, sid, ev.tool, ev.status, ev.detail, ev.sources, ev.latency_ms, ev.via)
    plan = None
    if turn.schedule and turn.request:
        body.duration_minutes = turn.request.duration_minutes
        plan = plan_out(db, s, _save(db, s, body, turn.request, turn.schedule))
    db.commit()
    return {"message": turn.message, "needs_authorization": turn.needs_authorization, "plan": plan}
