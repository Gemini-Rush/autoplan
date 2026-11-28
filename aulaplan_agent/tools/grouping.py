"""Propuesta de 2 a 4 grupos por reglas. Cada alumno queda en un único grupo.

Reglas (v1):
1. Los alumnos con nota se separan por categoría (En déficit, En proceso, Entendió).
2. Si queda un solo grupo, se divide por la habilidad más débil para llegar a 2.
3. Mientras haya menos de 4 grupos, el grupo más grande con más de 10 alumnos se
   divide por habilidad más débil.
4. El nombre dice el motivo: «Refuerzo: <habilidad>», «Práctica: <habilidad>» o
   «Avance: <habilidad>», con la habilidad de menor dominio en el grupo.
Los alumnos sin datos quedan fuera de los grupos.
"""
from __future__ import annotations

from aulaplan_agent.schemas import Category, GroupProposal, StudentScore

PREFIX = {Category.en_deficit: "Refuerzo", Category.en_proceso: "Práctica", Category.entendio: "Avance"}
ORDER = [Category.en_deficit, Category.en_proceso, Category.entendio]
MAX_GROUPS = 4
SPLIT_OVER = 10


def _weakest_skill(members: list[StudentScore], skills: list[str]) -> str | None:
    if not members or not skills:
        return None
    avg = {s: sum(m.skill_pct.get(s, 0) for m in members) / len(members) for s in skills}
    return min(skills, key=lambda s: (avg[s], skills.index(s)))


def _split_by_skill(members: list[StudentScore], skills: list[str]) -> tuple[list[StudentScore], list[StudentScore]]:
    weak = _weakest_skill(members, skills)
    srt = sorted(members, key=lambda m: (m.skill_pct.get(weak, 0) if weak else 0, m.score or 0, m.student_code))
    half = len(srt) // 2
    return srt[:half], srt[half:]


def propose_groups(students: list[StudentScore], skills: list[str], skill_names: dict[str, str]) -> list[GroupProposal]:
    graded = [s for s in students if s.score is not None]
    buckets: list[tuple[Category, list[StudentScore]]] = []
    for cat in ORDER:
        ms = [s for s in graded if s.category == cat]
        if ms:
            buckets.append((cat, ms))
    if not buckets:
        return []
    if len(buckets) == 1 and len(buckets[0][1]) >= 2:
        cat, ms = buckets[0]
        a, b = _split_by_skill(ms, skills)
        buckets = [(cat, a), (cat, b)]
    while len(buckets) < MAX_GROUPS:
        idx = max(range(len(buckets)), key=lambda i: len(buckets[i][1]))
        cat, ms = buckets[idx]
        if len(ms) <= SPLIT_OVER:
            break
        a, b = _split_by_skill(ms, skills)
        buckets[idx:idx + 1] = [(cat, a), (cat, b)]

    out: list[GroupProposal] = []
    for i, (cat, ms) in enumerate(buckets):
        weak = _weakest_skill(ms, skills)
        name = PREFIX[cat] + (": " + skill_names.get(weak, weak).lower() if weak else "")
        out.append(GroupProposal(index=i, name=name, reason_skill_id=weak, category=cat,
                                 members=sorted(m.student_code for m in ms)))
    # Garantía: un único grupo por alumno
    seen: set[str] = set()
    for g in out:
        for c in g.members:
            assert c not in seen, f"Alumno {c} en dos grupos"
            seen.add(c)
    return out
