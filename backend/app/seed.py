"""Carga el dataset de demo (data/demo_dataset.json) en SQLite.

Todo es ficticio. Las hojas cargadas así quedan marcadas `source=demo_dataset`: no
se presentan como lecturas de Gemini. No se crean eventos de herramientas que no
corrieron; el plan de tiempo sí se calcula con el solver real.
"""
from __future__ import annotations

import json
import random
import shutil
from datetime import date, datetime
from fractions import Fraction

from sqlalchemy.orm import Session

from app import models as m
from app import services as sv
from app.config import REPO_DIR, settings
from app.db import Base, SessionLocal, engine
from app.preprocess.pdf_extract import page_count, page_texts
from aulaplan_agent.schemas import Chunk
from aulaplan_agent.tools.correction import category
from aulaplan_agent.tools.optimizer import optimize_schedule
from aulaplan_agent.tools.retrieval import MaterialIndex, chunk_pages

DATA = REPO_DIR / "data"
ORDERS = {"en_deficit": [1, 2, 3, 0], "en_proceso": [2, 3, 1, 0], "entendio": [3, 2, 1, 0]}
SEQ = [0, 1, 0, 2, 1, 0, 3, 2, 0, 1, 3, 2, 1, 3, 2, 3, 3, 2, 1, 0]
WRONG_CODE = ["equiv", "suma", "simpl", "plantea"]
MC_WRONG = ["calc", "plantea", "calc", "plantea"]


def _f(fr: Fraction) -> str:
    return f"{fr.numerator}/{fr.denominator}"


def fraction_bank() -> list[dict]:
    """20 preguntas: 5 por habilidad. Devuelve prompt, respuesta, respuesta errónea típica y procedimiento."""
    q = []
    for a, b, k in [(2, 3, 2), (1, 4, 3), (3, 5, 2), (1, 2, 4), (5, 6, 2)]:
        q.append({"skill": 0, "prompt": f"Completa: {a}/{b} = __/{b * k}", "answer": f"{a * k}/{b * k}",
                  "wrong": f"{a * k}/{b}", "proc_ok": f"{a}/{b} × {k}/{k} = {a * k}/{b * k}",
                  "proc_bad": f"multiplica solo arriba: {a * k}/{b}"})
    for a, b, c, d in [(1, 2, 1, 3), (3, 4, 1, 6), (2, 5, 1, 2), (1, 3, 1, 4), (2, 3, 1, 6)]:
        s = Fraction(a, b) + Fraction(c, d)
        q.append({"skill": 1, "prompt": f"{a}/{b} + {c}/{d} = ?", "answer": _f(s), "wrong": f"{a + c}/{b + d}",
                  "proc_ok": f"común {s.denominator}: {_f(Fraction(a, b))} + {_f(Fraction(c, d))} = {_f(s)}",
                  "proc_bad": f"({a}+{c})/({b}+{d}) = {a + c}/{b + d}"})
    for a, b in [(6, 16), (8, 12), (10, 15), (9, 12), (14, 21)]:
        r = Fraction(a, b)
        q.append({"skill": 2, "prompt": f"Simplifica {a}/{b}", "answer": _f(r), "wrong": f"{a}/{b}",
                  "proc_ok": f"{a}/{b} ÷ {a // r.numerator}/{a // r.numerator} = {_f(r)}", "proc_bad": "no simplifica"})
    probs = [("Rosa comió 1/2 de una pizza y Luis 1/3. ¿Qué parte comieron?", "5/6", "2/5"),
             ("Un tanque tiene 1/4 de agua y se agrega 1/2. ¿Cuánto tiene?", "3/4", "2/6"),
             ("Ana leyó 2/5 de un libro el lunes y 1/10 el martes. ¿Cuánto leyó?", "1/2", "3/15"),
             ("De una tela de 3/4 m se corta 1/8 m. ¿Cuánto queda?", "5/8", "2/4"),
             ("En la tienda se venden 1/3 kg de queso y 1/6 kg más. ¿Cuánto en total?", "1/2", "2/9")]
    for p, a, w in probs:
        q.append({"skill": 3, "prompt": p, "answer": a, "wrong": w, "proc_ok": "plantea la suma con denominador común",
                  "proc_bad": "plantea mal la operación"})
    return q


def mc_bank(rnd: random.Random) -> list[dict]:
    out = []
    for i in range(20):
        ans = rnd.choice("ABCD")
        wrong = rnd.choice([x for x in "ABCD" if x != ans])
        out.append({"skill": i // 5, "prompt": f"Pregunta {i + 1} (opción múltiple)", "answer": ans, "wrong": wrong,
                    "proc_ok": None, "proc_bad": None})
    return out


def wrong_plan(score: int) -> dict[int, int]:
    """Cuántas preguntas falla por habilidad, priorizando según su categoría."""
    w = 20 - score
    order = ORDERS[category(score).value]
    cnt = {0: 0, 1: 0, 2: 0, 3: 0}
    i = 0
    while w > 0:
        sk = order[SEQ[i % len(SEQ)]]
        if cnt[sk] < 5:
            cnt[sk] += 1
            w -= 1
        i += 1
    return cnt


def add_pdf(db: Session, s: m.ClassSession, name: str) -> list[Chunk]:
    src = DATA / "pdfs" / name
    data = src.read_bytes()
    d = settings.storage_dir / "uploads" / str(s.id)
    d.mkdir(parents=True, exist_ok=True)
    dst = d / name
    shutil.copy(src, dst)
    up = m.Upload(session_id=s.id, kind="session_pdf", filename=name, path=str(dst), pages=page_count(data))
    db.add(up)
    db.flush()
    chunks = chunk_pages(name, page_texts(data))
    for c in chunks:
        db.add(m.Chunk(upload_id=up.id, chunk_id=c.chunk_id, document=c.document, page=c.page, text=c.text))
    return chunks


def add_sheets(db: Session, s: m.ClassSession, a: m.Assessment, bank: list[dict], scores: dict[str, int | None],
               doubtful: dict[str, str], missing: dict[str, str], lot_prefix: str, approve_items: bool = False) -> None:
    present = [c for c in scores if c not in missing or missing[c] == "ilegible"]
    lots = [present[: (len(present) + 1) // 2], present[(len(present) + 1) // 2:]]
    for li, lot in enumerate(lots, start=1):
        if not lot:
            continue
        up = m.Upload(session_id=s.id, kind="exam" if a.kind == "baseline" else "followup",
                      filename=f"{lot_prefix}_lote{li}.pdf", path=None, pages=len(lot))
        db.add(up)
        db.flush()
        for pi, code in enumerate(lot, start=1):
            sc = scores[code]
            if missing.get(code) == "ilegible" or sc is None:
                db.add(m.Sheet(assessment_id=a.id, upload_id=up.id, page=pi, student_code=code, assigned_by="qr",
                               status="sin_datos", missing_reason=missing.get(code, "ilegible"),
                               overall_confidence="Sin datos", source="demo_dataset",
                               quality={"ok": False, "reasons": ["La foto está borrosa. Toma otra con el celular quieto."]}))
                continue
            conf = doubtful.get(code, "Alta")
            sh = m.Sheet(assessment_id=a.id, upload_id=up.id, page=pi, student_code=code, assigned_by="qr",
                         status="read", overall_confidence=conf, source="demo_dataset", quality={"ok": True, "reasons": []})
            db.add(sh)
            db.flush()
            plan = wrong_plan(sc)
            for qi, q in enumerate(bank, start=1):
                k = q["skill"]
                pos = (qi - 1) % 5
                bad = pos < plan[k]
                ans = q["wrong"] if bad else q["answer"]
                rconf = "Alta"
                if conf != "Alta" and qi in (k * 5 + 2, 7):
                    rconf = conf
                r = m.Response(sheet_id=sh.id, question_number=qi, observed_answer=ans,
                               observed_procedure=(q["proc_bad"] if bad else q["proc_ok"]),
                               evidence_status="observed", confidence=rconf,
                               procedure_type=(WRONG_CODE[k] if q["proc_bad"] else MC_WRONG[k]) if bad else "ok",
                               item_approved=approve_items)
                db.add(r)


def add_classroom(db: Session, cd: dict) -> None:
    c = m.Classroom(code=cd["code"], name=cd["name"], course=cd["course"], shift=cd["shift"])
    db.add(c)
    db.flush()
    for st in cd["students"]:
        s = m.Student(classroom_id=c.id, code=st["code"])
        s.identity = m.StudentIdentity(name=st["name"])
        db.add(s)
    db.flush()
    db.refresh(c)
    for sd in cd["sessions"]:
        add_session(db, c, sd)


def add_session(db: Session, c: m.Classroom, sd: dict) -> None:
    from app.api.groups import _ensure_placeholders, _propose

    s = m.ClassSession(classroom_id=c.id, topic=sd["topic"], exam_date=date.fromisoformat(sd["exam_date"]),
                       step_dates=sd.get("step_dates", {}), exact_fractions=sd.get("bank") == "fracciones")
    db.add(s)
    db.flush()
    for i, k in enumerate(sd.get("skills", [])):
        db.add(m.Skill(session_id=s.id, code=k["code"], name=k["name"], order=i))
    db.flush()
    db.refresh(s)
    if sd["stage"] == "closed_empty":
        s.closed = True
        return
    rnd = random.Random(f"{c.code}-{s.topic}")
    bank = fraction_bank() if sd["bank"] == "fracciones" else mc_bank(rnd)
    a = sv.assessment(db, s, "baseline", create=True)
    for qi, q in enumerate(bank, start=1):
        db.add(m.Question(assessment_id=a.id, number=qi, prompt=q["prompt"], answer=q["answer"],
                          skill_code=sd["skills"][q["skill"]]["code"]))
    db.add(m.Upload(session_id=s.id, kind="key", filename=f"Clave_examen_{c.code}.pdf", path=None, pages=2))
    chunks: list[Chunk] = []
    for p in sd.get("pdfs", []):
        chunks += add_pdf(db, s, p)
    baseline = sd["baseline"]
    add_sheets(db, s, a, bank, baseline, sd.get("doubtful", {}), sd.get("missing", {}), f"Examen_{c.code}")
    db.flush()
    db.refresh(a)
    # Una corrección docente de ejemplo: la lectura de baja confianza se corrigió a mano.
    for sh in a.sheets:
        if sh.overall_confidence == "Baja":
            r = next((r for r in sh.responses if r.confidence == "Baja"), None)
            if r:
                r.teacher_answer = r.observed_answer
                r.observed_answer = (r.observed_answer or "")[:-1] + "7" if r.observed_answer else None
            break
    db.flush()
    stage = sd["stage"]
    if stage == "read":
        return
    db.add(m.Approval(session_id=s.id, kind="reading", created_at=_dt(sd, "2")))
    db.flush()
    if stage == "reading_approved":
        db.refresh(s)
        _ensure_placeholders(db, s)
        _propose(db, s)
        # El evento create_groups sí corrió (reglas en código) al cargar la demo.
        return
    db.refresh(s)
    _ensure_placeholders(db, s)
    _propose(db, s)
    db.add(m.Approval(session_id=s.id, kind="groups", created_at=_dt(sd, "3")))
    db.flush()
    from app.api.plan import PlanBody, _save, build_request

    body = PlanBody(class_date=date.fromisoformat(sd["step_dates"]["4"]), duration_minutes=90, min_minutes=15)
    req = build_request(db, s, body)
    res = optimize_schedule(req)
    _save(db, s, body, req, res)
    sv.record_event(db, s.id, "optimize_schedule", res.status.lower(), f"90 min, {len(req.groups)} grupos (carga de demo)")
    idx = MaterialIndex(chunks, use_embeddings=False)
    for g in sv.groups_of(db, s):
        r = idx.search(f"{s.topic} {sv.skill_names(s).get(g.reason_skill, '')}", k=2)
        items = [{"text": f"{i + 1}. Practica con el ejemplo de la página {ch.page}: {ch.text.split('.')[0][:120]}.",
                  "answer": None, "source_chunk_id": ch.chunk_id, "verified": None, "page": ch.page, "document": ch.document}
                 for i, ch in enumerate(r.chunks)]
        mt = m.Material(session_id=s.id, group_id=g.id, kind="ejercicios", content={"title": "Ejercicios", "items": items,
                        "key_ideas": [], "alt_text": None, "audio_script": None}, warnings=[], origin="demo_dataset",
                        status="approved")
        db.add(mt)
        db.flush()
        db.add(m.Approval(session_id=s.id, kind="material", target_id=mt.id, created_at=_dt(sd, "5")))
        break
    db.flush()
    if stage == "material_approved":
        return
    fa = sv.assessment(db, s, "followup", create=True)
    add_sheets(db, s, fa, bank, sd["followup"], {}, sd.get("missing", {}), f"Seguimiento_{c.code}", approve_items=True)
    for g in sv.groups_of(db, s):
        db.add(m.Approval(session_id=s.id, kind=f"followup_reading:{g.id}", target_id=g.id, created_at=_dt(sd, "6")))
        db.add(m.Approval(session_id=s.id, kind=f"followup_results:{g.id}", target_id=g.id, created_at=_dt(sd, "6")))
    s.closed = True


def _dt(sd: dict, step: str) -> datetime:
    d = sd.get("step_dates", {}).get(step)
    return datetime.fromisoformat(d + "T10:00:00") if d else datetime.now()


def reset_storage() -> None:
    if settings.storage_dir.exists():
        shutil.rmtree(settings.storage_dir)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)


def run(reset: bool = True) -> None:
    if reset:
        Base.metadata.drop_all(engine)
        reset_storage()
    Base.metadata.create_all(engine)
    ds = json.loads((DATA / "demo_dataset.json").read_text(encoding="utf-8"))
    with SessionLocal() as db:
        for cd in ds["classrooms"]:
            add_classroom(db, cd)
        db.commit()


if __name__ == "__main__":
    run()
    print("Dataset de demo cargado en", settings.database_url)
