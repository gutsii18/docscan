"""
gui/worker.py

Adaptador entre `processing.BatchProcessor` (que usa `threading` puro y
callbacks de Python normales) y la interfaz PySide6 (que necesita
señales Qt para actualizar widgets de forma segura entre hilos).

Por qué esto es seguro entre hilos: los callbacks de `BatchProcessor` se
ejecutan en un hilo `threading.Thread` en segundo plano. Emitir una señal
Qt (`self.progress.emit(...)`) desde ese hilo es seguro: Qt detecta que
el objeto receptor (`BatchWorker`, creado en el hilo principal) vive en
otro hilo y automáticamente encola la entrega de la señal como una
`QueuedConnection`, que se procesa en el hilo principal. Por eso los
slots conectados a estas señales SÍ pueden tocar widgets directamente.

Este módulo no contiene lógica de procesamiento de imágenes (eso vive en
`processing/`); su única responsabilidad es la traducción de callbacks a
señales.
"""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from config.settings import ProcessingConfig
from gui.image_utils import cv2_to_qpixmap
from processing.batch_processor import BatchAnalysis, BatchProcessor, BatchProgress, BatchSummary

PREVIEW_THUMBNAIL_SIZE = 380


class BatchWorker(QObject):
    """
    Envuelve un `BatchProcessor` y expone su actividad como señales Qt.

    Una instancia se crea una vez por sesión de la ventana principal y se
    reutiliza entre corridas de análisis/procesamiento.
    """

    analysis_ready = Signal(BatchAnalysis)
    analysis_error = Signal(str)

    progress_updated = Signal(BatchProgress)
    preview_updated = Signal(object, object)  # QPixmap antes, QPixmap después
    batch_finished = Signal(BatchSummary)

    def __init__(self, logs_dir: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._logs_dir = logs_dir
        self._batch_processor: BatchProcessor | None = None

    # ------------------------------------------------------------------
    # Análisis de carpeta
    # ------------------------------------------------------------------

    def analyze_folder_async(self, input_dir: Path, config: ProcessingConfig) -> None:
        """Analiza la carpeta en un hilo separado para no bloquear la interfaz."""

        def _run() -> None:
            try:
                processor = BatchProcessor(config, self._logs_dir)
                analysis = processor.analyze_folder(input_dir)
                self.analysis_ready.emit(analysis)
            except Exception as exc:  # noqa: BLE001 - cualquier fallo debe llegar a la UI, no perderse
                self.analysis_error.emit(str(exc))

        threading.Thread(target=_run, name="docscan-analyze-worker", daemon=True).start()

    # ------------------------------------------------------------------
    # Procesamiento por lotes
    # ------------------------------------------------------------------

    def start_processing(self, input_dir: Path, output_dir: Path, config: ProcessingConfig) -> None:
        """Inicia el procesamiento del lote en segundo plano."""
        self._batch_processor = BatchProcessor(config, self._logs_dir)

        self._batch_processor.process_folder_async(
            input_dir,
            output_dir,
            progress_callback=self._on_progress,
            preview_callback=self._on_preview,
            on_complete=self._on_complete,
        )

    def cancel(self) -> None:
        if self._batch_processor is not None:
            self._batch_processor.cancel()

    # ------------------------------------------------------------------
    # Callbacks (ejecutados en el hilo en segundo plano; ver docstring del módulo)
    # ------------------------------------------------------------------

    def _on_progress(self, progress: BatchProgress) -> None:
        self.progress_updated.emit(progress)

    def _on_preview(self, before_thumb, after_thumb) -> None:
        before_pixmap = cv2_to_qpixmap(before_thumb, max_size=PREVIEW_THUMBNAIL_SIZE)
        after_pixmap = cv2_to_qpixmap(after_thumb, max_size=PREVIEW_THUMBNAIL_SIZE)
        self.preview_updated.emit(before_pixmap, after_pixmap)

    def _on_complete(self, summary: BatchSummary) -> None:
        self.batch_finished.emit(summary)
