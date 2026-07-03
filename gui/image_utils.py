"""
gui/image_utils.py

Conversión de imágenes NumPy (formato BGR de OpenCV, usado en todo
`processing/`) a `QPixmap` de Qt, para mostrarlas en la interfaz.
Es la única responsabilidad de este módulo: puente entre el mundo
"array de píxeles" del pipeline y el mundo "widget" de PySide6.
"""

from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap


def cv2_to_qpixmap(image_bgr: np.ndarray | None, max_size: int | None = None) -> QPixmap:
    """
    Convierte un array BGR (uint8) a QPixmap, opcionalmente escalado para
    que su lado más largo no supere `max_size` píxeles (para vistas previas).

    Devuelve un QPixmap vacío si `image_bgr` es None, para que la interfaz
    pueda usarlo directamente sin comprobaciones adicionales.
    """
    if image_bgr is None:
        return QPixmap()

    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    rgb = np.ascontiguousarray(rgb)
    height, width, channels = rgb.shape
    bytes_per_line = channels * width

    # QImage no copia el buffer por defecto; lo copiamos explícitamente
    # porque `rgb` es una variable local que se liberará al salir de esta
    # función, y no queremos que Qt referencie memoria ya liberada.
    qimage = QImage(rgb.data, width, height, bytes_per_line, QImage.Format.Format_RGB888).copy()
    pixmap = QPixmap.fromImage(qimage)

    if max_size is not None:
        pixmap = pixmap.scaled(
            max_size,
            max_size,
            aspectMode=Qt.AspectRatioMode.KeepAspectRatio,
            mode=Qt.TransformationMode.SmoothTransformation,
        )

    return pixmap
