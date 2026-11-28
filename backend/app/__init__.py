"""AulaPlan backend. El paquete aulaplan_agent vive en la raíz del monorepo."""
import sys
from pathlib import Path

_REPO = str(Path(__file__).resolve().parent.parent.parent)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
