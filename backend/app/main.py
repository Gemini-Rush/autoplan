"""AulaPlan API (FastAPI). Servidor sin estado: el estado vive en SQLite."""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import REPO_DIR, settings

if str(REPO_DIR) not in sys.path:  # el paquete aulaplan_agent vive en la raíz del monorepo
    sys.path.insert(0, str(REPO_DIR))

from app.api import classrooms, exams, followup, groups, materials, plan, sessions, summary  # noqa: E402
from app.db import init_db  # noqa: E402


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


app = FastAPI(title="AulaPlan API", version="0.1.0", lifespan=lifespan,
              description="Gemini interpreta, recupera y redacta. El código verifica, calcula y optimiza. El docente aprueba.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Content-Disposition"])

for r in (classrooms.router, sessions.router, groups.router, plan.router, materials.router, followup.router,
          summary.router, exams.router):
    app.include_router(r, prefix="/api")
