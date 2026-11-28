"""Contratos comunes entre el agente y el backend.

Todo lo que entra o sale de Gemini pasa por estos esquemas (Pydantic). Si un
campo no valida, el backend lo reporta: nunca se guarda un dato inválido.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class EvidenceStatus(str, Enum):
    observed = "observed"
    inferred = "inferred"
    illegible = "illegible"
    insufficient = "insufficient"


class Confidence(str, Enum):
    alta = "Alta"
    media = "Media"
    baja = "Baja"
    sin_datos = "Sin datos"


class Category(str, Enum):
    entendio = "entendio"
    en_proceso = "en_proceso"
    en_deficit = "en_deficit"
    sin_datos = "sin_datos"


CATEGORY_LABEL = {
    Category.entendio: "Entendió",
    Category.en_proceso: "En proceso",
    Category.en_deficit: "En déficit",
    Category.sin_datos: "Sin datos",
}


# ---------- Lectura (read_exam) ----------

class ResponseReading(BaseModel):
    question_number: int = Field(ge=1)
    observed_answer: str | None = Field(default=None, description="Respuesta tal como se ve; null si no se ve")
    observed_procedure: str | None = None
    evidence_status: EvidenceStatus
    confidence: Confidence


class SheetReading(BaseModel):
    """Salida estructurada de Gemini visión para una hoja. Solo lleva el código del alumno."""

    student_code: str | None = Field(default=None, description="Código leído del QR o de la hoja; nunca el nombre")
    responses: list[ResponseReading]
    overall_confidence: Confidence
    notes: str | None = None


# ---------- Diagnóstico ----------

class StudentScore(BaseModel):
    student_code: str
    score: int | None  # 0–20, None = sin datos
    category: Category
    skill_pct: dict[str, int] = Field(default_factory=dict)  # skill_id -> % de aciertos
    error_counts: dict[str, int] = Field(default_factory=dict)  # error_code -> veces


# ---------- Grupos ----------

class GroupProposal(BaseModel):
    index: int
    name: str
    reason_skill_id: str | None
    category: Category
    members: list[str]


# ---------- Plan de tiempo ----------

class ScheduleGroupInput(BaseModel):
    group_id: int
    name: str
    size: int = Field(ge=0)
    gap: float = Field(ge=0, description="Brecha: 20 - promedio del grupo")
    teacher_priority: int = Field(default=1, ge=0, le=5)
    min_minutes: int = Field(ge=0)
    max_minutes: int | None = None


class ScheduleRequest(BaseModel):
    duration_minutes: int = Field(ge=5, le=240)
    closing_minutes: int = Field(default=10, ge=0)
    block_minutes: int = Field(default=5, ge=1)
    priority_mode: Literal["need", "even"] = "need"
    groups: list[ScheduleGroupInput]
    time_limit_s: float = 5.0


class ScheduleBlock(BaseModel):
    group_id: int
    start: int
    end: int
    kind: Literal["docente", "autonomo", "cierre"]


class ScheduleGroupResult(BaseModel):
    group_id: int
    teacher_minutes: int
    autonomous_minutes: int
    start: int
    reasons: list[str] = Field(default_factory=list)


class ConstraintCheck(BaseModel):
    name: str
    ok: bool
    detail: str


class ScheduleResult(BaseModel):
    status: Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN", "MODEL_INVALID"]
    groups: list[ScheduleGroupResult] = Field(default_factory=list)
    blocks: list[ScheduleBlock] = Field(default_factory=list)
    checks: list[ConstraintCheck] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    conflict: str | None = None
    objective: float | None = None
    wall_time_s: float | None = None


# ---------- RAG ----------

class Chunk(BaseModel):
    chunk_id: str
    document: str
    page: int
    text: str


class RetrievedChunk(Chunk):
    score: float


class RetrievalResult(BaseModel):
    query: str
    method: Literal["embeddings", "lexical"]
    chunks: list[RetrievedChunk]
    sufficient: bool


# ---------- Material ----------

MaterialType = Literal["examen", "ejercicios", "ejemplos", "actividad", "seguimiento", "infografia", "audio"]

MATERIAL_LABEL: dict[str, str] = {
    "examen": "Examen",
    "ejercicios": "Ejercicios",
    "ejemplos": "Ejemplos resueltos",
    "actividad": "Actividad grupal",
    "seguimiento": "Examen de seguimiento",
    "infografia": "Infografía",
    "audio": "Audio",
}


class MaterialItem(BaseModel):
    text: str
    answer: str | None = None
    source_chunk_id: str | None = Field(default=None, description="Id de un fragmento recuperado; null si no hay evidencia")
    verified: bool | None = None  # lo llena Python, no Gemini
    page: int | None = None  # lo llena Python a partir del fragmento
    document: str | None = None


class MaterialContent(BaseModel):
    title: str
    items: list[MaterialItem] = Field(default_factory=list)
    key_ideas: list[str] = Field(default_factory=list, description="Solo infografía: 3 a 5 ideas")
    alt_text: str | None = None
    audio_script: str | None = None


# ---------- Eventos ----------

class AgentEventOut(BaseModel):
    tool: str
    status: Literal["ok", "error", "infeasible", "waiting", "pending_approval", "optimal", "feasible"]
    detail: str
    sources: list[str] = Field(default_factory=list)
    latency_ms: int | None = None
    via: Literal["function_calling", "backend"] = "backend"
