"""Adaptador entre FastAPI y el agente (paquete de sesión por valor).

Dos implementaciones con la misma interfaz, elegidas por AGENT_MODE:
- LocalAgentClient: el agente corre en este mismo proceso (implementado).
- RemoteAgentClient: Agent Platform (por comprobar). No se afirma que se usó si no corre.

El backend siempre arma un paquete autocontenido: códigos de alumno (sin nombres),
lectura aprobada, grupos, restricciones y fragmentos del PDF con página.
"""
from __future__ import annotations

from typing import Protocol

from app.config import settings
from aulaplan_agent import agent as agent_mod
from aulaplan_agent.schemas import (Chunk, MaterialContent, RetrievalResult, ScheduleRequest, ScheduleResult,
                                    SheetReading)
from aulaplan_agent.tools import materials, optimizer, perception, retrieval


class AgentClient(Protocol):
    name: str

    def read_exam(self, image_jpeg: bytes, questions: list[dict]) -> tuple[SheetReading, int]: ...
    def search_material(self, chunks: list[Chunk], query: str, k: int = 3) -> RetrievalResult: ...
    def generate_material(self, kind: str, audience: str, reason: str | None, r: RetrievalResult, **kw
                          ) -> tuple[MaterialContent, list[str], int]: ...
    def optimize_schedule(self, req: ScheduleRequest) -> ScheduleResult: ...
    def planning_turn(self, base: ScheduleRequest, message: str, chunks: list[Chunk]) -> agent_mod.PlanningTurn: ...


class LocalAgentClient:
    name = "local"

    def read_exam(self, image_jpeg, questions):
        return perception.read_exam(image_jpeg, questions)

    def search_material(self, chunks, query, k=3):
        return retrieval.MaterialIndex(chunks).search(query, k)

    def generate_material(self, kind, audience, reason, r, **kw):
        return materials.generate_material(kind, audience, reason, r, **kw)

    def optimize_schedule(self, req):
        return optimizer.optimize_schedule(req)

    def planning_turn(self, base, message, chunks):
        return agent_mod.run_planning_turn(base, message, chunks)


class RemoteAgentClient(LocalAgentClient):
    """Agent Platform: por comprobar. Hasta comprobarlo, falla con un mensaje claro."""
    name = "remote"

    def _no(self, *_a, **_k):
        raise RuntimeError("El agente remoto (Agent Platform) no está comprobado. Usa AGENT_MODE=local.")

    read_exam = search_material = generate_material = planning_turn = _no  # type: ignore[assignment]


def get_agent() -> AgentClient:
    return RemoteAgentClient() if settings.agent_mode == "remote" else LocalAgentClient()
