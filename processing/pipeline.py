"""
processing/pipeline.py

Une todos los pasos de `processing/` en un único pipeline, respetando los
checkboxes de ProcessingConfig y el orden descrito en el proyecto:

  abrir -> detectar documento -> corregir perspectiva -> recortar ->
  eliminar fondo -> enderezar -> reducir ruido -> ajustar iluminación ->
  mejorar contraste -> mejorar nitidez -> (opcional blanco y negro) -> guardar

Cada paso se ejecuta dentro de un bloque try/except propio: si un paso
individual falla, se registra como advertencia y el pipeline CONTINÚA
con el resultado del paso anterior, en vez de abortar la imagen completa.
Solo un fallo en la carga del archivo se considera un error fatal para
esa imagen (así lo espera el motor de procesamiento por lotes del
módulo 3, que no debe detenerse ante una imagen problemática).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from config.settings import ProcessingConfig
from processing import background, enhancement, rotation
from processing.document_detector import find_document_contour
from processing.exceptions import ImageLoadError
from processing.io_utils import resize_max_dimension, safe_imread
from processing.perspective import four_point_transform, trim_uniform_borders

logger = logging.getLogger("docscan_ai")


@dataclass(slots=True)
class ProcessingOutput:
    """Resultado de procesar una única imagen."""

    success: bool
    original_image: np.ndarray | None = None
    final_image: np.ndarray | None = None
    elapsed_seconds: float = 0.0
    warnings: list[str] = field(default_factory=list)
    error_message: str = ""
    document_detected: bool = False


class DocumentProcessor:
    """
    Aplica el pipeline completo de mejora de documento a una imagen,
    según los toggles y niveles definidos en `ProcessingConfig`.

    Es una clase (en vez de una función suelta) porque en el módulo 3
    (procesamiento por lotes) se instanciará una vez por worker y se
    reutilizará para todas las imágenes de ese worker, evitando
    reconstruir configuración en cada llamada.
    """

    def __init__(self, config: ProcessingConfig) -> None:
        self.config = config

    def process_image(self, path: Path) -> ProcessingOutput:
        """
        Ejecuta el pipeline completo sobre la imagen en `path`.

        Nunca lanza excepciones hacia el llamador: cualquier error se
        captura y se refleja en `ProcessingOutput.success` /
        `error_message`, para que el procesamiento por lotes pueda seguir
        con la siguiente imagen sin interrumpirse.
        """
        start_time = time.perf_counter()
        warnings: list[str] = []

        try:
            original = safe_imread(path, correct_orientation=self.config.auto_rotate)
        except ImageLoadError as exc:
            return ProcessingOutput(
                success=False,
                error_message=str(exc),
                elapsed_seconds=time.perf_counter() - start_time,
            )

        image = original.copy()
        document_detected = False

        if self.config.perspective_correction:
            image, document_detected, warning = self._apply_perspective_correction(image)
            if warning:
                warnings.append(warning)

        if self.config.auto_crop:
            image, warning = self._safe_step(trim_uniform_borders, image, "recorte automático")
            if warning:
                warnings.append(warning)

        if self.config.background_removal:
            image, warning = self._safe_step(background.remove_background, image, "eliminación de fondo")
            if warning:
                warnings.append(warning)

        if self.config.auto_rotate:
            image, warning = self._safe_step(rotation.deskew, image, "enderezado")
            if warning:
                warnings.append(warning)

        if self.config.denoise:
            image, warning = self._safe_step(
                enhancement.denoise_image, image, "reducción de ruido", level=self.config.denoise_level
            )
            if warning:
                warnings.append(warning)

        if self.config.auto_brightness:
            image, warning = self._safe_step(
                enhancement.correct_illumination, image, "corrección de iluminación"
            )
            if warning:
                warnings.append(warning)

            image, warning = self._safe_step(
                enhancement.auto_adjust_brightness,
                image,
                "ajuste de brillo",
                level=self.config.brightness_level,
            )
            if warning:
                warnings.append(warning)

        if self.config.auto_contrast:
            image, warning = self._safe_step(
                enhancement.auto_adjust_contrast,
                image,
                "ajuste de contraste",
                level=self.config.contrast_level,
            )
            if warning:
                warnings.append(warning)

        if self.config.sharpen:
            image, warning = self._safe_step(
                enhancement.sharpen_image, image, "mejora de nitidez", level=self.config.sharpness_level
            )
            if warning:
                warnings.append(warning)

        if self.config.convert_to_grayscale:
            image, warning = self._safe_step(
                enhancement.convert_to_grayscale, image, "conversión a blanco y negro"
            )
            if warning:
                warnings.append(warning)

        image = resize_max_dimension(image, self.config.output_max_dimension)

        elapsed = time.perf_counter() - start_time
        return ProcessingOutput(
            success=True,
            original_image=original,
            final_image=image,
            elapsed_seconds=elapsed,
            warnings=warnings,
            document_detected=document_detected,
        )

    def _apply_perspective_correction(
        self, image: np.ndarray
    ) -> tuple[np.ndarray, bool, str | None]:
        """
        Intenta detectar el documento y corregir la perspectiva. Si no se
        detecta un contorno confiable, devuelve la imagen sin modificar
        (nunca recorta a ciegas) junto con una advertencia.
        """
        try:
            contour = find_document_contour(image)
        except Exception as exc:  # noqa: BLE001 - queremos capturar cualquier fallo de OpenCV
            return image, False, f"No se pudo detectar el documento ({exc}); se usó la imagen completa."

        if contour is None:
            return image, False, "No se detectaron los 4 bordes del documento; se usó la imagen completa."

        try:
            warped = four_point_transform(image, contour)
            return warped, True, None
        except Exception as exc:  # noqa: BLE001
            return image, False, f"Falló la corrección de perspectiva ({exc}); se usó la imagen completa."

    @staticmethod
    def _safe_step(
        func,
        image: np.ndarray,
        step_name: str,
        **kwargs,
    ) -> tuple[np.ndarray, str | None]:
        """
        Ejecuta un paso del pipeline de forma aislada: si falla, se
        conserva la imagen previa al paso (no se pierde el trabajo ya
        hecho) y se genera un mensaje de advertencia legible.
        """
        try:
            result = func(image, **kwargs)
            return result, None
        except Exception as exc:  # noqa: BLE001 - aislamos fallos de cualquier paso
            logger.warning("Paso '%s' falló: %s", step_name, exc)
            return image, f"Falló el paso '{step_name}' ({exc}); se conservó el resultado anterior."
