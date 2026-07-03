"""
processing/batch_processor.py

Motor de procesamiento por lotes: recorre una carpeta de origen, procesa
cada imagen soportada con `DocumentProcessor` (módulo 2), y guarda el
resultado en la carpeta de destino.

Decisiones de diseño clave (según los requisitos del proyecto):

- Procesa las imágenes UNA POR UNA (no las carga todas en memoria),
  para funcionar bien en equipos modestos (p.ej. 8 GB de RAM).
- Corre en un hilo (`threading`) separado del hilo de interfaz mediante
  `process_folder_async`, para no bloquear la GUI durante lotes de
  cientos/miles de imágenes. Se usa threading y no multiprocessing porque
  OpenCV/NumPy liberan el GIL durante la mayor parte del trabajo pesado,
  y threading simplifica compartir el estado de progreso y la cancelación
  con la interfaz (evita la serialización/IPC que exigiría multiprocessing).
- Un error en una imagen se registra y el lote CONTINÚA con la siguiente
  (nunca se detiene por completo), tal como pide el proyecto.
- Reporta progreso incremental vía callback: útil para que la GUI (módulo 4)
  actualice barra de progreso, contador, tiempo restante estimado, etc.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from config.settings import SUPPORTED_INPUT_EXTENSIONS, ProcessingConfig
from processing.exceptions import ImageSaveError
from processing.io_utils import safe_imwrite
from processing.pipeline import DocumentProcessor
from utils.logger import ProcessingLogger, ProcessingResult

logger = logging.getLogger("docscan_ai")


@dataclass(slots=True)
class BatchAnalysis:
    """Resultado de analizar una carpeta antes de procesarla (botón 'Analizar carpeta')."""

    total_files_found: int
    supported_files: list[Path]
    ignored_files: list[Path]

    @property
    def supported_count(self) -> int:
        return len(self.supported_files)

    @property
    def ignored_count(self) -> int:
        return len(self.ignored_files)


@dataclass(slots=True)
class BatchProgress:
    """Snapshot del progreso del lote, entregado tras procesar cada imagen."""

    current_index: int  # 1-indexado
    total: int
    current_filename: str
    percent: float
    processed_ok: int
    processed_error: int
    elapsed_seconds: float
    estimated_remaining_seconds: float | None
    last_warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class BatchSummary:
    """Resultado final al terminar (o cancelar) un lote."""

    total: int
    processed_ok: int
    processed_error: int
    skipped_by_cancel: int
    elapsed_seconds: float
    csv_log_path: Path | None
    was_cancelled: bool


ProgressCallback = Callable[[BatchProgress], None]
CompletionCallback = Callable[[BatchSummary], None]
PreviewCallback = Callable[["object", "object"], None]  # (miniatura_antes, miniatura_despues) como np.ndarray


def _make_thumbnail(image, max_dimension: int = 400):
    """Genera una miniatura pequeña para vista previa, sin retener la imagen completa."""
    import cv2  # import local: solo se usa si hay preview_callback

    height, width = image.shape[:2]
    longest_side = max(height, width)
    if longest_side <= max_dimension:
        return image.copy()
    scale = max_dimension / longest_side
    new_size = (int(width * scale), int(height * scale))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


class BatchProcessor:
    """
    Orquesta el procesamiento por lotes de una carpeta completa.

    Uso típico (síncrono, bloqueante — para scripts o pruebas):

        batch = BatchProcessor(config, logs_dir)
        analysis = batch.analyze_folder(input_dir)
        summary = batch.process_folder(input_dir, output_dir, progress_callback=...)

    Uso típico desde una interfaz gráfica (no bloqueante):

        thread = batch.process_folder_async(
            input_dir, output_dir,
            progress_callback=..., on_complete=...,
        )
        # más tarde, si el usuario pulsa "Cancelar":
        batch.cancel()
    """

    def __init__(self, config: ProcessingConfig, logs_dir: Path) -> None:
        self.config = config
        self.processing_logger = ProcessingLogger(logs_dir)
        self._processor = DocumentProcessor(config)
        self._cancel_event = threading.Event()

    # ------------------------------------------------------------------
    # Análisis previo (botón "Analizar carpeta")
    # ------------------------------------------------------------------

    def analyze_folder(self, input_dir: Path, recursive: bool = False) -> BatchAnalysis:
        """
        Recorre `input_dir` sin procesar nada, y clasifica los archivos
        en soportados/ignorados. Permite mostrarle al usuario cuántas
        imágenes se van a procesar antes de arrancar el lote.
        """
        all_files = self._iter_files(input_dir, recursive)

        supported: list[Path] = []
        ignored: list[Path] = []
        for path in all_files:
            if path.suffix.lower() in SUPPORTED_INPUT_EXTENSIONS:
                supported.append(path)
            else:
                ignored.append(path)

        supported.sort()
        ignored.sort()

        return BatchAnalysis(
            total_files_found=len(supported) + len(ignored),
            supported_files=supported,
            ignored_files=ignored,
        )

    # ------------------------------------------------------------------
    # Procesamiento
    # ------------------------------------------------------------------

    def cancel(self) -> None:
        """Solicita la cancelación del lote en curso. Termina la imagen actual y se detiene."""
        self._cancel_event.set()
        logger.info("Cancelación de lote solicitada por el usuario.")

    def process_folder(
        self,
        input_dir: Path,
        output_dir: Path,
        progress_callback: ProgressCallback | None = None,
        preview_callback: PreviewCallback | None = None,
        recursive: bool = False,
    ) -> BatchSummary:
        """
        Procesa todas las imágenes soportadas de `input_dir` y guarda los
        resultados en `output_dir`. Llamada síncrona (bloqueante); para no
        bloquear una interfaz gráfica, usar `process_folder_async`.

        `preview_callback`, si se provee, se llama tras cada imagen
        procesada con éxito con dos miniaturas pequeñas (antes/después,
        ya redimensionadas) pensadas para alimentar una vista previa en
        vivo en la interfaz. Es opcional y no afecta el uso de memoria
        del resto del lote: las miniaturas se generan y se descartan
        imagen por imagen, igual que las imágenes completas.
        """
        self._cancel_event.clear()
        output_dir.mkdir(parents=True, exist_ok=True)

        analysis = self.analyze_folder(input_dir, recursive=recursive)
        files = analysis.supported_files
        total = len(files)

        self.processing_logger.start_session()
        start_time = time.perf_counter()
        elapsed_samples: list[float] = []
        processed_ok = 0
        processed_error = 0
        was_cancelled = False

        for index, file_path in enumerate(files, start=1):
            if self._cancel_event.is_set():
                was_cancelled = True
                logger.info("Lote cancelado en el archivo %d/%d.", index, total)
                break

            file_start = time.perf_counter()
            warnings: list[str] = []

            result = self._processor.process_image(file_path)

            if result.success:
                try:
                    out_path = output_dir / file_path.stem
                    safe_imwrite(
                        result.final_image,
                        out_path,
                        self.config.output_format,
                        self.config.jpeg_quality,
                    )
                    processed_ok += 1
                    warnings = result.warnings

                    if preview_callback is not None:
                        try:
                            preview_callback(
                                _make_thumbnail(result.original_image),
                                _make_thumbnail(result.final_image),
                            )
                        except Exception as exc:  # noqa: BLE001
                            logger.debug("preview_callback falló (no afecta el lote): %s", exc)

                    self.processing_logger.log(
                        filename=file_path.name,
                        result=ProcessingResult.SUCCESS,
                        elapsed_seconds=time.perf_counter() - file_start,
                        error_message="; ".join(warnings) if warnings else "",
                    )
                except ImageSaveError as exc:
                    processed_error += 1
                    self.processing_logger.log(
                        filename=file_path.name,
                        result=ProcessingResult.ERROR,
                        elapsed_seconds=time.perf_counter() - file_start,
                        error_message=str(exc),
                    )
            else:
                processed_error += 1
                self.processing_logger.log(
                    filename=file_path.name,
                    result=ProcessingResult.ERROR,
                    elapsed_seconds=time.perf_counter() - file_start,
                    error_message=result.error_message,
                )

            # `result` (y sus imágenes NumPy) queda fuera de alcance aquí y
            # se libera antes de pasar a la siguiente imagen: así nunca hay
            # más de una imagen completa en memoria a la vez.
            file_elapsed = time.perf_counter() - file_start
            elapsed_samples.append(file_elapsed)

            if progress_callback is not None:
                progress_callback(
                    self._build_progress(
                        index=index,
                        total=total,
                        filename=file_path.name,
                        processed_ok=processed_ok,
                        processed_error=processed_error,
                        start_time=start_time,
                        elapsed_samples=elapsed_samples,
                        warnings=warnings,
                    )
                )

        total_elapsed = time.perf_counter() - start_time
        summary = BatchSummary(
            total=total,
            processed_ok=processed_ok,
            processed_error=processed_error,
            skipped_by_cancel=total - processed_ok - processed_error,
            elapsed_seconds=total_elapsed,
            csv_log_path=self.processing_logger.csv_path,
            was_cancelled=was_cancelled,
        )
        logger.info(
            "Lote finalizado: %d OK, %d con error, %d omitidas, %.1fs.",
            summary.processed_ok,
            summary.processed_error,
            summary.skipped_by_cancel,
            summary.elapsed_seconds,
        )
        return summary

    def process_folder_async(
        self,
        input_dir: Path,
        output_dir: Path,
        progress_callback: ProgressCallback | None = None,
        preview_callback: PreviewCallback | None = None,
        on_complete: CompletionCallback | None = None,
        recursive: bool = False,
    ) -> threading.Thread:
        """
        Igual que `process_folder`, pero ejecutado en un hilo en segundo
        plano; devuelve inmediatamente el objeto `threading.Thread` ya
        iniciado. Pensado para llamarse desde la interfaz gráfica.

        Nota para el módulo de GUI (PySide6): `progress_callback` y
        `on_complete` se ejecutan DESDE EL HILO EN SEGUNDO PLANO, no desde
        el hilo de la interfaz. Qt no permite tocar widgets directamente
        desde otro hilo, así que esos callbacks deben limitarse a emitir
        una señal Qt (thread-safe) en vez de actualizar la UI directamente.
        """

        def _run() -> None:
            summary = self.process_folder(
                input_dir,
                output_dir,
                progress_callback=progress_callback,
                preview_callback=preview_callback,
                recursive=recursive,
            )
            if on_complete is not None:
                on_complete(summary)

        thread = threading.Thread(target=_run, name="docscan-batch-worker", daemon=True)
        thread.start()
        return thread

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------

    @staticmethod
    def _iter_files(input_dir: Path, recursive: bool) -> Iterable[Path]:
        if not input_dir.exists() or not input_dir.is_dir():
            logger.warning("La carpeta de origen no existe o no es una carpeta: %s", input_dir)
            return []
        iterator = input_dir.rglob("*") if recursive else input_dir.iterdir()
        return [p for p in iterator if p.is_file()]

    @staticmethod
    def _build_progress(
        index: int,
        total: int,
        filename: str,
        processed_ok: int,
        processed_error: int,
        start_time: float,
        elapsed_samples: list[float],
        warnings: list[str],
    ) -> BatchProgress:
        elapsed_seconds = time.perf_counter() - start_time
        average_per_file = sum(elapsed_samples) / len(elapsed_samples)
        remaining_files = total - index
        estimated_remaining = average_per_file * remaining_files if remaining_files > 0 else 0.0

        return BatchProgress(
            current_index=index,
            total=total,
            current_filename=filename,
            percent=(index / total * 100.0) if total > 0 else 100.0,
            processed_ok=processed_ok,
            processed_error=processed_error,
            elapsed_seconds=elapsed_seconds,
            estimated_remaining_seconds=estimated_remaining,
            last_warnings=warnings,
        )
