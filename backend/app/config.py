import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ARTEFACTOS = Path(os.environ.get("ARTIFACTS_DIR", RAIZ / "artifacts"))
# Contraseña compartida del panel. Vacía: sin restricción.
CLAVE_ACCESO = os.environ.get("CLAVE_ACCESO", "")
ORIGENES = os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
