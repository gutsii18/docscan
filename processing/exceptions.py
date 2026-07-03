"""
processing/exceptions.py

Excepciones específicas del pipeline de procesamiento de imágenes.
Permiten que el motor de procesamiento por lotes (módulo 3) distinga
entre errores recuperables (se registra y se continúa con la siguiente
imagen) y errores de programación inesperados.
"""

from __future__ import annotations


class DocScanError(Exception):
    """Excepción base de DocScan AI."""


class ImageLoadError(DocScanError):
    """La imagen no pudo abrirse o decodificarse (archivo corrupto, formato inválido, etc.)."""


class ImageSaveError(DocScanError):
    """La imagen procesada no pudo guardarse en destino."""


class DocumentNotDetectedError(DocScanError):
    """
    No se pudo detectar el contorno del documento con suficiente confianza.

    No es necesariamente un error fatal: el pipeline puede optar por
    continuar usando la imagen completa en lugar de recortar.
    """
