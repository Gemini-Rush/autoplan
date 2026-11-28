"""Plan de tiempo con OR-Tools CP-SAT (`optimize_schedule`) y su verificación
independiente (`validate_schedule`).

Decisión: minutos (en bloques discretos) de atención directa por grupo y orden.
Restricciones: tiempo total, un solo grupo con el docente a la vez, mínimos y
máximos por grupo. Objetivo: maximizar la cobertura ponderada de necesidad con
rendimiento decreciente por bloque, y atender antes a quien más lo necesita.
Los pesos son explícitos y no predicen mejora de aprendizaje.
"""
from __future__ import annotations

import math
import time

from aulaplan_agent.schemas import (ConstraintCheck, ScheduleBlock, ScheduleGroupResult, ScheduleRequest,
                                    ScheduleResult)

DECAY = 0.85
UTIL_SCALE = 100_000


def _weight(g, mode: str) -> int:
    if mode == "even":
        return 10 * max(1, g.teacher_priority)
    return max(1, round(g.gap * max(1, g.size) * max(1, g.teacher_priority)))


def _precheck(req: ScheduleRequest) -> str | None:
    available = req.duration_minutes - req.closing_minutes
    if available <= 0:
        return f"La clase dura {req.duration_minutes} min y el cierre ocupa {req.closing_minutes}: no queda tiempo para los grupos."
    need = sum(g.min_minutes for g in req.groups)
    if need > available:
        mins = " + ".join(f"{g.min_minutes}" for g in req.groups)
        return (f"Con {req.duration_minutes} min no caben los mínimos por grupo: {mins} = {need} min con el docente, "
                f"pero solo hay {available} min (quitando {req.closing_minutes} de cierre).")
    for g in req.groups:
        if g.max_minutes is not None and g.max_minutes < g.min_minutes:
            return f"En {g.name} el máximo ({g.max_minutes} min) es menor que el mínimo ({g.min_minutes} min)."
    return None


def optimize_schedule(req: ScheduleRequest) -> ScheduleResult:
    from ortools.sat.python import cp_model

    t0 = time.perf_counter()
    conflict = _precheck(req)
    available = req.duration_minutes - req.closing_minutes
    B = req.block_minutes
    m = cp_model.CpModel()
    nb, starts, intervals, blocks_b = {}, {}, [], {}
    for g in req.groups:
        lo = math.ceil(g.min_minutes / B)
        hi_min = g.max_minutes if g.max_minutes is not None else available
        hi = max(0, min(hi_min, available) // B)
        if lo > hi:
            lo_var_hi = lo  # forzará inviabilidad de forma honesta
            hi = lo_var_hi
        nb[g.group_id] = m.NewIntVar(lo, hi, f"nb_{g.group_id}")
        bs = [m.NewBoolVar(f"b_{g.group_id}_{k}") for k in range(hi)]
        for k in range(len(bs) - 1):
            m.Add(bs[k] >= bs[k + 1])
        m.Add(sum(bs) == nb[g.group_id])
        blocks_b[g.group_id] = bs
        s = m.NewIntVar(0, max(0, available), f"s_{g.group_id}")
        e = m.NewIntVar(0, max(0, available), f"e_{g.group_id}")
        d = m.NewIntVar(0, hi * B, f"d_{g.group_id}")
        m.Add(d == nb[g.group_id] * B)
        intervals.append(m.NewIntervalVar(s, d, e, f"i_{g.group_id}"))
        starts[g.group_id] = s
    m.AddNoOverlap(intervals)
    # Prioridad de orden: el de mayor necesidad empieza antes.
    by_need = sorted(req.groups, key=lambda g: -_weight(g, "need"))
    rank = {g.group_id: len(by_need) - i for i, g in enumerate(by_need)}
    util = []
    for g in req.groups:
        w = _weight(g, req.priority_mode)
        for k, b in enumerate(blocks_b[g.group_id]):
            util.append(b * int(w * round(UTIL_SCALE * DECAY ** k)))
    m.Maximize(sum(util) - sum(rank[g] * starts[g] for g in starts))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = req.time_limit_s
    solver.parameters.num_workers = 4
    st = solver.Solve(m)
    status = {cp_model.OPTIMAL: "OPTIMAL", cp_model.FEASIBLE: "FEASIBLE", cp_model.INFEASIBLE: "INFEASIBLE",
              cp_model.UNKNOWN: "UNKNOWN", cp_model.MODEL_INVALID: "MODEL_INVALID"}[st]
    res = ScheduleResult(status=status, wall_time_s=round(time.perf_counter() - t0, 3))
    if status in ("INFEASIBLE", "MODEL_INVALID"):
        res.conflict = conflict or "Las restricciones no se pueden cumplir a la vez."
        return res
    if status == "UNKNOWN":
        res.warnings.append("El solver no encontró solución en el tiempo límite. No significa que sea inviable.")
        return res
    res.objective = solver.ObjectiveValue()
    groups_by_id = {g.group_id: g for g in req.groups}
    for gid in starts:
        tm = solver.Value(nb[gid]) * B
        s = solver.Value(starts[gid])
        g = groups_by_id[gid]
        res.groups.append(ScheduleGroupResult(group_id=gid, teacher_minutes=tm, autonomous_minutes=available - tm,
                                              start=s, reasons=_reasons(g, tm, s, req)))
        res.blocks.append(ScheduleBlock(group_id=gid, start=s, end=s + tm, kind="docente"))
        if s > 0:
            res.blocks.append(ScheduleBlock(group_id=gid, start=0, end=s, kind="autonomo"))
        if s + tm < available:
            res.blocks.append(ScheduleBlock(group_id=gid, start=s + tm, end=available, kind="autonomo"))
        if req.closing_minutes:
            res.blocks.append(ScheduleBlock(group_id=gid, start=available, end=req.duration_minutes, kind="cierre"))
    res.groups.sort(key=lambda r: r.start)
    res.blocks.sort(key=lambda b: (b.group_id, b.start))
    if status == "FEASIBLE":
        res.warnings.append("Plan factible, no se comprobó que sea el óptimo dentro del tiempo límite.")
    res.checks = validate_schedule(req, res)
    return res


def _reasons(g, tm: int, start: int, req: ScheduleRequest) -> list[str]:
    avg = 20 - g.gap
    out = [f"{g.size} alumnos con promedio {avg:.1f} (brecha {g.gap:.1f} puntos)."]
    if req.priority_mode == "need":
        out.append("Recibe tiempo en proporción a su necesidad, con rendimiento decreciente por bloque.")
    else:
        out.append("Modo «repartir más parejo»: todos los grupos pesan igual.")
    out.append(f"Su mínimo es {g.min_minutes} min; recibe {tm} min con el docente desde el minuto {start}.")
    return out


def validate_schedule(req: ScheduleRequest, res: ScheduleResult) -> list[ConstraintCheck]:
    """Comprobación independiente del solver."""
    available = req.duration_minutes - req.closing_minutes
    checks: list[ConstraintCheck] = []
    total_t = sum(g.teacher_minutes for g in res.groups)
    checks.append(ConstraintCheck(name="Tiempo total", ok=total_t <= available,
                                  detail=f"Suma {req.duration_minutes} min: {available} por grupos + {req.closing_minutes} de cierre; docente ocupado {total_t} min"))
    doc = sorted((b.start, b.end) for b in res.blocks if b.kind == "docente" and b.end > b.start)
    overlap = any(doc[i][1] > doc[i + 1][0] for i in range(len(doc) - 1))
    checks.append(ConstraintCheck(name="Un solo grupo con el docente a la vez", ok=not overlap,
                                  detail="Sin superposiciones" if not overlap else "Hay bloques superpuestos"))
    gmap = {g.group_id: g for g in req.groups}
    mins_ok = all(r.teacher_minutes >= gmap[r.group_id].min_minutes for r in res.groups)
    checks.append(ConstraintCheck(name="Mínimo por grupo", ok=mins_ok,
                                  detail="Cada grupo recibe al menos su mínimo" if mins_ok else "Algún grupo no recibe su mínimo"))
    max_ok = all(gmap[r.group_id].max_minutes is None or r.teacher_minutes <= gmap[r.group_id].max_minutes for r in res.groups)
    checks.append(ConstraintCheck(name="Máximo por grupo", ok=max_ok, detail="Dentro del máximo" if max_ok else "Se excede un máximo"))
    inside = all(0 <= b.start <= b.end <= req.duration_minutes for b in res.blocks)
    checks.append(ConstraintCheck(name="Dentro de la clase", ok=inside, detail="Sin choques en el horario" if inside else "Bloque fuera de la clase"))
    return checks
