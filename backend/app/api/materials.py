"""Material (Aprobación 3): generar desde los PDF con página citada, pedir cambios, editar a mano,
aprobar, descargar y deshacer."""
from __future__ import annotations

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
from aulaplan_agent.schemas import MATERIAL_LABEL, Chunk, MaterialContent

router = APIRouter(tags=["material"])

QUERY_HINT = {
    "examen": "preguntas de evaluación", "ejercicios": "ejercicios de práctica", "ejemplos": "ejemplo resuelto paso a paso",
    "actividad": "actividad grupal", "seguimiento": "evaluación de seguimiento", "infografia": "pasos clave",
    "audio": "explicación paso a paso",
}
MIME = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "png": "image/png", "jpg": "image/jpeg", "txt": "text/plain; charset=utf-8", "wav": "audio/wav"}


def session_chunks(db: Session, sid: int) -> list[Chunk]:
    return [Chunk(chunk_id=c.chunk_id, document=c.document, page=c.page, text=c.text)
            for c in db.scalars(select(m.Chunk).join(m.Upload).where(m.Upload.session_id == sid))]


def material_out(db: Session, mt: m.Material) -> dict:
    g = db.get(m.Group, mt.group_id) if mt.group_id else None
    return {"id": mt.id, "kind": mt.kind, "label": MATERIAL_LABEL.get(mt.kind, mt.kind), "version": mt.version,
            "parent_id": mt.parent_id, "group_id": mt.group_id, "audience": g.name if g else "Aula completa",
            "content": mt.content, "warnings": mt.warnings, "accessible": mt.accessible, "origin": mt.origin,
            "status": mt.status, "created_at": mt.created_at.isoformat(timespec="seconds"),
            "downloads": formats_for(mt.kind, mt.accessible)}


def formats_for(kind: str, accessible: bool) -> list[dict]:
    if kind == "audio":
        return [{"format": "wav", "title": "Audio", "sub": "WAV narrado (voz de Gemini, por comprobar)"},
                {"format": "txt", "title": "Guion en texto", "sub": "Para leer o imprimir"}]
    if kind == "infografia":
        out = [{"format": "pdf", "title": "PDF", "sub": "Para imprimir"}, {"format": "png", "title": "PNG", "sub": "Para proyectar"},
               {"format": "jpg", "title": "JPG", "sub": "Para compartir"}]
        if accessible:
            out += [{"format": "png-hc", "title": "Alto contraste", "sub": "PNG en letra grande"},
                    {"format": "txt", "title": "Texto alternativo", "sub": ".txt para lector de pantalla"}]
        return out
    out = [{"format": "pdf", "title": "PDF", "sub": "Para imprimir"}, {"format": "docx", "title": "Word", "sub": "Para editar"}]
    if accessible:
        out += [{"format": "pdf-large", "title": "Letra grande", "sub": "PDF alto contraste"}]
    return out


class GenBody(BaseModel):
    kind: str
    group_id: int | None = None
    accessible: bool = False
    n_items: int = 3
    change_request: str | None = None
    parent_id: int | None = None


@router.post("/sessions/{sid}/materials")
def generate(sid: int, body: GenBody, db: Session = Depends(get_db)):
    s = sv.get_session(db, sid)
    if body.kind not in MATERIAL_LABEL:
        raise HTTPException(422, "Tipo de material desconocido")
    if not sv.is_approved(db, s, "groups"):
        raise HTTPException(409, "Aprueba los grupos antes de crear material.")
    g = db.get(m.Group, body.group_id) if body.group_id else None
    chunks = session_chunks(db, sid)
    if not chunks:
        raise HTTPException(409, "Sube los PDF de la sesión: el material sale solo de tus PDF.")
    reason = None
    if g and g.reason_skill:
        reason = f"{g.name} (habilidad: {sv.skill_names(s).get(g.reason_skill, g.reason_skill)})"
    query = f"{s.topic} {QUERY_HINT[body.kind]} {sv.skill_names(s).get(g.reason_skill, '') if g else ''}"
    agent = get_agent()
    r = agent.search_material(chunks, query)
    sv.record_event(db, sid, "search_material", "ok" if r.sufficient else "error",
                    (f"{len(r.chunks)} fragmentos recuperados ({r.method}), páginas "
                     + ", ".join(str(c.page) for c in r.chunks)) if r.sufficient else "Sin evidencia en tus PDF",
                    sources=[f"{c.document} · p. {c.page}" for c in r.chunks])
    if not r.sufficient:
        db.commit()
        raise HTTPException(409, "No encontré evidencia en tus PDF para este material. Sube más material de la sesión.")
    if not gemini.is_configured():
        sv.record_event(db, sid, "generate_material", "error", "Gemini no está configurado (falta GEMINI_API_KEY).")
        db.commit()
        raise HTTPException(503, "Gemini no está configurado: agrega GEMINI_API_KEY en backend/.env")
    parent = db.get(m.Material, body.parent_id) if body.parent_id else None
    try:
        content, warnings, ms = agent.generate_material(body.kind, g.name if g else "Aula completa", reason, r,
                                                        n_items=body.n_items, change_request=body.change_request,
                                                        accessible=body.accessible)
    except (gemini.GeminiUnavailable, gemini.GeminiInvalidOutput, ValueError) as e:
        sv.record_event(db, sid, "generate_material", "error", str(e))
        db.commit()
        raise HTTPException(502, str(e)) from e
    mt = m.Material(session_id=sid, group_id=g.id if g else None, kind=body.kind,
                    version=(parent.version + 1) if parent else 1, parent_id=parent.id if parent else None,
                    content=content.model_dump(), warnings=warnings, accessible=body.accessible, origin="gemini")
    db.add(mt)
    db.flush()
    sv.record_event(db, sid, "generate_material", "pending_approval",
                    f"{MATERIAL_LABEL[body.kind]} para {g.name if g else 'aula completa'} (v{mt.version})", latency_ms=ms,
                    sources=sorted({f"{it.document} · p. {it.page}" for it in content.items if it.page}))
    db.commit()
    return material_out(db, mt)


@router.get("/sessions/{sid}/materials")
def library(sid: int, db: Session = Depends(get_db)):
    sv.get_session(db, sid)
    rows = db.scalars(select(m.Material).where(m.Material.session_id == sid).order_by(m.Material.id.desc())).all()
    return [material_out(db, x) for x in rows]


class EditBody(BaseModel):
    content: MaterialContent


@router.patch("/materials/{mid}")
def edit(mid: int, body: EditBody, db: Session = Depends(get_db)):
    """Editar a mano: crea una versión nueva (la anterior queda para comparar o volver)."""
    mt = db.get(m.Material, mid)
    if not mt:
        raise HTTPException(404, "Material no encontrado")
    if mt.status == "approved":
        raise HTTPException(409, "Deshaz la aprobación para editar este material.")
    content = body.content.model_dump()
    # Conserva la fuente de los ítems que no cambiaron de posición si el texto quedó vacío de fuente.
    new = m.Material(session_id=mt.session_id, group_id=mt.group_id, kind=mt.kind, version=mt.version + 1,
                     parent_id=mt.id, content=content, warnings=["Editado a mano por el docente."], accessible=mt.accessible,
                     origin="manual")
    db.add(new)
    db.commit()
    return material_out(db, new)


@router.post("/materials/{mid}/approve")
def approve(mid: int, db: Session = Depends(get_db)):
    mt = db.get(m.Material, mid)
    if not mt:
        raise HTTPException(404, "Material no encontrado")
    s = sv.get_session(db, mt.session_id)
    if any("no coincide con la cuenta" in w for w in mt.warnings):
        raise HTTPException(409, "Hay respuestas que no coinciden con la cuenta. Corrígelas antes de aprobar.")
    mt.status = "approved"
    sv.approve(db, s, "material", mt.id)
    sv.record_event(db, s.id, "Aprobación", "ok", f"Material aprobado: {MATERIAL_LABEL[mt.kind]} v{mt.version}")
    db.commit()
    return material_out(db, mt)


@router.delete("/materials/{mid}/approve")
def unapprove(mid: int, db: Session = Depends(get_db)):
    mt = db.get(m.Material, mid)
    if not mt:
        raise HTTPException(404, "Material no encontrado")
    s = sv.get_session(db, mt.session_id)
    mt.status = "draft"
    still = db.scalar(select(m.Material.id).where(m.Material.session_id == s.id, m.Material.status == "approved",
                                                  m.Material.id != mt.id).limit(1))
    if not still and sv.is_approved(db, s, "material"):
        sv.undo(db, s, "material")
    db.commit()
    return material_out(db, mt)


@router.get("/materials/{mid}/download")
def download(mid: int, format: str = "pdf", db: Session = Depends(get_db)):
    mt = db.get(m.Material, mid)
    if not mt:
        raise HTTPException(404, "Material no encontrado")
    if mt.status != "approved":
        raise HTTPException(409, "La descarga se activa al aprobar el material.")
    s = sv.get_session(db, mt.session_id)
    g = db.get(m.Group, mt.group_id) if mt.group_id else None
    title = mt.content.get("title") or MATERIAL_LABEL[mt.kind]
    subtitle = f"{s.classroom.name} · {s.topic} · Para: {g.name if g else 'Aula completa'}"
    c = dict(mt.content)
    srcs = sorted({f"{it.get('document')} · p. {it.get('page')}" for it in c.get("items", []) if it.get("page")})
    c["source_label"] = "Fuente: " + "; ".join(srcs) if srcs else ""
    base = f"aulaplan_{mt.kind}_v{mt.version}"
    if format == "pdf":
        data = render.to_pdf(title, subtitle, c)
    elif format == "pdf-large":
        data, format = render.to_pdf(title, subtitle, c, large=True), "pdf"
    elif format == "docx":
        data = render.to_docx(title, subtitle, c)
    elif format in ("png", "jpg", "png-hc"):
        hc = format == "png-hc"
        format = "png" if hc else format
        data = render.infographic(title, c, high_contrast=hc, fmt="JPEG" if format == "jpg" else "PNG")
    elif format == "txt":
        data = render.to_txt(title, c)
    elif format == "wav":
        script = c.get("audio_script")
        if not script:
            raise HTTPException(409, "Este material no tiene guion de audio.")
        try:
            data = gemini.tts_wav(script)
        except gemini.GeminiUnavailable as e:
            sv.record_event(db, s.id, "tts", "error", str(e))
            db.commit()
            raise HTTPException(503, f"{e}. Descarga el guion en texto.") from e
        sv.record_event(db, s.id, "tts", "ok", "Audio generado desde el guion aprobado")
        db.commit()
    else:
        raise HTTPException(422, "Formato no disponible")
    return Response(data, media_type=MIME[format],
                    headers={"Content-Disposition": f'attachment; filename="{base}_{date.today().isoformat()}.{format}"'})
