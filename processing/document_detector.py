"""
processing/document_detector.py

Detecta automáticamente el contorno del documento dentro de la fotografía:
convierte a escala de grises, suaviza, detecta bordes con Canny, dilata
para cerrar contornos rotos, y busca el contorno de 4 vértices más grande
que sea plausible como documento (suficiente área, forma convexa).

El trabajo pesado se hace sobre una versión reducida de la imagen (más
rápido y más robusto ante ruido) y las coordenadas encontradas se escalan
de vuelta al tamaño original.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

logger = logging.getLogger("docscan_ai")

# Área mínima del contorno candidato, como fracción del área total de la
# imagen reducida. Contornos más pequeños casi nunca son el documento.
_MIN_AREA_FRACTION = 0.15


def find_document_contour(image: np.ndarray, resize_width: int = 800) -> np.ndarray | None:
    """
    Busca el cuadrilátero que delimita el documento en `image` (BGR).

    Returns:
        Array de forma (4, 2) con las coordenadas de las cuatro esquinas
        en el sistema de coordenadas de la imagen ORIGINAL (sin escalar),
        sin un orden particular; o None si no se encontró un candidato
        suficientemente confiable (en ese caso el pipeline debe usar la
        imagen completa en vez de recortar).
    """
    original_height, original_width = image.shape[:2]
    scale = resize_width / original_width if original_width > resize_width else 1.0
    resized = cv2.resize(image, (int(original_width * scale), int(original_height * scale)))

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 50, 150)
    edged = cv2.dilate(edged, np.ones((3, 3), np.uint8), iterations=1)

    contours, _ = cv2.findContours(edged, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        logger.debug("No se encontraron contornos en la imagen.")
        return None

    resized_area = resized.shape[0] * resized.shape[1]
    min_area = resized_area * _MIN_AREA_FRACTION

    # Evaluamos los contornos más grandes primero.
    candidates = sorted(contours, key=cv2.contourArea, reverse=True)[:10]

    for contour in candidates:
        area = cv2.contourArea(contour)
        if area < min_area:
            continue

        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)

        if len(approx) == 4 and cv2.isContourConvex(approx):
            points = approx.reshape(4, 2).astype(np.float32)
            return points / scale

    logger.debug("No se encontró un cuadrilátero convexo con área suficiente.")
    return None


def order_points(points: np.ndarray) -> np.ndarray:
    """
    Ordena 4 puntos (en cualquier orden) como
    [superior-izquierda, superior-derecha, inferior-derecha, inferior-izquierda].

    Es un prerrequisito para `cv2.getPerspectiveTransform`, que necesita
    los puntos de origen y destino en el mismo orden consistente.
    """
    rect = np.zeros((4, 2), dtype=np.float32)

    # La suma x+y es mínima en la esquina superior-izquierda y máxima en
    # la inferior-derecha.
    sums = points.sum(axis=1)
    rect[0] = points[np.argmin(sums)]
    rect[2] = points[np.argmax(sums)]

    # La diferencia x-y es mínima en la esquina superior-derecha y máxima
    # en la inferior-izquierda.
    diffs = np.diff(points, axis=1)
    rect[1] = points[np.argmin(diffs)]
    rect[3] = points[np.argmax(diffs)]

    return rect
