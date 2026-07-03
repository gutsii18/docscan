"""
main.py

Punto de entrada de DocScan AI. Mantenido deliberadamente mínimo: toda
la lógica de arranque (configuración de Qt, ícono, manejo de errores,
lanzamiento de la ventana) vive en app.py.

Ejecutar con: python3 main.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from app import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run(PROJECT_ROOT))
