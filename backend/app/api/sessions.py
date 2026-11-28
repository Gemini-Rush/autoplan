"""Sesión, subida de archivos, lectura (Aprobación 1), aprobaciones, eventos y diagnóstico."""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.agent_client import get_agent
from app.config import settings
from app.db import get_db
from app.preprocess import pdf_extract, quality
from aulaplan_agent import gemini
from aulaplan_agent.tools.retrieval import chunk_pages

router = APIRouter(tags=["sesiones"])
CONF_ORDER = {"Sin datos": 0, "Baja": 1, "Media": 2, "Alta": 3, None: 4}


def session_out(db: Session, s: m.ClassSession) -> dict:
    base = sv.assessment(db, s, "baseline")
    uploads = db.scalars(select(m.Upload).where(m.Upload.session_id == s.id).order_by(m.Upload.id)).all()
    return {
        "id": s.id, "topic": s.topic, "exam_date": s.exam_date.isoformat() if s.exam_date else None,
        "classroom": {"id": s.classroom.id, "name": s.classroom.name, "course": s.classroom.course,
                      "students": len(s.classroom.students), "shift": s.classroom.shift},
        "state": sv.session_state(db, s),
        "skills": [{"code": k.code, "name": k.name} for k in s.skills],
        "questions": [{"number": q.number, "prompt": q.prompt, "answer": q.answer, "skill_code": q.skill_code,
                       "weight": q.weight} for q in (base.questions if base else [])],
        "uploads": [{"id": u.id, "kind": u.kind, "filename": u.filename, "pages": u.pages, "group_id": u.group_id}
                    for u in uploads],
        "exact_fractions": s.exact_fractions,
        "skipped_reinforcement": s.skipped_reinforcement,
        "gemini_configured": gemini.is_configured(),
    }


@router.get("/sessions/{sid}")
def get_session(sid: int, db: Session = Depends(get_db)):
    return session_out(db, sv.get_session(db, sid))


class SessionPatch(BaseModel):
    topic: str | None = None
    exam_date: date | None = None


@router.patch("/sessions/{sid}")
def patch_session(sid: int, body: SessionPatch, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if body.topic is not None:
        s.topic = body.topic
    if body.exam_date is not None:
        s.exam_date = body.exam_date
    db.commit()
    return session_out(db, s)


class KeyQuestion(BaseModel):
    number: int
    prompt: str = ""
    answer: str
    skill_code: str
    weight: float = 1.0
    needs_teacher: bool = False


class KeyBody(BaseModel):
    questions: list[KeyQuestion]


@router.put("/sessions/{sid}/key")
def put_key(sid: int, body: KeyBody, db: Session = Depends(get_db)):
    """Clave de respuestas aprobada (pregunta → habilidad, peso y respuesta)."""
    s = sv.get_session(db, sid)
    if sv.is_approved(db, s, "reading"):
        raise HTTPException(409, "La lectura ya está aprobada. Deshaz la aprobación para cambiar la clave.")
    codes = {k.code for k in s.skills}
    bad = [q.number for q in body.questions if q.skill_code not in codes]
    if bad:
        raise HTTPException(422, f"Preguntas con habilidad desconocida: {bad}")
    nums = [q.number for q in body.questions]
    if len(nums) != len(set(nums)):
        raise HTTPException(422, "La clave tiene preguntas repetidas.")
    a = sv.assessment(db, s, "baseline", create=True)
    for q in list(a.questions):
        db.delete(q)
    db.flush()
    for q in body.questions:
        db.add(m.Question(assessment_id=a.id, **q.model_dump()))
    db.commit()
    return session_out(db, s)


# ---------------- Subida ----------------

def _store(sid: int, sub: str, name: str, data: bytes) -> Path:
    d = settings.storage_dir / sub / str(sid)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{uuid.uuid4().hex[:8]}_{Path(name).name}"
    p.write_bytes(data)
    return p


def _sheet_from_image(db: Session, s: m.ClassSession, a: m.Assessment, up: m.Upload, page: int | None,
                      img_bytes: bytes | None, valid_codes: set[str]) -> m.Sheet:
    sh = m.Sheet(assessment_id=a.id, upload_id=up.id, page=page, status="pending")
    db.add(sh)
    db.flush()
    if img_bytes is None:
        sh.status, sh.overall_confidence = "rejected", "Sin datos"
        sh.quality = {"ok": False, "reasons": ["La página no tiene imagen escaneada."]}
        return sh
    img = quality.decode(img_bytes)
    if img is None:
        sh.status, sh.overall_confidence = "rejected", "Sin datos"
        sh.quality = {"ok": False, "reasons": ["No se pudo abrir la imagen."]}
        return sh
    q = quality.check_quality(img)
    sh.quality = q.as_dict()
    code = quality.read_qr(img)
    if code:
        code = code.split("|")[0].strip().upper()
        if code in valid_codes:
            sh.student_code, sh.assigned_by = code, "qr"
    if not q.ok:
        sh.status, sh.overall_confidence = "rejected", "Sin datos"
        return sh
    proc = _store(s.id, "processed", f"sheet_{sh.id}.jpg", quality.prepare_for_gemini(img))
    sh.image_path = str(proc)
    return sh


@router.post("/sessions/{sid}/uploads")
async def upload(sid: int, kind: str = Form(...), files: list[UploadFile] = File(...),
                 group_id: int | None = Form(None), db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if kind not in ("exam", "key", "session_pdf", "followup"):
        raise HTTPException(422, "Tipo de archivo desconocido")
    if kind == "exam" and sv.is_approved(db, s, "reading"):
        raise HTTPException(409, "La lectura ya está aprobada. Deshaz la aprobación para subir más hojas.")
    valid_codes = {st.code for st in s.classroom.students}
    created = []
    for f in files:
        data = await f.read()
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"{f.filename} supera {settings.max_upload_mb} MB")
        is_pdf = (f.filename or "").lower().endswith(".pdf") or f.content_type == "application/pdf"
        path = _store(sid, "uploads", f.filename or "archivo", data)
        pages = pdf_extract.page_count(data) if is_pdf else 1
        up = m.Upload(session_id=sid, kind=kind, filename=f.filename or "archivo", path=str(path), pages=pages,
                      group_id=group_id)
        db.add(up)
        db.flush()
        info: dict = {"upload_id": up.id, "filename": up.filename, "pages": pages}
        if kind in ("exam", "followup"):
            a = sv.assessment(db, s, "baseline" if kind == "exam" else "followup", create=True)
            imgs = pdf_extract.page_images(data) if is_pdf else [data]
            sheets = [_sheet_from_image(db, s, a, up, i + 1 if is_pdf else None, im, valid_codes)
                      for i, im in enumerate(imgs)]
            info["sheets"] = len(sheets)
            info["assigned_by_qr"] = sum(1 for x in sheets if x.student_code)
            info["rejected"] = sum(1 for x in sheets if x.status == "rejected")
            sv.record_event(db, sid, "OpenCV", "ok",
                            f"{len(sheets)} hojas: {info['rejected']} rechazadas por calidad, "
                            f"{info['assigned_by_qr']} asignadas por QR")
        elif kind == "session_pdf":
            if not is_pdf:
                raise HTTPException(422, "Los materiales de la sesión deben ser PDF")
            chunks = chunk_pages(up.filename, pdf_extract.page_texts(data))
            for c in chunks:
                db.add(m.Chunk(upload_id=up.id, chunk_id=c.chunk_id, document=c.document, page=c.page, text=c.text))
            info["chunks"] = len(chunks)
            sv.record_event(db, sid, "Extracción de PDF", "ok" if chunks else "error",
                            f"{up.filename}: {len(chunks)} fragmentos con página" if chunks
                            else f"{up.filename}: no tiene texto extraíble (¿es un escaneo?)")
        created.append(info)
    db.commit()
    return {"uploads": created, "session": session_out(db, s)}


# ---------------- Hojas y lectura ----------------

def sheet_out(sh: m.Sheet, names: dict[str, str], upload_names: dict[int, str]) -> dict:
    return {
        "id": sh.id, "student_code": sh.student_code, "student_name": names.get(sh.student_code or "", None),
        "assigned_by": sh.assigned_by, "status": sh.status, "missing_reason": sh.missing_reason,
        "confidence": sh.overall_confidence or ("Sin datos" if sh.status in ("sin_datos", "rejected") else None),
        "quality": sh.quality, "page": sh.page, "upload": upload_names.get(sh.upload_id or 0),
        "has_image": bool(sh.image_path), "source": sh.source,
        "responses": [{"question_number": r.question_number, "observed_answer": r.observed_answer,
                       "observed_procedure": r.observed_procedure, "evidence_status": r.evidence_status,
                       "confidence": r.confidence, "procedure_type": r.procedure_type,
                       "teacher_answer": r.teacher_answer, "teacher_procedure_type": r.teacher_procedure_type,
                       "final_answer": r.final_answer, "item_approved": r.item_approved} for r in sh.responses],
    }


@router.get("/sessions/{sid}/sheets")
def list_sheets(sid: int, assessment: str = "baseline", group_id: int | None = None, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    a = sv.assessment(db, s, assessment)
    names = sv.names_map(s)
    ups = {u.id: u.filename for u in db.scalars(select(m.Upload).where(m.Upload.session_id == sid))}
    sheets = list(a.sheets) if a else []
    if group_id is not None:
        members = {gm.student_code for gm in db.scalars(select(m.GroupMember).where(m.GroupMember.group_id == group_id))}
        sheets = [x for x in sheets if x.student_code in members]
    sheets.sort(key=lambda x: (CONF_ORDER.get(x.overall_confidence if x.status != "sin_datos" else "Sin datos", 4),
                               x.student_code or ""))
    return {"sheets": [sheet_out(x, names, ups) for x in sheets], "error_types": sv.ERROR_TAXONOMY,
            "missing_reasons": {k: v[0] for k, v in sv.MISSING_REASON.items()}}


class SheetPatch(BaseModel):
    student_code: str | None = None
    sin_datos: bool | None = None
    missing_reason: str | None = None


def _sheet(db: Session, sheet_id: int) -> tuple[m.Sheet, m.ClassSession]:
    sh = db.get(m.Sheet, sheet_id)
    if not sh:
        raise HTTPException(404, "Hoja no encontrada")
    return sh, sv.get_session(db, sh.assessment.session_id)


def _guard_reading(db: Session, s: m.ClassSession, sh: m.Sheet) -> None:
    kind = sh.assessment.kind
    if kind == "baseline" and sv.is_approved(db, s, "reading"):
        raise HTTPException(409, "La lectura ya está aprobada. Deshaz la aprobación para cambiarla.")


@router.patch("/sheets/{sheet_id}")
def patch_sheet(sheet_id: int, body: SheetPatch, db: Session = Depends(get_db)):
    sh, s = _sheet(db, sheet_id)
    if body.student_code is not None or body.sin_datos is not None:
        _guard_reading(db, s, sh)  # el motivo de «sin nota» se puede cambiar siempre
    if body.student_code is not None:
        if body.student_code not in {st.code for st in s.classroom.students}:
            raise HTTPException(422, "Ese código no es de esta aula")
        other = next((x for x in sh.assessment.sheets if x.student_code == body.student_code and x.id != sh.id), None)
        if other:
            other.student_code = None
        sh.student_code, sh.assigned_by = body.student_code, "manual"
    if body.sin_datos is not None:
        sh.status = "sin_datos" if body.sin_datos else ("read" if sh.responses else "pending")
        if body.sin_datos and not sh.missing_reason:
            sh.missing_reason = "ilegible"
    if body.missing_reason is not None:
        if body.missing_reason not in sv.MISSING_REASON:
            raise HTTPException(422, "Motivo desconocido")
        sh.missing_reason = body.missing_reason
    db.commit()
    ups = {u.id: u.filename for u in db.scalars(select(m.Upload).where(m.Upload.session_id == s.id))}
    return sheet_out(sh, sv.names_map(s), ups)


@router.get("/sheets/{sheet_id}/image")
def sheet_image(sheet_id: int, db: Session = Depends(get_db)):
    sh, _ = _sheet(db, sheet_id)
    if not sh.image_path or not Path(sh.image_path).exists():
        raise HTTPException(404, "Esta hoja no tiene imagen (dataset de demo o hoja rechazada)")
    return FileResponse(sh.image_path, media_type="image/jpeg")


class ResponseEdit(BaseModel):
    question_number: int
    answer: str | None = None
    procedure_type: str | None = None
    item_approved: bool | None = None


@router.put("/sheets/{sheet_id}/responses")
def edit_responses(sheet_id: int, body: list[ResponseEdit], db: Session = Depends(get_db)):
    sh, s = _sheet(db, sheet_id)
    _guard_reading(db, s, sh)
    by_n = {r.question_number: r for r in sh.responses}
    for e in body:
        r = by_n.get(e.question_number)
        if r is None:
            r = m.Response(sheet_id=sh.id, question_number=e.question_number, evidence_status="insufficient",
                           confidence="Sin datos")
            db.add(r)
            sh.responses.append(r)
        if e.answer is not None:
            r.teacher_answer = e.answer.strip() or None
        if e.procedure_type is not None:
            if e.procedure_type and e.procedure_type not in sv.ERROR_TAXONOMY:
                raise HTTPException(422, "Tipo de procedimiento desconocido")
            r.teacher_procedure_type = e.procedure_type or None
        if e.item_approved is not None:
            r.item_approved = e.item_approved
    if sh.status == "pending" and sh.responses:
        sh.status = "read"
    db.commit()
    ups = {u.id: u.filename for u in db.scalars(select(m.Upload).where(m.Upload.session_id == s.id))}
    return sheet_out(sh, sv.names_map(s), ups)


class ReadBody(BaseModel):
    assessment: str = "baseline"


@router.post("/sessions/{sid}/read")
def read_sheets(sid: int, body: ReadBody, db: Session = Depends(get_db)):
    """Lee con Gemini visión las hojas pendientes (ya preparadas por OpenCV)."""
    s = sv.get_session(db, sid)
    a = sv.assessment(db, s, body.assessment)
    if not a or not a.questions:
        raise HTTPException(409, "Falta la clave de respuestas (preguntas) para leer las hojas.")
    pending = [x for x in a.sheets if x.status == "pending" and x.image_path]
    if not pending:
        return {"read": 0, "errors": [], "message": "No hay hojas pendientes de lectura."}
    if not gemini.is_configured():
        sv.record_event(db, sid, "read_exam", "error", "Gemini no está configurado (falta GEMINI_API_KEY).")
        db.commit()
        raise HTTPException(503, "Gemini no está configurado: agrega GEMINI_API_KEY en backend/.env")
    agent = get_agent()
    questions = [{"number": q.number, "prompt": q.prompt} for q in a.questions]
    valid_codes = {st.code for st in s.classroom.students}
    ok, errors, low = 0, [], 0
    for sh in pending:
        try:
            reading, ms = agent.read_exam(Path(sh.image_path).read_bytes(), questions)
        except (gemini.GeminiUnavailable, gemini.GeminiInvalidOutput, RuntimeError) as e:
            errors.append({"sheet_id": sh.id, "error": str(e)})
            sv.record_event(db, sid, "read_exam", "error", str(e))
            continue
        for r in list(sh.responses):
            db.delete(r)
        for r in reading.responses:
            db.add(m.Response(sheet_id=sh.id, question_number=r.question_number, observed_answer=r.observed_answer,
                              observed_procedure=r.observed_procedure, evidence_status=r.evidence_status.value,
                              confidence=r.confidence.value))
        if not sh.student_code and reading.student_code and reading.student_code.upper() in valid_codes:
            sh.student_code, sh.assigned_by = reading.student_code.upper(), "qr"
        sh.overall_confidence = reading.overall_confidence.value
        sh.status, sh.source = "read", "gemini"
        low += reading.overall_confidence.value in ("Baja", "Sin datos")
        ok += 1
        sv.record_event(db, sid, "read_exam", "ok", f"Hoja {sh.id} leída · confianza {reading.overall_confidence.value}",
                        latency_ms=ms)
    db.commit()
    return {"read": ok, "low_confidence": low, "errors": errors}


# ---------------- Aprobaciones ----------------

def _reading_blockers(s: m.ClassSession, a: m.Assessment | None, codes: set[str] | None = None) -> list[str]:
    if a is None or not a.sheets:
        return ["No hay hojas subidas."]
    out = []
    for sh in a.sheets:
        if codes is not None and sh.student_code not in codes:
            continue
        if sh.status == "pending":
            out.append(f"Hoja {sh.id}: falta leerla.")
        elif sh.status == "rejected" and sh.student_code:
            out.append(f"{sh.student_code}: hoja rechazada por calidad; sube otra foto o márcala «Sin datos».")
        elif sh.status == "read":
            if not sh.student_code:
                out.append(f"Hoja {sh.id}: no tiene alumno asignado.")
            for r in sh.responses:
                if r.evidence_status in ("illegible", "insufficient") and r.teacher_answer is None:
                    out.append(f"{sh.student_code or 'Hoja ' + str(sh.id)} · pregunta {r.question_number}: "
                               "ilegible; corrígela o marca la hoja «Sin datos».")
    return out


@router.post("/sessions/{sid}/approvals/{kind}")
def approve(sid: int, kind: str, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if kind == "reading":
        a = sv.assessment(db, s, "baseline")
        if not a or not a.questions:
            raise HTTPException(409, {"message": "Falta la clave de respuestas.", "blockers": []})
        b = _reading_blockers(s, a)
        if b:
            raise HTTPException(409, {"message": "Hay datos inválidos o pendientes.", "blockers": b})
    elif kind == "groups":
        if not sv.is_approved(db, s, "reading"):
            raise HTTPException(409, {"message": "Primero aprueba la lectura.", "blockers": []})
        if len(sv.groups_of(db, s)) < 1:
            raise HTTPException(409, {"message": "No hay grupos propuestos.", "blockers": []})
    else:
        raise HTTPException(422, "Usa el endpoint del material o del seguimiento para esa aprobación.")
    sv.approve(db, s, kind)
    db.commit()
    return session_out(db, s)


@router.delete("/sessions/{sid}/approvals/{kind}")
def undo_approval(sid: int, kind: str, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if kind not in sv.active_approvals(db, s):
        raise HTTPException(404, "Esa aprobación no está activa")
    undone = sv.undo(db, s, kind)
    if kind == "material":
        for mt in db.scalars(select(m.Material).where(m.Material.session_id == sid, m.Material.status == "approved")):
            mt.status = "draft"
    db.commit()
    return {"undone": undone, "session": session_out(db, s)}


@router.post("/sessions/{sid}/skip-reinforcement")
def skip(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if not sv.is_approved(db, s, "groups"):
        raise HTTPException(409, "Aprueba los grupos antes de cerrar el ciclo.")
    scores = sv.score_assessment(s, sv.assessment(db, s, "baseline"))
    graded = [x for x in scores.values() if x.score is not None]
    if not graded or any(x.score < 14 for x in graded):
        raise HTTPException(409, "No todos los evaluados aprobaron: el refuerzo sigue siendo necesario.")
    s.skipped_reinforcement = True
    s.closed = True
    sv.record_event(db, sid, "Aprobación", "ok", "Pasos 4 a 6 omitidos: todos aprobaron")
    db.commit()
    return session_out(db, s)


@router.delete("/sessions/{sid}/skip-reinforcement")
def unskip(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    s.skipped_reinforcement = False
    s.closed = False
    db.commit()
    return session_out(db, s)


# ---------------- Eventos y diagnóstico ----------------

@router.get("/sessions/{sid}/events")
def events(sid: int, db: Session = Depends(get_db)):
    rows = db.scalars(select(m.AgentEvent).where(m.AgentEvent.session_id == sid).order_by(m.AgentEvent.id.desc())
                      .limit(100)).all()
    return [{"at": e.at.isoformat(timespec="seconds"), "tool": e.tool, "status": e.status, "detail": e.detail,
             "sources": e.sources, "latency_ms": e.latency_ms, "via": e.via} for e in rows]


@router.get("/sessions/{sid}/diagnosis")
def diagnosis(sid: int, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if not sv.is_approved(db, s, "reading"):
        raise HTTPException(409, "El diagnóstico se calcula sobre la lectura aprobada.")
    return {"students": sv.student_rows(db, s), "skills": [{"code": k.code, "name": k.name} for k in s.skills]}
