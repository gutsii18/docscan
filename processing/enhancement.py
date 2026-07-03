"""
processing/enhancement.py

Ajustes de calidad de imagen que NO alteran el contenido del documento
(no tocan texto, no inventan información, no modifican números — solo
mejoran legibilidad y apariencia, como pide el proyecto):

- correct_illumination(): elimina sombras y desniveles de iluminación
  (muy común en fotos de teléfono) normalizando contra una estimación
  del fondo local.
- auto_adjust_brightness(): corrige el brillo global mediante corrección
  gamma automática hacia un nivel objetivo.
- auto_adjust_contrast(): aumenta el contraste local con CLAHE.
- denoise_image(): reduce ruido de la fotografía (grano, compresión JPEG).
- sharpen_image(): aumenta la nitidez percibida del texto (unsharp mask).
- convert_to_grayscale(): conversión opcional a blanco y negro.

Todas las funciones reciben y devuelven imágenes BGR uint8, y todas
aceptan un `level` en el rango 0-100 (viene de ProcessingConfig) que
controla la intensidad del efecto.
"""

from __future__ import annotations

import cv2
import numpy as np


def _level_to_range(level: int, min_value: float, max_value: float) -> float:
    """Mapea linealmente un nivel 0-100 a un rango [min_value, max_value]."""
    level = max(0, min(100, level))
    return min_value + (max_value - min_value) * (level / 100.0)


def correct_illumination(image: np.ndarray) -> np.ndarray:
    """
    Elimina sombras y variaciones de iluminación estimando el "fondo"
    de cada canal con un desenfoque grande y normalizando la imagen
    contra esa estimación. Es la técnica estándar para que una foto con
    sombras parezca escaneada bajo luz uniforme.
    """
    channels = cv2.split(image)
    corrected_channels = []

    for channel in channels:
        dilated = cv2.dilate(channel, np.ones((7, 7), np.uint8))
        background = cv2.medianBlur(dilated, 21)

        # Evita división por cero y desborde de tipo.
        background_safe = background.astype(np.float32)
        background_safe[background_safe == 0] = 1.0

        normalized = (channel.astype(np.float32) / background_safe) * 255.0
        normalized = np.clip(normalized, 0, 255).astype(np.uint8)
        corrected_channels.append(normalized)

    return cv2.merge(corrected_channels)


def auto_adjust_brightness(image: np.ndarray, level: int = 50) -> np.ndarray:
    """
    Corrige el brillo global mediante corrección gamma automática: mide
    el brillo medio actual y calcula el gamma necesario para acercarlo a
    un nivel objetivo (controlado por `level`).
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    mean_brightness = max(float(np.mean(gray)), 1.0)

    target_brightness = _level_to_range(level, 130.0, 190.0)
    gamma = np.log(target_brightness / 255.0) / np.log(mean_brightness / 255.0)
    gamma = float(np.clip(gamma, 0.3, 3.0))

    lookup_table = np.array(
        [((i / 255.0) ** (1.0 / gamma)) * 255 for i in range(256)]
    ).astype(np.uint8)

    return cv2.LUT(image, lookup_table)


def auto_adjust_contrast(image: np.ndarray, level: int = 50) -> np.ndarray:
    """
    Mejora el contraste local aplicando CLAHE (Contrast Limited Adaptive
    Histogram Equalization) sobre el canal de luminancia en espacio LAB,
    para no distorsionar el color.
    """
    clip_limit = _level_to_range(level, 1.0, 4.0)

    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)

    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_channel)

    enhanced_lab = cv2.merge((l_enhanced, a_channel, b_channel))
    return cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)


def denoise_image(image: np.ndarray, level: int = 50) -> np.ndarray:
    """
    Reduce ruido (grano de la cámara, artefactos de compresión JPEG)
    preservando bordes, usando Non-Local Means Denoising.
    """
    strength = _level_to_range(level, 3.0, 15.0)
    return cv2.fastNlMeansDenoisingColored(
        image, None, h=strength, hColor=strength, templateWindowSize=7, searchWindowSize=21
    )


def sharpen_image(image: np.ndarray, level: int = 50) -> np.ndarray:
    """
    Aumenta la nitidez percibida (especialmente del texto) mediante
    unsharp masking: resta una versión desenfocada de la imagen a la
    imagen original, amplificando los bordes.
    """
    amount = _level_to_range(level, 0.3, 2.0)
    blurred = cv2.GaussianBlur(image, (0, 0), sigmaX=3)
    sharpened = cv2.addWeighted(image, 1 + amount, blurred, -amount, 0)
    return sharpened


def convert_to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convierte a blanco y negro, manteniendo 3 canales (BGR) para consistencia."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
