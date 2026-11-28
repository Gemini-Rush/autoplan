"""Crear examen: desde los PDF del curso, con página citada y QR por alumno y por ejercicio."""
from __future__ import annotations

import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.agent_client import get_agent
from app.db import get_db
from app.files import render
from aulaplan_agent import gemini
from aulaplan_agent.schemas import Chunk, MaterialContent

router = APIRouter(tags=["exámenes"])
KIND_LABEL = {"diagnostico": "Diagnóstico", "seguimiento": "Seguimiento", "rezagados": "Rezagados"}


def exam_out(e: m.Exam, c: m.Classroom) -> dict:
    return {"id": e.id, "classroom_id": c.id, "classroom": f"{c.name} · {c.course}", "session_id": e.session_id,
            "topic": e.topic, "kind": e.kind, "kind_label": KIND_LABEL.get(e.kind, e.kind), "audience": e.audience,
            "difficulty": e.difficulty, "content": e.content, "warnings": e.warnings, "status": e.status,
            "origin": e.origin, "created_at": e.created_at.date().isoformat()}


@router.get("/exams")
def list_exams(classroom_id: int | None = None, db: Session = Depends(get_db)):
    q = select(m.Exam).order_by(m.Exam.id.desc())
    if classroom_id:
        q = q.where(m.Exam.classroom_id == classroom_id)
    return [exam_out(e, db.get(m.Classroom, e.classroom_id)) for e in db.scalars(q)]


@router.get("/classrooms/{cid}/documents")
def documents(cid: int, db: Session = Depends(get_db)):
    """PDF del curso disponibles (de todas sus sesiones)."""
    ups = db.scalars(select(m.Upload).join(m.ClassSession).where(m.ClassSession.classroom_id == cid,
                                                                 m.Upload.kind == "session_pdf")).all()
    seen, out = set(), []
    for u in ups:
        if u.filename not in seen:
            seen.add(u.filename)
            out.append({"filename": u.filename, "pages": u.pages})
    return out


class ExamIn(BaseModel):
    classroom_id: int
    session_id: int | None = None
    topic: str
    kind: str = "diagnostico"
    n_questions: int = 4
    difficulty: str = "Mixta"
    audience: str = "Aula completa"
    change_request: str | None = None
    parent_id: int | None = None


@router.post("/exams/generate")
def generate(body: ExamIn, db: Session = Depends(get_db)):
    c = db.get(m.Classroom, body.classroom_id)
    if not c:
        raise HTTPException(404, "Aula no encontrada")
    log: list[dict] = [{"title": "Preparando el pedido",
                        "detail": f"Curso {c.name} · {c.course} · tema «{body.topic}» · examen de {KIND_LABEL.get(body.kind, body.kind).lower()}.",
                        "status": "ok"}]
    chunks = [Chunk(chunk_id=x.chunk_id, document=x.document, page=x.page, text=x.text)
              for x in db.scalars(select(m.Chunk).join(m.Upload).join(m.ClassSession)
                                  .where(m.ClassSession.classroom_id == c.id))]
    agent = get_agent()
    r = agent.search_material(chunks, f"{body.topic} preguntas evaluación")
    pages = ", ".join(str(x.page) for x in r.chunks)
    log.append({"title": "search_material · buscando en tus PDF", "status": "ok" if r.sufficient else "error",
                "detail": f"{len(r.chunks)} fragmentos encontrados (págs. {pages})." if r.sufficient
                else "Sin evidencia en tus PDF. Sube el material del curso."})
    sid = body.session_id
    sv.record_event(db, sid, "search_material", "ok" if r.sufficient else "error", log[-1]["detail"],
                    sources=[f"{x.document} · p. {x.page}" for x in r.chunks])
    if not r.sufficient:
        db.commit()
        return {"exam": None, "log": log}
    if not gemini.is_configured():
        log.append({"title": "generate_material · Gemini", "status": "error",
                    "detail": "Gemini no está configurado (falta GEMINI_API_KEY). No se generó nada."})
        sv.record_event(db, sid, "generate_material", "error", log[-1]["detail"])
        db.commit()
        return {"exam": None, "log": log}
    try:
        content, warnings, ms = agent.generate_material(
            "examen", body.audience, f"Examen de {KIND_LABEL.get(body.kind, body.kind)}; dificultad {body.difficulty}", r,
            n_items=body.n_questions, change_request=body.change_request)
    except (gemini.GeminiUnavailable, gemini.GeminiInvalidOutput, ValueError) as e:
        log.append({"title": "generate_material · Gemini", "status": "error", "detail": str(e)})
        sv.record_event(db, sid, "generate_material", "error", str(e))
        db.commit()
        return {"exam": None, "log": log}
    log.append({"title": "generate_material · Gemini redacta las preguntas", "status": "ok",
                "detail": f"{len(content.items)} preguntas, cada una con su página de origen."})
    ok = sum(1 for it in content.items if it.verified is not False)
    log.append({"title": "Validación con código", "status": "ok" if not warnings else "error",
                "detail": f"Clave revisada: {ok} de {len(content.items)} sin contradicciones. "
                          + (" ".join(warnings) if warnings else "Citas comprobadas.")})
    log.append({"title": "Agregando los QR", "status": "ok",
                "detail": f"Un QR por alumno y uno por ejercicio, para {len(c.students)} hojas."})
    log.append({"title": "Listo para tu revisión", "status": "pending_approval",
                "detail": "Pendiente de tu aprobación antes de descargar."})
    e = m.Exam(classroom_id=c.id, session_id=sid, topic=body.topic, kind=body.kind, audience=body.audience,
               difficulty=body.difficulty, content=content.model_dump(), warnings=warnings, origin="gemini")
    db.add(e)
    sv.record_event(db, sid, "generate_material", "pending_approval", f"Examen de {body.kind}: {len(content.items)} preguntas",
                    latency_ms=ms)
    db.commit()
    return {"exam": exam_out(e, c), "log": log}


class ExamEdit(BaseModel):
    content: MaterialContent


@router.patch("/exams/{eid}")
def edit(eid: int, body: ExamEdit, db: Session = Depends(get_db)):
    e = db.get(m.Exam, eid)
    if not e:
        raise HTTPException(404, "Examen no encontrado")
    if e.status != "Borrador":
        raise HTTPException(409, "Deshaz la aprobación para editar el examen.")
    e.content, e.origin = body.content.model_dump(), "manual"
    db.commit()
    return exam_out(e, db.get(m.Classroom, e.classroom_id))


@router.post("/exams/{eid}/approve")
def approve(eid: int, db: Session = Depends(get_db)):
    e = db.get(m.Exam, eid)
    if not e:
        raise HTTPException(404, "Examen no encontrado")
    e.status = "Aprobado"
    db.commit()
    return exam_out(e, db.get(m.Classroom, e.classroom_id))


@router.delete("/exams/{eid}/approve")
def unapprove(eid: int, db: Session = Depends(get_db)):
    e = db.get(m.Exam, eid)
    if not e:
        raise HTTPException(404, "Examen no encontrado")
    e.status = "Borrador"
    db.commit()
    return exam_out(e, db.get(m.Classroom, e.classroom_id))


@router.post("/exams/{eid}/duplicate")
def duplicate(eid: int, db: Session = Depends(get_db)):
    e = db.get(m.Exam, eid)
    if not e:
        raise HTTPException(404, "Examen no encontrado")
    n = m.Exam(classroom_id=e.classroom_id, session_id=e.session_id, topic=e.topic, kind=e.kind, audience=e.audience,
               difficulty=e.difficulty, content=e.content, warnings=e.warnings, origin=e.origin)
    db.add(n)
    db.commit()
    return exam_out(n, db.get(m.Classroom, n.classroom_id))


def _exam_pdf_with_qr(e: m.Exam, c: m.Classroom) -> bytes:
    """Una hoja por alumno: QR del alumno arriba a la derecha y un QR por ejercicio."""
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    def qr(cv, value: str, x: float, y: float, size: float) -> None:
        w = QrCodeWidget(value)
        b = w.getBounds()
        d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
        d.add(w)
        renderPDF.draw(d, cv, x, y)

    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    for st in c.students:
        cv.setFont("Helvetica-Bold", 14)
        cv.drawString(40, H - 50, f"{c.name} · {c.course} · Examen de {KIND_LABEL.get(e.kind, e.kind).lower()}")
        cv.setFont("Helvetica", 11)
        cv.drawString(40, H - 68, e.topic)
        cv.drawString(40, H - 90, "Alumno: ______________________   Fecha: ________")
        qr(cv, st.code, W - 110, H - 110, 70)
        cv.drawString(W - 110, H - 122, st.code)
        y = H - 160
        for i, it in enumerate(e.content.get("items", []), start=1):
            cv.setFont("Helvetica", 12)
            cv.drawString(40, y, f"{i}. {it['text']}"[:95])
            qr(cv, f"{st.code}|ej{i}", W - 80, y - 30, 44)
            src = f"Fuente: {it.get('document')} · p. {it.get('page')}" if it.get("page") else "Fuente: sin evidencia"
            cv.setFont("Helvetica-Oblique", 8)
            cv.drawString(40, y - 14, src)
            y -= 110
            if y < 120:
                break
        cv.showPage()
    cv.save()
    return buf.getvalue()


@router.get("/exams/{eid}/download")
def download(eid: int, format: str = "pdf", db: Session = Depends(get_db)):
    e = db.get(m.Exam, eid)
    if not e:
        raise HTTPException(404, "Examen no encontrado")
    if e.status == "Borrador":
        raise HTTPException(409, "La descarga se activa al aprobar el examen.")
    c = db.get(m.Classroom, e.classroom_id)
    title = f"Examen de {KIND_LABEL.get(e.kind, e.kind).lower()} · {e.topic}"
    if format == "pdf":
        data, mime, ext = _exam_pdf_with_qr(e, c), "application/pdf", "pdf"
    elif format == "key":
        data, mime, ext = render.to_pdf("Clave · " + title, f"{c.name} · {c.course}", e.content, with_answers=True), "application/pdf", "pdf"
    elif format == "docx":
        data = render.to_docx(title, f"{c.name} · {c.course}", e.content)
        mime, ext = "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"
    else:
        raise HTTPException(422, "Formato no disponible")
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="examen_{c.code}_{e.kind}_{date.today().isoformat()}{"_clave" if format == "key" else ""}.{ext}"'})
