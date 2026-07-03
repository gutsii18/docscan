"""
processing/background.py

Tras la corrección de perspectiva, a veces sigue quedando un pequeño
margen de mesa/fondo dentro del recorte (cuando el contorno detectado no
fue perfectamente ajustado al borde real del papel). Este módulo limpia
ese fondo: separa documento de fondo mediante umbralización de Otsu,
y sustituye el fondo por blanco uniforme con un borde suavizado (feather)
para que la transición no se vea como un recorte artificial.
"""

from __future__ import annotations

import cv2
import numpy as np


def remove_background(image: np.ndarray, feather_px: int = 3) -> np.ndarray:
    """
    Sustituye el fondo alrededor del documento por blanco uniforme.

    Usa el contorno más grande de una máscara binaria (Otsu) como
    silueta del documento; si no se encuentra un contorno claramente
    dominante, la imagen se devuelve sin cambios (mejor no tocar nada
    que arriesgarse a borrar contenido real del documento).
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Limpieza morfológica para cerrar huecos pequeños dentro del documento
    # (p.ej. letras oscuras) antes de buscar el contorno externo.
    kernel = np.ones((15, 15), np.uint8)
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return image

    largest = max(contours, key=cv2.contourArea)
    image_area = image.shape[0] * image.shape[1]

    # Si el contorno más grande cubre casi toda la imagen, ya no hay fondo
    # relevante que quitar; evita procesamiento innecesario.
    if cv2.contourArea(largest) >= image_area * 0.97:
        return image

    mask = np.zeros(gray.shape, dtype=np.uint8)
    cv2.drawContours(mask, [largest], -1, 255, thickness=cv2.FILLED)

    if feather_px > 0:
        mask = cv2.GaussianBlur(mask, (feather_px * 2 + 1, feather_px * 2 + 1), 0)

    mask_float = mask.astype(np.float32) / 255.0
    mask_float = mask_float[:, :, np.newaxis]

    white_background = np.full_like(image, 255)
    blended = (image.astype(np.float32) * mask_float) + (
        white_background.astype(np.float32) * (1 - mask_float)
    )

    return blended.astype(np.uint8)
