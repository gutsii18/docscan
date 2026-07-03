"""
config/settings.py

Define la configuración de la aplicación DocScan AI:

- ProcessingConfig: parámetros ajustables del pipeline de procesamiento
  (nitidez, reducción de ruido, contraste, resolución/formato de salida)
  y los toggles correspondientes a los checkboxes de la interfaz.
- AppPaths: rutas relevantes de la aplicación (entrada, salida, logs, assets).

La configuración se puede serializar/deserializar en JSON para persistir
las preferencias del usuario entre sesiones (config/user_config.json).
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Ruta por defecto donde se guarda la configuración del usuario.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "user_config.json"


class OutputFormat(str, Enum):
    """Formatos de salida soportados para las imágenes procesadas."""

    JPEG = "jpg"
    PNG = "png"
    TIFF = "tiff"


# Extensiones de archivo de entrada soportadas por el procesamiento por lotes.
SUPPORTED_INPUT_EXTENSIONS: tuple[str, ...] = (
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tiff",
    ".tif",
)


@dataclass(slots=True)
class ProcessingConfig:
    """
    Parámetros del pipeline de procesamiento de imágenes.

    Los valores de nivel (sharpness, denoise, contrast) están normalizados
    en el rango 0-100 para que la interfaz pueda usar sliders sencillos;
    cada módulo de `processing/` se encarga de traducirlos a los parámetros
    específicos que necesiten OpenCV/PIL.
    """

    # --- Niveles de ajuste (0-100) ---
    sharpness_level: int = 50
    denoise_level: int = 50
    contrast_level: int = 50
    brightness_level: int = 50

    # --- Salida ---
    output_format: OutputFormat = OutputFormat.JPEG
    jpeg_quality: int = 92  # 1-100, solo aplica si output_format == JPEG
    output_max_dimension: int | None = 3000  # None = sin redimensionar

    # --- Toggles de los checkboxes de la interfaz ---
    perspective_correction: bool = True
    auto_crop: bool = True
    background_removal: bool = True
    auto_brightness: bool = True
    auto_contrast: bool = True
    denoise: bool = True
    sharpen: bool = True
    convert_to_grayscale: bool = False
    keep_original_color: bool = True
    auto_rotate: bool = True

    def validate(self) -> None:
        """Verifica que los valores estén dentro de rangos razonables."""
        for name in ("sharpness_level", "denoise_level", "contrast_level", "brightness_level"):
            value = getattr(self, name)
            if not 0 <= value <= 100:
                raise ValueError(f"{name} debe estar entre 0 y 100 (recibido: {value})")

        if not 1 <= self.jpeg_quality <= 100:
            raise ValueError(f"jpeg_quality debe estar entre 1 y 100 (recibido: {self.jpeg_quality})")

        if self.output_max_dimension is not None and self.output_max_dimension <= 0:
            raise ValueError("output_max_dimension debe ser positivo o None")

        if self.convert_to_grayscale and self.keep_original_color:
            logger.warning(
                "convert_to_grayscale y keep_original_color están ambos activos; "
                "convert_to_grayscale tendrá prioridad."
            )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["output_format"] = self.output_format.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProcessingConfig":
        data = dict(data)  # copia defensiva
        if "output_format" in data:
            data["output_format"] = OutputFormat(data["output_format"])
        # Ignora claves desconocidas para tolerar configs de versiones anteriores.
        known_fields = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in known_fields}
        config = cls(**filtered)
        config.validate()
        return config


@dataclass(slots=True)
class AppPaths:
    """Rutas de trabajo de la aplicación."""

    input_dir: Path | None = None
    output_dir: Path | None = None
    logs_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "logs")
    assets_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "assets")

    def ensure_dirs_exist(self) -> None:
        """Crea las carpetas de trabajo si no existen (excepto input_dir)."""
        for path in (self.output_dir, self.logs_dir, self.assets_dir):
            if path is not None:
                path.mkdir(parents=True, exist_ok=True)


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> ProcessingConfig:
    """
    Carga la configuración de procesamiento desde un archivo JSON.
    Si el archivo no existe o está corrupto, devuelve la configuración
    por defecto y lo registra en el log (no lanza excepción).
    """
    path = Path(path)
    if not path.exists():
        logger.info("No se encontró configuración en %s; usando valores por defecto.", path)
        return ProcessingConfig()

    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        config = ProcessingConfig.from_dict(data)
        logger.info("Configuración cargada desde %s", path)
        return config
    except (json.JSONDecodeError, ValueError, OSError) as exc:
        logger.warning("No se pudo cargar %s (%s); usando valores por defecto.", path, exc)
        return ProcessingConfig()


def save_config(config: ProcessingConfig, path: Path | str = DEFAULT_CONFIG_PATH) -> None:
    """Guarda la configuración de procesamiento en un archivo JSON."""
    config.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(config.to_dict(), f, indent=2, ensure_ascii=False)
    logger.info("Configuración guardada en %s", path)
