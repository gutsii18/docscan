"""
utils/logger.py

Dos responsabilidades separadas:

1. setup_logger(): configura el logging estándar de Python para toda la
   aplicación (mensajes de depuración, info, warnings, errores) con salida
   simultánea a consola y a un archivo rotativo en logs/app.log.

2. ProcessingLogger: registra el resultado de cada imagen procesada
   (hora, archivo, resultado, tiempo empleado, error) en un CSV dentro de
   logs/, tal como pide la sección "Registro" del proyecto. Es independiente
   del logging estándar porque estos datos alimentan la tabla de resultados
   de la interfaz y deben poder leerse/exportarse fácilmente.
"""

from __future__ import annotations

import csv
import logging
import logging.handlers
import threading
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path


def setup_logger(
    logs_dir: Path,
    name: str = "docscan_ai",
    level: int = logging.INFO,
) -> logging.Logger:
    """
    Configura y devuelve el logger raíz de la aplicación.

    - Salida a consola (nivel INFO por defecto).
    - Salida a archivo rotativo logs/app.log (máx. 5 archivos de 2 MB).

    Se puede llamar varias veces de forma segura: no duplica handlers.
    """
    logs_dir.mkdir(parents=True, exist_ok=True)
    app_logger = logging.getLogger(name)

    if app_logger.handlers:
        # Ya configurado (p.ej. en tests o al recargar la GUI); no duplicar.
        return app_logger

    app_logger.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    app_logger.addHandler(console_handler)

    file_handler = logging.handlers.RotatingFileHandler(
        filename=logs_dir / "app.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    app_logger.addHandler(file_handler)

    app_logger.propagate = False
    return app_logger


class ProcessingResult(str, Enum):
    """Resultado de procesar una imagen individual."""

    SUCCESS = "OK"
    ERROR = "ERROR"
    SKIPPED = "OMITIDA"


@dataclass(slots=True)
class ProcessingLogEntry:
    """Una fila del registro de procesamiento por lotes."""

    timestamp: datetime
    filename: str
    result: ProcessingResult
    elapsed_seconds: float
    error_message: str = ""

    def to_row(self) -> list[str]:
        return [
            self.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            self.filename,
            self.result.value,
            f"{self.elapsed_seconds:.3f}",
            self.error_message,
        ]


class ProcessingLogger:
    """
    Registra en un CSV el resultado de cada imagen procesada durante
    un lote. Pensado para usarse desde múltiples hilos (el procesamiento
    corre en un worker thread aparte de la interfaz), por eso usa un lock.

    Uso típico:

        proc_logger = ProcessingLogger(logs_dir)
        proc_logger.start_session()
        ...
        proc_logger.log(filename, ProcessingResult.SUCCESS, elapsed=1.23)
        ...
        summary = proc_logger.summary()
    """

    CSV_HEADER = ["hora", "archivo", "resultado", "tiempo_segundos", "error"]

    def __init__(self, logs_dir: Path) -> None:
        self.logs_dir = Path(logs_dir)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._csv_path: Path | None = None
        self._entries: list[ProcessingLogEntry] = []
        self._app_logger = logging.getLogger("docscan_ai")

    def start_session(self) -> Path:
        """
        Inicia una nueva sesión de procesamiento por lotes, creando un
        archivo CSV nuevo con timestamp en el nombre. Devuelve la ruta
        del CSV creado.
        """
        with self._lock:
            session_name = datetime.now().strftime("batch_%Y%m%d_%H%M%S.csv")
            self._csv_path = self.logs_dir / session_name
            self._entries = []
            with self._csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(self.CSV_HEADER)
        self._app_logger.info("Nueva sesión de procesamiento: %s", self._csv_path)
        return self._csv_path

    def log(
        self,
        filename: str,
        result: ProcessingResult,
        elapsed_seconds: float,
        error_message: str = "",
    ) -> None:
        """Registra el resultado de una imagen y lo añade al CSV inmediatamente."""
        if self._csv_path is None:
            self.start_session()

        entry = ProcessingLogEntry(
            timestamp=datetime.now(),
            filename=filename,
            result=result,
            elapsed_seconds=elapsed_seconds,
            error_message=error_message,
        )

        with self._lock:
            self._entries.append(entry)
            assert self._csv_path is not None
            with self._csv_path.open("a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(entry.to_row())

        if result == ProcessingResult.ERROR:
            self._app_logger.error("Error procesando %s: %s", filename, error_message)
        else:
            self._app_logger.debug(
                "Procesada %s (%s) en %.3fs", filename, result.value, elapsed_seconds
            )

    def summary(self) -> dict[str, int]:
        """Devuelve conteos de éxitos, errores y omitidas de la sesión actual."""
        with self._lock:
            counts = {"total": len(self._entries), "ok": 0, "error": 0, "omitida": 0}
            for entry in self._entries:
                if entry.result == ProcessingResult.SUCCESS:
                    counts["ok"] += 1
                elif entry.result == ProcessingResult.ERROR:
                    counts["error"] += 1
                else:
                    counts["omitida"] += 1
            return counts

    @property
    def csv_path(self) -> Path | None:
        return self._csv_path
