"""
gui/main_window.py

Ventana principal de DocScan AI. Responsabilidad: construir el layout de
la interfaz, leer/escribir la configuración desde los widgets, y
reaccionar a las señales de `BatchWorker` (progreso, vista previa,
finalización). No contiene lógica de procesamiento de imágenes — eso
vive enteramente en `processing/`.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QAction, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from config.settings import OutputFormat, ProcessingConfig, load_config, save_config
from processing.batch_processor import BatchAnalysis, BatchProgress, BatchSummary
from gui.widgets import StatCard
from gui.worker import BatchWorker

# (etiqueta visible, nombre del atributo en ProcessingConfig)
PROCESSING_OPTIONS: list[tuple[str, str]] = [
    ("Corrección automática de perspectiva", "perspective_correction"),
    ("Recorte automático", "auto_crop"),
    ("Eliminación de fondo", "background_removal"),
    ("Ajuste automático de brillo", "auto_brightness"),
    ("Ajuste automático de contraste", "auto_contrast"),
    ("Eliminación de ruido", "denoise"),
    ("Mejora de nitidez", "sharpen"),
    ("Rotación automática", "auto_rotate"),
    ("Conversión a blanco y negro", "convert_to_grayscale"),
    ("Mantener color original", "keep_original_color"),
]

# (etiqueta visible, nombre del atributo en ProcessingConfig)
LEVEL_SLIDERS: list[tuple[str, str]] = [
    ("Nitidez", "sharpness_level"),
    ("Reducción de ruido", "denoise_level"),
    ("Contraste", "contrast_level"),
    ("Brillo", "brightness_level"),
]


def format_seconds(seconds: float | None) -> str:
    """Formatea segundos como m:ss para mostrar el tiempo restante estimado."""
    if seconds is None or seconds < 0:
        return "--:--"
    total = int(round(seconds))
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


class MainWindow(QMainWindow):
    def __init__(self, project_root: Path) -> None:
        super().__init__()
        self.project_root = project_root
        self.logs_dir = project_root / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)

        self.setWindowTitle("DocScan AI — Mejora de fotografías de documentos")
        self.setMinimumSize(1180, 760)

        self.config: ProcessingConfig = load_config()
        self._analysis: BatchAnalysis | None = None
        self._is_processing = False

        self.worker = BatchWorker(self.logs_dir)
        self._connect_worker_signals()

        self._build_ui()
        self._build_menu_bar()
        self._apply_config_to_widgets()
        self._update_button_states()

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Listo. Selecciona una carpeta de origen para comenzar.")

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(18, 18, 18, 18)
        root_layout.setSpacing(14)

        root_layout.addWidget(self._build_folders_group())

        middle_layout = QHBoxLayout()
        middle_layout.setSpacing(14)
        middle_layout.addWidget(self._build_options_group(), stretch=2)
        middle_layout.addWidget(self._build_levels_group(), stretch=2)
        middle_layout.addWidget(self._build_preview_group(), stretch=3)
        root_layout.addLayout(middle_layout, stretch=1)

        root_layout.addWidget(self._build_actions_group())
        root_layout.addWidget(self._build_progress_group())

    def _build_folders_group(self) -> QGroupBox:
        group = QGroupBox("Carpetas")
        layout = QGridLayout(group)
        layout.setColumnStretch(1, 1)

        self.source_edit = QLineEdit()
        self.source_edit.setReadOnly(True)
        self.source_edit.setPlaceholderText("Selecciona la carpeta con las fotografías a procesar...")
        source_button = QPushButton("Examinar...")
        source_button.clicked.connect(self._on_browse_source)

        self.dest_edit = QLineEdit()
        self.dest_edit.setReadOnly(True)
        self.dest_edit.setPlaceholderText("Selecciona dónde guardar los documentos procesados...")
        dest_button = QPushButton("Examinar...")
        dest_button.clicked.connect(self._on_browse_dest)

        layout.addWidget(QLabel("Origen:"), 0, 0)
        layout.addWidget(self.source_edit, 0, 1)
        layout.addWidget(source_button, 0, 2)

        layout.addWidget(QLabel("Destino:"), 1, 0)
        layout.addWidget(self.dest_edit, 1, 1)
        layout.addWidget(dest_button, 1, 2)

        return group

    def _build_options_group(self) -> QGroupBox:
        group = QGroupBox("Opciones de procesamiento")
        layout = QVBoxLayout(group)
        layout.setSpacing(4)

        self.option_checkboxes: dict[str, QCheckBox] = {}
        for label, attr_name in PROCESSING_OPTIONS:
            checkbox = QCheckBox(label)
            checkbox.toggled.connect(self._make_option_handler(attr_name))
            layout.addWidget(checkbox)
            self.option_checkboxes[attr_name] = checkbox

        layout.addStretch(1)
        return group

    def _build_levels_group(self) -> QGroupBox:
        group = QGroupBox("Ajustes")
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        self.level_sliders: dict[str, QSlider] = {}
        self.level_value_labels: dict[str, QLabel] = {}

        for label, attr_name in LEVEL_SLIDERS:
            row = QHBoxLayout()
            name_label = QLabel(label)
            name_label.setMinimumWidth(110)

            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.valueChanged.connect(self._make_level_handler(attr_name))

            value_label = QLabel("50")
            value_label.setMinimumWidth(28)
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight)

            row.addWidget(name_label)
            row.addWidget(slider, stretch=1)
            row.addWidget(value_label)
            layout.addLayout(row)

            self.level_sliders[attr_name] = slider
            self.level_value_labels[attr_name] = value_label

        layout.addSpacing(6)

        format_label = QLabel("Formato de salida")
        format_label.setProperty("role", "secondary")
        layout.addWidget(format_label)

        format_row = QHBoxLayout()
        self.format_buttons: dict[str, QPushButton] = {}
        for fmt in ("jpg", "png", "tiff"):
            btn = QPushButton(fmt.upper())
            btn.setCheckable(True)
            btn.clicked.connect(self._make_format_handler(fmt))
            format_row.addWidget(btn)
            self.format_buttons[fmt] = btn
        layout.addLayout(format_row)

        layout.addStretch(1)
        return group

    def _build_preview_group(self) -> QGroupBox:
        group = QGroupBox("Vista previa (antes / después)")
        layout = QHBoxLayout(group)

        self.preview_before_label, before_container = self._make_preview_slot("Antes")
        self.preview_after_label, after_container = self._make_preview_slot("Después")

        layout.addWidget(before_container)
        layout.addWidget(after_container)
        return group

    def _make_preview_slot(self, caption: str) -> tuple[QLabel, QWidget]:
        container = QFrame()
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(4)

        image_frame = QFrame()
        image_frame.setObjectName("previewFrame")
        image_frame.setMinimumSize(200, 220)
        frame_layout = QVBoxLayout(image_frame)
        frame_layout.setContentsMargins(4, 4, 4, 4)

        image_label = QLabel("Sin imagen aún")
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image_label.setProperty("role", "secondary")
        image_label.setScaledContents(False)
        frame_layout.addWidget(image_label)

        caption_label = QLabel(caption)
        caption_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        caption_label.setProperty("role", "secondary")

        container_layout.addWidget(image_frame, stretch=1)
        container_layout.addWidget(caption_label)

        return image_label, container

    def _build_actions_group(self) -> QWidget:
        row = QHBoxLayout()
        row.setSpacing(10)

        self.analyze_button = QPushButton("Analizar carpeta")
        self.analyze_button.clicked.connect(self._on_analyze_clicked)

        self.process_button = QPushButton("Procesar")
        self.process_button.setProperty("role", "primary")
        self.process_button.clicked.connect(self._on_process_clicked)

        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.setProperty("role", "danger")
        self.cancel_button.clicked.connect(self._on_cancel_clicked)

        self.analysis_summary_label = QLabel("")
        self.analysis_summary_label.setProperty("role", "secondary")

        row.addWidget(self.analyze_button)
        row.addWidget(self.process_button)
        row.addWidget(self.cancel_button)
        row.addWidget(self.analysis_summary_label, stretch=1)

        container = QWidget()
        container.setLayout(row)
        return container

    def _build_progress_group(self) -> QGroupBox:
        group = QGroupBox("Progreso")
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        self.current_file_label = QLabel("—")
        self.current_file_label.setProperty("role", "secondary")
        layout.addWidget(self.current_file_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        layout.addWidget(self.progress_bar)

        stats_row = QHBoxLayout()
        self.stat_processed = StatCard("Procesadas")
        self.stat_errors = StatCard("Con error", is_error=True)
        self.stat_remaining = StatCard("Restantes")
        self.stat_time = StatCard("Tiempo restante", initial_value="--:--")
        for card in (self.stat_processed, self.stat_errors, self.stat_remaining, self.stat_time):
            stats_row.addWidget(card)
        layout.addLayout(stats_row)

        return group

    def _build_menu_bar(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&Archivo")

        open_output_action = QAction("Abrir carpeta de destino", self)
        open_output_action.triggered.connect(self._on_open_output_folder)
        file_menu.addAction(open_output_action)

        file_menu.addSeparator()

        exit_action = QAction("Salir", self)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = menu_bar.addMenu("A&yuda")

        about_action = QAction("Acerca de DocScan AI", self)
        about_action.triggered.connect(self._on_show_about)
        help_menu.addAction(about_action)

    def _on_open_output_folder(self) -> None:
        dest = self.dest_edit.text().strip()
        if not dest:
            QMessageBox.information(self, "Sin carpeta de destino", "Aún no has seleccionado una carpeta de destino.")
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(dest))

    def _on_show_about(self) -> None:
        QMessageBox.about(
            self,
            "Acerca de DocScan AI",
            "<b>DocScan AI</b><br>"
            "Convierte fotografías de documentos en escaneos limpios, por lotes.<br><br>"
            "Corrección de perspectiva, recorte, eliminación de fondo y sombras, "
            "reducción de ruido, ajuste de brillo/contraste y nitidez — "
            "todo de forma automática y local, sin conexión a internet.",
        )

    # ------------------------------------------------------------------
    # Sincronización widgets <-> ProcessingConfig
    # ------------------------------------------------------------------

    def _apply_config_to_widgets(self) -> None:
        for attr_name, checkbox in self.option_checkboxes.items():
            checkbox.blockSignals(True)
            checkbox.setChecked(getattr(self.config, attr_name))
            checkbox.blockSignals(False)

        for attr_name, slider in self.level_sliders.items():
            value = getattr(self.config, attr_name)
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
            self.level_value_labels[attr_name].setText(str(value))

        for fmt, button in self.format_buttons.items():
            button.blockSignals(True)
            button.setChecked(fmt == self.config.output_format.value)
            button.blockSignals(False)

    def _make_option_handler(self, attr_name: str):
        def handler(checked: bool) -> None:
            setattr(self.config, attr_name, checked)

            # Blanco y negro y "mantener color" son conceptualmente excluyentes.
            if attr_name == "convert_to_grayscale" and checked:
                self.option_checkboxes["keep_original_color"].setChecked(False)
            elif attr_name == "keep_original_color" and checked:
                self.option_checkboxes["convert_to_grayscale"].setChecked(False)

        return handler

    def _make_level_handler(self, attr_name: str):
        def handler(value: int) -> None:
            setattr(self.config, attr_name, value)
            self.level_value_labels[attr_name].setText(str(value))

        return handler

    def _make_format_handler(self, fmt: str):
        def handler(checked: bool) -> None:
            if not checked:
                # Evita quedar sin ningún formato seleccionado.
                self.format_buttons[fmt].setChecked(True)
                return

            self.config.output_format = OutputFormat(fmt)
            for other_fmt, button in self.format_buttons.items():
                if other_fmt != fmt:
                    button.blockSignals(True)
                    button.setChecked(False)
                    button.blockSignals(False)

        return handler

    # ------------------------------------------------------------------
    # Selección de carpetas
    # ------------------------------------------------------------------

    def _on_browse_source(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Selecciona la carpeta de origen")
        if directory:
            self.source_edit.setText(directory)
            self._analysis = None
            self.analysis_summary_label.setText("")
            self._update_button_states()

    def _on_browse_dest(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Selecciona la carpeta de destino")
        if directory:
            self.dest_edit.setText(directory)
            self._update_button_states()

    # ------------------------------------------------------------------
    # Botones principales
    # ------------------------------------------------------------------

    def _on_analyze_clicked(self) -> None:
        source = self.source_edit.text().strip()
        if not source:
            QMessageBox.warning(self, "Falta la carpeta de origen", "Selecciona primero una carpeta de origen.")
            return

        self.analyze_button.setEnabled(False)
        self.statusBar().showMessage("Analizando carpeta...")
        self.worker.analyze_folder_async(Path(source), self.config)

    def _on_process_clicked(self) -> None:
        source = self.source_edit.text().strip()
        dest = self.dest_edit.text().strip()

        if not source or not dest:
            QMessageBox.warning(
                self, "Faltan carpetas", "Selecciona la carpeta de origen y la carpeta de destino."
            )
            return

        if self._analysis is None or self._analysis.supported_count == 0:
            QMessageBox.warning(
                self,
                "Sin imágenes para procesar",
                "Analiza la carpeta primero y verifica que contenga imágenes compatibles.",
            )
            return

        self._is_processing = True
        self._update_button_states()
        self._reset_progress_widgets(total=self._analysis.supported_count)
        self.statusBar().showMessage("Procesando lote...")

        save_config(self.config)  # persistimos las preferencias antes de arrancar
        self.worker.start_processing(Path(source), Path(dest), self.config)

    def _on_cancel_clicked(self) -> None:
        self.worker.cancel()
        self.cancel_button.setEnabled(False)
        self.statusBar().showMessage("Cancelando... terminando la imagen actual.")

    # ------------------------------------------------------------------
    # Señales del worker
    # ------------------------------------------------------------------

    def _connect_worker_signals(self) -> None:
        self.worker.analysis_ready.connect(self._on_analysis_ready)
        self.worker.analysis_error.connect(self._on_analysis_error)
        self.worker.progress_updated.connect(self._on_progress_updated)
        self.worker.preview_updated.connect(self._on_preview_updated)
        self.worker.batch_finished.connect(self._on_batch_finished)

    @Slot(BatchAnalysis)
    def _on_analysis_ready(self, analysis: BatchAnalysis) -> None:
        self._analysis = analysis
        self.analyze_button.setEnabled(True)

        if analysis.supported_count == 0:
            self.analysis_summary_label.setText("No se encontraron imágenes compatibles en esta carpeta.")
        else:
            ignored_note = f" ({analysis.ignored_count} archivo(s) ignorado(s))" if analysis.ignored_count else ""
            self.analysis_summary_label.setText(
                f"{analysis.supported_count} imagen(es) lista(s) para procesar.{ignored_note}"
            )

        self.statusBar().showMessage("Análisis completado.")
        self._update_button_states()

    @Slot(str)
    def _on_analysis_error(self, message: str) -> None:
        self.analyze_button.setEnabled(True)
        self.statusBar().showMessage("Error al analizar la carpeta.")
        QMessageBox.critical(self, "Error al analizar", message)

    @Slot(BatchProgress)
    def _on_progress_updated(self, progress: BatchProgress) -> None:
        self.progress_bar.setValue(int(progress.percent))
        self.current_file_label.setText(f"Procesando: {progress.current_filename}")
        self.stat_processed.set_value(str(progress.processed_ok))
        self.stat_errors.set_value(str(progress.processed_error))
        remaining = max(progress.total - progress.current_index, 0)
        self.stat_remaining.set_value(str(remaining))
        self.stat_time.set_value(format_seconds(progress.estimated_remaining_seconds))

    @Slot(QPixmap, QPixmap)
    def _on_preview_updated(self, before: QPixmap, after: QPixmap) -> None:
        self.preview_before_label.setPixmap(before)
        self.preview_before_label.setText("")
        self.preview_after_label.setPixmap(after)
        self.preview_after_label.setText("")

    @Slot(BatchSummary)
    def _on_batch_finished(self, summary: BatchSummary) -> None:
        self._is_processing = False
        self._update_button_states()
        if not summary.was_cancelled:
            self.progress_bar.setValue(100)

        status = "cancelado" if summary.was_cancelled else "completado"
        self.current_file_label.setText(f"Lote {status}.")
        self.statusBar().showMessage(
            f"Lote {status}: {summary.processed_ok} OK, {summary.processed_error} con error."
        )

        message = (
            f"Total: {summary.total}\n"
            f"Procesadas correctamente: {summary.processed_ok}\n"
            f"Con error: {summary.processed_error}\n"
            f"Omitidas por cancelación: {summary.skipped_by_cancel}\n"
            f"Tiempo total: {format_seconds(summary.elapsed_seconds)}\n"
        )
        if summary.csv_log_path is not None:
            message += f"\nRegistro detallado: {summary.csv_log_path}"

        QMessageBox.information(self, f"Lote {status}", message)

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    def _reset_progress_widgets(self, total: int) -> None:
        self.progress_bar.setValue(0)
        self.current_file_label.setText("Iniciando...")
        self.stat_processed.set_value("0")
        self.stat_errors.set_value("0")
        self.stat_remaining.set_value(str(total))
        self.stat_time.set_value("--:--")
        self.preview_before_label.setText("Sin imagen aún")
        self.preview_before_label.setPixmap(QPixmap())
        self.preview_after_label.setText("Sin imagen aún")
        self.preview_after_label.setPixmap(QPixmap())

    def _update_button_states(self) -> None:
        has_source = bool(self.source_edit.text().strip())
        has_dest = bool(self.dest_edit.text().strip())
        has_analysis = self._analysis is not None and self._analysis.supported_count > 0

        self.analyze_button.setEnabled(has_source and not self._is_processing)
        self.process_button.setEnabled(has_source and has_dest and has_analysis and not self._is_processing)
        self.cancel_button.setEnabled(self._is_processing)

    def closeEvent(self, event) -> None:  # noqa: N802 - nombre requerido por Qt
        save_config(self.config)
        super().closeEvent(event)
