"""Carga (o recarga) el dataset de demo. Borra la BD y el almacenamiento locales.

Uso: python scripts/seed_demo.py   (desde la raíz, con el entorno del backend activo)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import seed  # noqa: E402

if __name__ == "__main__":
    seed.run(reset=True)
    print("Dataset de demo cargado en", seed.settings.database_url)
