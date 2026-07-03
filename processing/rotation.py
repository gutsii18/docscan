"""
processing/rotation.py

Dos correcciones de rotación distintas y complementarias:

1. Orientación EXIF (0°/90°/180°/270°): ya se resuelve en
   `processing/io_utils.safe_imread` usando los metadatos de la foto,
   que es la forma fiable de saberlo (sin metadatos, adivinar si una
   página de texto está "boca abajo" requiere OCR, que está fuera del
   alcance de este módulo y queda listado como mejora futura en el README).

2. Inclinación residual (deskew, unos pocos grados): ocurre incluso con
   la perspectiva ya corregida, cuando el documento detectado no quedó
   perfectamente cuadrado. Se corrige aquí analizando el ángulo del
   rectángulo mínimo que envuelve el contenido no-blanco de la imagen.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

logger = logging.getLogger("docscan_ai")

_MAX_CORRECTABLE_SKEW_DEGREES = 15.0


def detect_skew_angle(image: np.ndarray) -> float:
    """
    Estima el ángulo de inclinación (en grados) del contenido de la
    imagen, a partir del rectángulo de área mínima que envuelve los
    píxeles no-blancos (texto/gráficos del documento).

    Devuelve 0.0 si no se puede estimar un ángulo confiable.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    coords = cv2.findNonZero(binary)
    if coords is None or len(coords) < 50:
        return 0.0

    angle = cv2.minAreaRect(coords)[-1]

    # cv2.minAreaRect devuelve ángulos en [-90, 0); normalizamos a algo
    # interpretable como "grados a rotar para enderezar".
    if angle < -45:
        angle = 90 + angle

    return float(angle)


def deskew(image: np.ndarray) -> np.ndarray:
    """
    Corrige la inclinación residual del documento. Si el ángulo detectado
    es mayor que `_MAX_CORRECTABLE_SKEW_DEGREES`, se asume que es un error
    de detección (no una inclinación real) y no se aplica ninguna rotación,
    para evitar rotar el documento incorrectamente.
    """
    angle = detect_skew_angle(image)

    if abs(angle) < 0.1:
        return image

    if abs(angle) > _MAX_CORRECTABLE_SKEW_DEGREES:
        logger.debug(
            "Ángulo de inclinación detectado (%.1f°) fuera de rango plausible; se omite deskew.",
            angle,
        )
        return image

    height, width = image.shape[:2]
    center = (width // 2, height // 2)
    rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)

    return cv2.warpAffine(
        image,
        rotation_matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
