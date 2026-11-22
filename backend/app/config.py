import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ARTEFACTOS = Path(os.environ.get("ARTIFACTS_DIR", RAIZ / "artifacts"))
ORIGENES = os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
