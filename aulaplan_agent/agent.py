"""AulaPlan Pedagogical Agent.

El código impone las transiciones críticas (aprobaciones). Dentro del estado
autorizado, Gemini elige herramientas por function calling. Cada herramienta que
corre deja un evento; si no corrió, no aparece.

Esta es la implementación local (`LocalAgentClient` del backend la usa). Si se
comprueba acceso a Agent Platform, el mismo paquete de sesión se envía al agente
remoto (ver backend/app/agent_client.py).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from aulaplan_agent import gemini, prompts
from aulaplan_agent.schemas import AgentEventOut, Chunk, ScheduleRequest, ScheduleResult
from aulaplan_agent.tools.optimizer import optimize_schedule
from aulaplan_agent.tools.retrieval import MaterialIndex

MAX_TOOL_CALLS = 6

OPTIMIZE_DECL = {
    "name": "optimize_schedule",
    "description": "Ejecuta OR-Tools CP-SAT para repartir los minutos del docente entre los grupos aprobados.",
    "parameters": {
        "type": "object",
        "properties": {
            "duration_minutes": {"type": "integer", "description": "Duración total de la clase"},
            "closing_minutes": {"type": "integer", "description": "Minutos de cierre común"},
            "min_minutes": {"type": "integer", "description": "Mínimo con el docente por grupo"},
            "priority_mode": {"type": "string", "enum": ["need", "even"]},
        },
        "required": ["duration_minutes", "min_minutes"],
    },
}

SEARCH_DECL = {
    "name": "search_material",
    "description": "Busca fragmentos en los PDF de la sesión del docente. Devuelve texto con página.",
    "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
}


def _decl(d: dict):
    from google.genai import types

    return types.FunctionDeclaration(name=d["name"], description=d["description"], parameters_json_schema=d["parameters"])


@dataclass
class PlanningTurn:
    message: str
    schedule: ScheduleResult | None
    request: ScheduleRequest | None
    events: list[AgentEventOut] = field(default_factory=list)
    needs_authorization: bool = False


def run_planning_turn(base: ScheduleRequest, teacher_message: str, chunks: list[Chunk] | None = None) -> PlanningTurn:
    """Turno del agente con function calling real. Requiere Gemini configurado."""
    from google.genai import types

    cl = gemini.client()
    index = MaterialIndex(chunks or [])
    events: list[AgentEventOut] = []
    last_res: ScheduleResult | None = None
    last_req: ScheduleRequest | None = None
    ctx = {
        "grupos": [g.model_dump() for g in base.groups],
        "duracion_pedida": base.duration_minutes,
        "cierre": base.closing_minutes,
        "minimo_por_grupo": max((g.min_minutes for g in base.groups), default=0),
        "prioridad": base.priority_mode,
    }
    contents: list = [types.Content(role="user", parts=[types.Part.from_text(
        text=f"Contexto aprobado (solo códigos, sin nombres): {json.dumps(ctx, ensure_ascii=False)}\n\nDocente: {teacher_message}")])]
    tools = [types.Tool(function_declarations=[_decl(OPTIMIZE_DECL), _decl(SEARCH_DECL)])]
    cfg = types.GenerateContentConfig(system_instruction=prompts.PLANNING_AGENT, tools=tools, temperature=0.1,
                                      automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    final_text = ""
    for _ in range(MAX_TOOL_CALLS):
        t0 = time.perf_counter()
        resp = cl.models.generate_content(model=gemini.model_name(), contents=contents, config=cfg)
        calls = resp.function_calls or []
        if not calls:
            final_text = resp.text or ""
            break
        contents.append(resp.candidates[0].content)
        parts = []
        for call in calls:
            args = dict(call.args or {})
            if call.name == "optimize_schedule":
                req = base.model_copy(deep=True)
                req.duration_minutes = int(args.get("duration_minutes", base.duration_minutes))
                req.closing_minutes = int(args.get("closing_minutes", base.closing_minutes))
                mm = int(args.get("min_minutes", ctx["minimo_por_grupo"]))
                for g in req.groups:
                    g.min_minutes = mm
                if args.get("priority_mode") in ("need", "even"):
                    req.priority_mode = args["priority_mode"]
                res = optimize_schedule(req)
                last_res, last_req = res, req
                ms = int((time.perf_counter() - t0) * 1000)
                st = {"OPTIMAL": "optimal", "FEASIBLE": "feasible", "INFEASIBLE": "infeasible"}.get(res.status, "error")
                detail = (f"{req.duration_minutes} min, {len(req.groups)} grupos" if res.status in ("OPTIMAL", "FEASIBLE")
                          else (res.conflict or res.status))
                events.append(AgentEventOut(tool="optimize_schedule", status=st, detail=detail, latency_ms=ms,
                                            via="function_calling"))
                payload = {"status": res.status, "conflict": res.conflict,
                           "groups": [g.model_dump() for g in res.groups], "warnings": res.warnings}
            elif call.name == "search_material":
                r = index.search(str(args.get("query", "")))
                ms = int((time.perf_counter() - t0) * 1000)
                pages = sorted({c.page for c in r.chunks})
                events.append(AgentEventOut(tool="search_material", status="ok" if r.sufficient else "error",
                                            detail=(f"{len(r.chunks)} fragmentos, páginas {', '.join(map(str, pages))}"
                                                    if r.sufficient else "Sin evidencia en los PDF"),
                                            sources=[f"{c.document} · p. {c.page}" for c in r.chunks],
                                            latency_ms=ms, via="function_calling"))
                payload = r.model_dump()
            else:
                payload = {"error": f"Herramienta desconocida {call.name}"}
            parts.append(types.Part.from_function_response(name=call.name, response=payload))
        contents.append(types.Content(role="user", parts=parts))
    needs_auth = last_res is not None and last_res.status == "INFEASIBLE"
    if needs_auth:
        events.append(AgentEventOut(tool="Agente", status="waiting", detail="Pide autorización para ajustar condiciones"))
    return PlanningTurn(message=final_text.strip(), schedule=last_res, request=last_req, events=events,
                        needs_authorization=needs_auth)
