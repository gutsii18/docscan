"""
app.py

Orquestador final de DocScan AI. Responsabilidad:

1. Configurar la aplicación Qt (nombre, versión, ícono, tema visual).
2. Instalar un manejador global de excepciones no capturadas: si algo
   falla de forma inesperada en cualquier parte de la aplicación, se
   registra en logs/app.log y se le muestra al usuario un mensaje claro
   en vez de que la aplicación se cierre sin explicación.
3. Lanzar la ventana principal.

`main.py` es el punto de entrada real (el que se ejecuta con
`python3 main.py`) y delega aquí toda la lógica de arranque, para
mantenerse mínimo.
"""

from __future__ import annotations

import logging
import sys
import traceback
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from config.settings import AppPaths
from gui.main_window import MainWindow
from gui.styles import STYLESHEET
from utils.logger import setup_logger

APP_NAME = "DocScan AI"
APP_VERSION = "1.0.0"
ORG_NAME = "DocScan AI"

logger = logging.getLogger("docscan_ai")


def _install_exception_hook() -> None:
    """
    Reemplaza el manejador de excepciones no capturadas de Python.

    Sin esto, un error inesperado en cualquier parte de la aplicación
    (p.ej. un caso límite no previsto en OpenCV) cerraría la aplicación
    de golpe sin que el usuario entienda qué pasó. Con esto, el error
    queda registrado en el log y se le informa al usuario con claridad,
    y en muchos casos la aplicación puede seguir usándose.
    """

    def handle_exception(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        logger.critical("Excepción no capturada:\n%s", formatted)

        QMessageBox.critical(
            None,
            f"{APP_NAME} — Error inesperado",
            "Ocurrió un error inesperado y la operación actual pudo no completarse.\n\n"
            "El detalle técnico quedó registrado en logs/app.log.\n\n"
            f"Detalle: {exc_value}",
        )

    sys.excepthook = handle_exception


def _load_icon(assets_dir: Path) -> QIcon | None:
    icon_path = assets_dir / "icon.png"
    if not icon_path.exists():
        logger.debug("No se encontró ícono en %s; se usará el ícono por defecto del sistema.", icon_path)
        return None
    return QIcon(str(icon_path))


def run(project_root: Path) -> int:
    """
    Arranca DocScan AI por completo. Devuelve el código de salida del
    bucle de eventos de Qt (para pasarlo a `sys.exit`).
    """
    paths = AppPaths(logs_dir=project_root / "logs", assets_dir=project_root / "assets")
    paths.ensure_dirs_exist()

    setup_logger(paths.logs_dir)
    logger.info("%s v%s iniciando...", APP_NAME, APP_VERSION)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(ORG_NAME)
    app.setStyleSheet(STYLESHEET)

    icon = _load_icon(paths.assets_dir)
    if icon is not None:
        app.setWindowIcon(icon)

    _install_exception_hook()

    window = MainWindow(project_root)
    if icon is not None:
        window.setWindowIcon(icon)
    window.show()

    logger.info("Ventana principal mostrada. Entrando al bucle de eventos de Qt.")
    return app.exec()
