"""
processing/io_utils.py

Lectura y escritura de imágenes robusta para fotografías de teléfono:

- safe_imread(): usa Pillow (no cv2.imread) porque:
    1. cv2.imread falla silenciosamente (devuelve None) con rutas que
       contienen tildes, ñ u otros caracteres no-ASCII en algunos sistemas.
    2. Pillow permite corregir la orientación EXIF, que es fundamental:
       la mayoría de los teléfonos guardan la foto "acostada" y solo
       indican la rotación real en los metadatos EXIF. Si no se corrige,
       la corrección de perspectiva y el recorte fallan por completo.

- safe_imwrite(): guarda respetando el formato y la calidad configurados,
  y crea la carpeta de destino si no existe.

Las imágenes se manejan como arrays NumPy en formato BGR (convención de
OpenCV) en el resto del pipeline; la conversión RGB<->BGR ocurre solo
en el borde de entrada/salida, aquí.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from config.settings import OutputFormat
from processing.exceptions import ImageLoadError, ImageSaveError


def safe_imread(path: Path, correct_orientation: bool = True) -> np.ndarray:
    """
    Abre una imagen desde disco y la devuelve como array NumPy en formato
    BGR (uint8), listo para usar con OpenCV.

    Args:
        path: ruta al archivo de imagen.
        correct_orientation: si True, aplica la rotación indicada en los
            metadatos EXIF (orientación real de la foto tomada con el
            teléfono) antes de convertir a array.

    Raises:
        ImageLoadError: si el archivo no existe, no es una imagen válida,
            o no se puede decodificar.
    """
    if not path.exists():
        raise ImageLoadError(f"El archivo no existe: {path}")

    try:
        with Image.open(path) as img:
            if correct_orientation:
                img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            rgb_array = np.array(img)
    except Exception as exc:  # Pillow lanza distintos tipos según el error
        raise ImageLoadError(f"No se pudo abrir/decodificar '{path.name}': {exc}") from exc

    if rgb_array.size == 0:
        raise ImageLoadError(f"La imagen '{path.name}' está vacía o corrupta.")

    return cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)


def safe_imwrite(
    image_bgr: np.ndarray,
    path: Path,
    output_format: OutputFormat,
    jpeg_quality: int = 92,
) -> None:
    """
    Guarda un array NumPy en formato BGR como archivo de imagen en `path`.

    El sufijo de `path` se ajusta automáticamente según `output_format`
    para evitar inconsistencias (p.ej. guardar un .png con contenido JPEG).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    final_path = path.with_suffix(f".{output_format.value}")

    try:
        rgb_array = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb_array)

        if output_format == OutputFormat.JPEG:
            img.save(final_path, format="JPEG", quality=jpeg_quality, optimize=True)
        elif output_format == OutputFormat.PNG:
            img.save(final_path, format="PNG", optimize=True)
        elif output_format == OutputFormat.TIFF:
            img.save(final_path, format="TIFF")
        else:  # pragma: no cover - protección ante nuevos formatos futuros
            raise ImageSaveError(f"Formato de salida no soportado: {output_format}")
    except ImageSaveError:
        raise
    except Exception as exc:
        raise ImageSaveError(f"No se pudo guardar '{final_path.name}': {exc}") from exc


def resize_max_dimension(image: np.ndarray, max_dimension: int | None) -> np.ndarray:
    """
    Redimensiona la imagen si su lado más largo excede `max_dimension`,
    preservando la relación de aspecto. Si `max_dimension` es None, no
    hace nada (se conserva la resolución original del recorte).
    """
    if max_dimension is None:
        return image

    height, width = image.shape[:2]
    longest_side = max(height, width)
    if longest_side <= max_dimension:
        return image

    scale = max_dimension / longest_side
    new_size = (int(width * scale), int(height * scale))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)
