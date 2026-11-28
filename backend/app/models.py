"""Modelo de datos (SQLite). Los nombres reales viven solo en `student_identity`."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def now() -> datetime:
    return datetime.now()


class Classroom(Base):
    __tablename__ = "classroom"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # p. ej. 3B
    name: Mapped[str] = mapped_column(String(40))  # «3.° B»
    course: Mapped[str] = mapped_column(String(60))
    shift: Mapped[str] = mapped_column(String(20), default="Mañana")
    students: Mapped[list[Student]] = relationship(back_populates="classroom", order_by="Student.code")
    sessions: Mapped[list[ClassSession]] = relationship(back_populates="classroom", order_by="ClassSession.exam_date.desc()")


class Student(Base):
    __tablename__ = "student"
    __table_args__ = (UniqueConstraint("classroom_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classroom.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(20))
    classroom: Mapped[Classroom] = relationship(back_populates="students")
    identity: Mapped[StudentIdentity | None] = relationship(uselist=False, cascade="all, delete-orphan")


class StudentIdentity(Base):
    """Código ↔ nombre. Solo en el backend: nunca viaja a Gemini ni al CSV."""
    __tablename__ = "student_identity"
    student_id: Mapped[int] = mapped_column(ForeignKey("student.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))


class ClassSession(Base):
    __tablename__ = "class_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classroom.id", ondelete="CASCADE"))
    topic: Mapped[str] = mapped_column(String(200))
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    exact_fractions: Mapped[bool] = mapped_column(Boolean, default=True)
    skipped_reinforcement: Mapped[bool] = mapped_column(Boolean, default=False)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    step_dates: Mapped[dict] = mapped_column(JSON, default=dict)  # paso -> fecha ISO en que se completó
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    classroom: Mapped[Classroom] = relationship(back_populates="sessions")
    skills: Mapped[list[Skill]] = relationship(order_by="Skill.order", cascade="all, delete-orphan")
    assessments: Mapped[list[Assessment]] = relationship(cascade="all, delete-orphan")


class Skill(Base):
    __tablename__ = "skill"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    order: Mapped[int] = mapped_column(Integer, default=0)


class Assessment(Base):
    __tablename__ = "assessment"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # baseline | followup
    date: Mapped[date | None] = mapped_column(Date, nullable=True)
    questions: Mapped[list[Question]] = relationship(order_by="Question.number", cascade="all, delete-orphan")
    sheets: Mapped[list[Sheet]] = relationship(cascade="all, delete-orphan", back_populates="assessment")


class Question(Base):
    __tablename__ = "question"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    prompt: Mapped[str] = mapped_column(Text, default="")
    answer: Mapped[str] = mapped_column(String(120))
    skill_code: Mapped[str] = mapped_column(String(40))
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    needs_teacher: Mapped[bool] = mapped_column(Boolean, default=False)


class Upload(Base):
    __tablename__ = "upload"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # exam | key | session_pdf | followup
    filename: Mapped[str] = mapped_column(String(200))
    path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    pages: Mapped[int] = mapped_column(Integer, default=1)
    group_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # seguimiento por grupo
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Chunk(Base):
    __tablename__ = "chunk"
    id: Mapped[int] = mapped_column(primary_key=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey("upload.id", ondelete="CASCADE"))
    chunk_id: Mapped[str] = mapped_column(String(200))
    document: Mapped[str] = mapped_column(String(200))
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class Sheet(Base):
    __tablename__ = "sheet"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"))
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload.id", ondelete="SET NULL"), nullable=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    student_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    assigned_by: Mapped[str] = mapped_column(String(10), default="qr")  # qr | manual | demo
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | read | sin_datos | rejected
    missing_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)  # ilegible | ausente | no_rindio
    overall_confidence: Mapped[str | None] = mapped_column(String(12), nullable=True)
    quality: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    image_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="gemini")  # gemini | demo_dataset
    assessment: Mapped[Assessment] = relationship(back_populates="sheets")
    responses: Mapped[list[Response]] = relationship(order_by="Response.question_number", cascade="all, delete-orphan")


class Response(Base):
    __tablename__ = "response"
    id: Mapped[int] = mapped_column(primary_key=True)
    sheet_id: Mapped[int] = mapped_column(ForeignKey("sheet.id", ondelete="CASCADE"))
    question_number: Mapped[int] = mapped_column(Integer)
    observed_answer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    observed_procedure: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_status: Mapped[str] = mapped_column(String(20), default="observed")
    confidence: Mapped[str] = mapped_column(String(12), default="Alta")
    procedure_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # código de error leído
    teacher_answer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    teacher_procedure_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    item_approved: Mapped[bool] = mapped_column(Boolean, default=False)

    @property
    def final_answer(self) -> str | None:
        return self.teacher_answer if self.teacher_answer is not None else self.observed_answer

    @property
    def final_error(self) -> str | None:
        return self.teacher_procedure_type or self.procedure_type

    @property
    def teacher_changed(self) -> bool:
        return self.teacher_answer is not None or self.teacher_procedure_type is not None


class Group(Base):
    __tablename__ = "group"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    index: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(20))
    reason_skill: Mapped[str | None] = mapped_column(String(40), nullable=True)
    members: Mapped[list[GroupMember]] = relationship(cascade="all, delete-orphan", order_by="GroupMember.student_code")


class GroupMember(Base):
    __tablename__ = "group_member"
    __table_args__ = (UniqueConstraint("session_id", "student_code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("group.id", ondelete="CASCADE"))
    session_id: Mapped[int] = mapped_column(Integer)
    student_code: Mapped[str] = mapped_column(String(20))


class Plan(Base):
    __tablename__ = "plan"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    class_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    label: Mapped[str] = mapped_column(String(80), default="Clase de refuerzo 1")
    request: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20))
    valid: Mapped[bool] = mapped_column(Boolean, default=True)  # se invalida si cambian los grupos
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Material(Base):
    __tablename__ = "material"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("group.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(Integer, default=1)
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content: Mapped[dict] = mapped_column(JSON)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    accessible: Mapped[bool] = mapped_column(Boolean, default=False)
    origin: Mapped[str] = mapped_column(String(20), default="gemini")  # gemini | manual | demo_dataset
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | approved
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Approval(Base):
    """Aprobaciones como eventos explícitos. Deshacer = marcar `undone_at`."""
    __tablename__ = "approval"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))  # reading | groups | material | followup_reading:<gid> | followup_results:<gid>
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AgentEvent(Base):
    __tablename__ = "agent_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("class_session.id", ondelete="CASCADE"), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=now)
    tool: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    via: Mapped[str] = mapped_column(String(20), default="backend")


class Exam(Base):
    """Exámenes creados desde «Crear examen»."""
    __tablename__ = "exam"
    id: Mapped[int] = mapped_column(primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classroom.id", ondelete="CASCADE"))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("class_session.id", ondelete="SET NULL"), nullable=True)
    topic: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # diagnostico | seguimiento | rezagados
    audience: Mapped[str] = mapped_column(String(80), default="Aula completa")
    difficulty: Mapped[str] = mapped_column(String(20), default="Mixta")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="Borrador")  # Borrador | Aprobado | Aplicado
    origin: Mapped[str] = mapped_column(String(20), default="gemini")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
