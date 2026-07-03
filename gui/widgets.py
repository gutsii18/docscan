"""
gui/widgets.py

Widgets pequeños y reutilizables que no ameritan su propio módulo.
Por ahora: `StatCard`, una tarjeta simple que muestra un número grande
y una etiqueta (usada para "Procesadas", "Errores", "Restantes", etc.
en el panel de progreso).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class StatCard(QWidget):
    """Tarjeta compacta: valor grande arriba, etiqueta descriptiva abajo."""

    def __init__(self, label: str, initial_value: str = "0", is_error: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        self._is_error = is_error

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)

        self.value_label = QLabel(initial_value)
        self.value_label.setObjectName("statValueError" if is_error else "statValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.caption_label = QLabel(label)
        self.caption_label.setObjectName("statLabel")
        self.caption_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)
