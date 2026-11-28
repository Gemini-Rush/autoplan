from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{BACKEND_DIR / 'aulaplan.db'}"
    storage_dir: Path = BACKEND_DIR / "storage"
    cors_origins: list[str] = ["http://localhost:4200"]
    agent_mode: str = "local"  # local | remote (Agent Platform, por comprobar)
    remote_agent_url: str | None = None
    max_upload_mb: int = 20
    gemini_api_key: str | None = None  # se lee también desde GEMINI_API_KEY del entorno


settings = Settings()

# aulaplan_agent lee la clave desde el entorno: si vino solo en backend/.env, la exportamos aquí.
if settings.gemini_api_key and not os.getenv("GEMINI_API_KEY"):
    os.environ["GEMINI_API_KEY"] = settings.gemini_api_key
