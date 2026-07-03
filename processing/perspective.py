"""
processing/perspective.py

Aplica la transformación de perspectiva ("bird's-eye view") que convierte
la foto tomada en ángulo en una vista frontal recta del documento, como
si se hubiera escaneado. Es el equivalente al clásico "four point
transform" usado en escáneres de documentos por software.
"""

from __future__ import annotations

import cv2
import numpy as np

from processing.document_detector import order_points


def four_point_transform(image: np.ndarray, points: np.ndarray) -> np.ndarray:
    """
    Recorta y endereza `image` al cuadrilátero definido por `points`
    (4 esquinas, en cualquier orden), devolviendo una vista frontal recta.

    El tamaño de salida se calcula a partir de las distancias reales entre
    las esquinas detectadas, para no deformar el documento.
    """
    rect = order_points(points)
    (top_left, top_right, bottom_right, bottom_left) = rect

    width_bottom = np.linalg.norm(bottom_right - bottom_left)
    width_top = np.linalg.norm(top_right - top_left)
    max_width = max(int(width_bottom), int(width_top))

    height_right = np.linalg.norm(top_right - bottom_right)
    height_left = np.linalg.norm(top_left - bottom_left)
    max_height = max(int(height_right), int(height_left))

    max_width = max(max_width, 1)
    max_height = max(max_height, 1)

    destination = np.array(
        [
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1],
        ],
        dtype=np.float32,
    )

    transform_matrix = cv2.getPerspectiveTransform(rect, destination)
    warped = cv2.warpPerspective(image, transform_matrix, (max_width, max_height))
    return warped


def trim_uniform_borders(image: np.ndarray, threshold: int = 245) -> np.ndarray:
    """
    Recorta bordes casi blancos/uniformes que puedan quedar tras la
    corrección de perspectiva (p.ej. cuando la detección del contorno no
    fue perfectamente ajustada). Es el paso de "recorte automático" fino,
    posterior a la corrección de perspectiva.

    Si no se detecta contenido claro que recortar, devuelve la imagen
    sin modificar (nunca recorta más de lo que hay margen para recortar).
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    mask = gray < threshold  # píxeles que NO son "casi blancos"

    if not mask.any():
        return image

    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    top, bottom = np.where(rows)[0][[0, -1]]
    left, right = np.where(cols)[0][[0, -1]]

    # Pequeño margen de seguridad para no cortar texto pegado al borde.
    margin = 5
    top = max(0, top - margin)
    left = max(0, left - margin)
    bottom = min(image.shape[0] - 1, bottom + margin)
    right = min(image.shape[1] - 1, right + margin)

    return image[top : bottom + 1, left : right + 1]
