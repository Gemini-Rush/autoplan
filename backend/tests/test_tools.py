"""Pruebas de las herramientas del agente (sin red: no llaman a Gemini)."""
from aulaplan_agent.schemas import (Category, Chunk, MaterialContent, MaterialItem, RetrievalResult, RetrievedChunk,
                                    ScheduleGroupInput, ScheduleRequest, StudentScore)
from aulaplan_agent.tools.correction import QuestionKey, category, correct_sheet, round_half_up
from aulaplan_agent.tools.feedback import what_is_missing
from aulaplan_agent.tools.grouping import propose_groups
from aulaplan_agent.tools.materials import check_arithmetic, validate_material
from aulaplan_agent.tools.optimizer import optimize_schedule, validate_schedule
from aulaplan_agent.tools.retrieval import MaterialIndex, chunk_pages


def test_categories_fixed_thresholds():
    assert category(None) == Category.sin_datos
    assert [category(n) for n in (0, 10, 11, 13, 14, 20)] == [
        Category.en_deficit, Category.en_deficit, Category.en_proceso, Category.en_proceso, Category.entendio,
        Category.entendio]
    assert round_half_up(10.5) == 11 and round_half_up(13.49) == 13


def test_correct_sheet_and_exact_fractions():
    key = [QuestionKey(1, "S", "5/6"), QuestionKey(2, "S", "3/8"), QuestionKey(3, "T", "A"), QuestionKey(4, "T", "B")]
    r = correct_sheet({1: "5/6", 2: "6/16", 3: "a", 4: None}, key)
    assert r.score == 15  # 6/16 == 3/8 sin exigir simplificar
    r2 = correct_sheet({1: "5/6", 2: "6/16", 3: "a", 4: None}, key, exact_fractions=True)
    assert r2.score == 10 and r2.skill_pct == {"S": 50, "T": 50}
    assert correct_sheet({}, key, sin_datos=True).score is None


def _st(code, score, pct):
    return StudentScore(student_code=code, score=score, category=category(score), skill_pct=pct)


def test_groups_unique_and_named_by_reason():
    skills = ["A", "B"]
    names = {"A": "Suma", "B": "Resta"}
    st = [_st("1", 5, {"A": 10, "B": 50}), _st("2", 8, {"A": 20, "B": 60}), _st("3", 12, {"A": 70, "B": 40}),
          _st("4", 18, {"A": 90, "B": 80}), _st("5", None, {})]
    gs = propose_groups(st, skills, names)
    assert [g.name for g in gs] == ["Refuerzo: suma", "Práctica: resta", "Avance: resta"]
    codes = [c for g in gs for c in g.members]
    assert len(codes) == len(set(codes)) and "5" not in codes
    assert 2 <= len(gs) <= 4


def test_single_category_is_split_into_two():
    st = [_st(str(i), 16, {"A": 60 + i}) for i in range(6)]
    assert len(propose_groups(st, ["A"], {"A": "Suma"})) == 2


def _req(duration=90, mins=15):
    return ScheduleRequest(duration_minutes=duration, groups=[
        ScheduleGroupInput(group_id=1, name="G1", size=4, gap=12, min_minutes=mins),
        ScheduleGroupInput(group_id=2, name="G2", size=5, gap=8, min_minutes=mins),
        ScheduleGroupInput(group_id=3, name="G3", size=7, gap=4, min_minutes=mins)])


def test_optimizer_feasible_and_validated():
    req = _req()
    res = optimize_schedule(req)
    assert res.status == "OPTIMAL"
    assert all(c.ok for c in validate_schedule(req, res))
    t = {g.group_id: g.teacher_minutes for g in res.groups}
    assert t[1] >= t[2] >= t[3] >= 15 and sum(t.values()) <= 80
    assert res.groups[0].group_id == 1  # el de mayor necesidad va primero


def test_optimizer_infeasible_explains_conflict():
    res = optimize_schedule(_req(duration=35))
    assert res.status == "INFEASIBLE"
    assert "45 min" in res.conflict and "25 min" in res.conflict


def test_retrieval_lexical_cites_page():
    chunks = chunk_pages("doc.pdf", ["Introducción a la geometría.", "Para sumar fracciones con distinto denominador se busca un común."])
    r = MaterialIndex(chunks, use_embeddings=False).search("sumar fracciones denominador")
    assert r.method == "lexical" and r.sufficient and r.chunks[0].page == 2
    assert not MaterialIndex(chunks, use_embeddings=False).search("fotosíntesis").sufficient


def test_material_validation_drops_fake_citations_and_checks_math():
    rc = RetrievedChunk(chunk_id="d#p3-0", document="d.pdf", page=3, text="x", score=1)
    r = RetrievalResult(query="q", method="lexical", chunks=[rc], sufficient=True)
    c = MaterialContent(title="t", items=[MaterialItem(text="Calcula 1/2 + 1/3", answer="5/6", source_chunk_id="d#p3-0"),
                                          MaterialItem(text="Calcula 3/4 + 1/6", answer="10/12", source_chunk_id="inventado")])
    c, warns = validate_material(c, r)
    assert c.items[0].page == 3 and c.items[0].verified is True
    assert c.items[1].source_chunk_id is None and c.items[1].verified is False
    assert len(warns) == 3
    assert check_arithmetic("Resuelve 5/8 − 1/4", "3/8") is True


def test_feedback_text():
    names = {"A": "Suma", "B": "Resta"}
    assert what_is_missing(None, {}, names).startswith("Falta su hoja")
    assert what_is_missing(18, {"A": 100, "B": 90}, names) == "Logró: domina las dos habilidades del tema."
    assert what_is_missing(9, {"A": 20, "B": 60}, names, {"suma": 3}, {"suma": "Suma numeradores"}) == \
        "Le falta: suma (suma numeradores)."


def test_chunk_ids_unique():
    ch = chunk_pages("d.pdf", ["a\n\nb", "c"])
    assert len({c.chunk_id for c in ch}) == len(ch)
    assert isinstance(ch[0], Chunk)
