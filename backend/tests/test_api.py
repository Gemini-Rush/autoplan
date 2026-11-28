"""Flujo de la API sobre el dataset de demo: aprobaciones, bloqueos, invalidación y deshacer."""
import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["STORAGE_DIR"] = f"{_tmp}/storage"
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def c():
    seed.run(reset=True)
    with TestClient(app) as client:
        yield client


def sid_of(c, topic):
    for cl in c.get("/api/classrooms").json():
        for s in cl["sessions"]:
            if s["topic"] == topic:
                return s["id"]
    raise AssertionError(topic)


def test_classrooms_steps(c):
    steps = {s["topic"]: s["state"]["step"] for cl in c.get("/api/classrooms").json() for s in cl["sessions"]}
    assert steps["Fracciones: suma con distinto denominador"] == 3
    assert steps["Ecuaciones de primer grado"] == 2
    assert steps["Área de triángulos y cuadriláteros"] == 6
    assert steps["Medidas de tendencia central"] == 7


def test_names_never_in_export(c):
    sid = sid_of(c, "Medidas de tendencia central")
    csv = c.get(f"/api/sessions/{sid}/export.csv").text
    assert csv.startswith("period,classroom_code,skill_id")
    for st in c.get("/api/classrooms/4/students").json():
        assert st["name"] not in csv and st["code"] not in csv


def test_reading_and_groups_flow_with_undo(c):
    sid = sid_of(c, "Fracciones: suma con distinto denominador")
    g = c.get(f"/api/sessions/{sid}/groups").json()
    assert len(g["groups"]) == 3 and not g["approved"]
    # Plan bloqueado hasta aprobar grupos
    assert c.post(f"/api/sessions/{sid}/plans", json={}).status_code == 409
    # Mover un alumno y renombrar
    body = {"groups": [{"id": x["id"], "name": x["name"], "members": [m["code"] for m in x["members"]]} for x in g["groups"]]}
    moved = body["groups"][2]["members"].pop()
    body["groups"][1]["members"].append(moved)
    body["groups"][0]["name"] = "Refuerzo: sumar con distinto denominador"
    r = c.put(f"/api/sessions/{sid}/groups", json=body)
    assert r.status_code == 200 and r.json()["groups"][0]["name"].startswith("Refuerzo: sumar")
    # Un alumno sin nota no puede entrar a un grupo
    bad = {"groups": [dict(x, members=list(x["members"])) for x in body["groups"]]}
    bad["groups"][0]["members"].append("AL-17")
    assert c.put(f"/api/sessions/{sid}/groups", json=bad).status_code == 422
    assert c.post(f"/api/sessions/{sid}/approvals/groups").status_code == 200
    # Editar grupos aprobados está bloqueado
    assert c.put(f"/api/sessions/{sid}/groups", json=body).status_code == 409
    # Plan factible y luego inviable
    p = c.post(f"/api/sessions/{sid}/plans", json={"duration_minutes": 90, "min_minutes": 15}).json()
    assert p["status"] == "OPTIMAL" and p["valid"]
    p2 = c.post(f"/api/sessions/{sid}/plans", json={"duration_minutes": 35, "min_minutes": 15}).json()
    assert p2["status"] == "INFEASIBLE" and "no caben" in p2["result"]["conflict"]
    assert c.get(f"/api/sessions/{sid}").json()["state"]["step"] == 5  # el inviable no borra el plan válido
    # Deshacer la lectura invalida grupos y plan
    r = c.delete(f"/api/sessions/{sid}/approvals/reading").json()
    assert "groups" in r["undone"] and "plan" in r["undone"]
    assert r["session"]["state"]["step"] == 2
    ev = [e["tool"] for e in c.get(f"/api/sessions/{sid}/events").json()]
    assert "optimize_schedule" in ev and "validate_schedule" in ev


def test_reading_approval_blocks_invalid_data(c):
    sid = sid_of(c, "Ecuaciones de primer grado")
    sheets = c.get(f"/api/sessions/{sid}/sheets").json()["sheets"]
    assert sheets[0]["confidence"] in ("Sin datos", "Baja")  # dudosas primero
    sh = next(x for x in sheets if x["status"] == "read")
    # Simula una respuesta ilegible y comprueba que bloquea la aprobación
    from app.db import SessionLocal
    from app import models as m
    with SessionLocal() as db:
        r = db.query(m.Response).filter_by(sheet_id=sh["id"], question_number=1).one()
        r.evidence_status = "illegible"
        db.commit()
    r = c.post(f"/api/sessions/{sid}/approvals/reading")
    assert r.status_code == 409 and r.json()["detail"]["blockers"]
    c.put(f"/api/sheets/{sh['id']}/responses", json=[{"question_number": 1, "answer": "B"}])
    assert c.post(f"/api/sessions/{sid}/approvals/reading").status_code == 200
    # Con la lectura aprobada no se puede editar
    assert c.put(f"/api/sheets/{sh['id']}/responses", json=[{"question_number": 1, "answer": "C"}]).status_code == 409


def test_material_requires_gemini_and_does_not_fake(c):
    sid = sid_of(c, "Área de triángulos y cuadriláteros")
    r = c.post(f"/api/sessions/{sid}/materials", json={"kind": "ejercicios"})
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.json()["detail"]
    lib = c.get(f"/api/sessions/{sid}/materials").json()
    assert lib and lib[0]["origin"] == "demo_dataset"
    d = c.get(f"/api/materials/{lib[0]['id']}/download?format=pdf")
    assert d.status_code == 200 and d.content[:4] == b"%PDF"
    assert c.get(f"/api/materials/{lib[0]['id']}/download?format=docx").status_code == 200


def test_summary_kpis_have_denominators(c):
    sid = sid_of(c, "Medidas de tendencia central")
    s = c.get(f"/api/sessions/{sid}/summary").json()
    assert s["has_followup"]
    k = {x["key"]: x for x in s["kpis"]}
    assert k["coverage"]["den"] == 19
    assert k["mastery_now"]["den"] == s["paired"]
    tot = c.get("/api/summary/courses").json()["total"]
    assert tot["paired"] == s["paired"]  # solo el aula con seguimiento entra al total de mejora
