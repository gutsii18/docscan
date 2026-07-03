"""
gui/styles.py

Tema visual de la aplicación: una única fuente de verdad para colores,
tipografía y estilo de los widgets (QSS, el "CSS" de Qt). Mantenerlo
separado del código de la ventana principal permite ajustar la apariencia
sin tocar la lógica de la interfaz.

Paleta: oscura, de alto contraste, con un acento azul-verdoso (teal) para
las acciones principales — pensada para que sea cómoda de usar durante
sesiones largas de procesamiento por lotes.
"""

from __future__ import annotations

# --- Paleta de colores ---
BG_DARKEST = "#14171a"
BG_DARK = "#1b1f24"
BG_PANEL = "#22272e"
BG_ELEVATED = "#2b3138"
BORDER = "#39414a"
TEXT_PRIMARY = "#e6e9ec"
TEXT_SECONDARY = "#9aa4ae"
ACCENT = "#3ecf8e"
ACCENT_HOVER = "#34b87c"
ACCENT_PRESSED = "#2a9e6a"
DANGER = "#e5534b"
DANGER_HOVER = "#cf483f"
WARNING = "#d9a441"

STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {BG_DARK};
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI", "Ubuntu", "Cantarell", sans-serif;
    font-size: 13px;
}}

QGroupBox {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 10px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: {TEXT_PRIMARY};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {ACCENT};
}}

QLabel {{
    color: {TEXT_PRIMARY};
    background: transparent;
}}

QLabel[role="secondary"] {{
    color: {TEXT_SECONDARY};
}}

QLabel[role="heading"] {{
    font-size: 18px;
    font-weight: 700;
    color: {TEXT_PRIMARY};
}}

QLineEdit {{
    background-color: {BG_ELEVATED};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT_PRIMARY};
}}

QLineEdit:focus {{
    border: 1px solid {ACCENT};
}}

QPushButton {{
    background-color: {BG_ELEVATED};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 8px 16px;
    color: {TEXT_PRIMARY};
    font-weight: 500;
}}

QPushButton:hover {{
    border: 1px solid {ACCENT};
}}

QPushButton:disabled {{
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    background-color: {BG_PANEL};
}}

QPushButton[role="primary"] {{
    background-color: {ACCENT};
    border: none;
    color: {BG_DARKEST};
    font-weight: 700;
}}

QPushButton[role="primary"]:hover {{
    background-color: {ACCENT_HOVER};
}}

QPushButton[role="primary"]:pressed {{
    background-color: {ACCENT_PRESSED};
}}

QPushButton[role="primary"]:disabled {{
    background-color: {BORDER};
    color: {TEXT_SECONDARY};
}}

QPushButton[role="danger"] {{
    background-color: transparent;
    border: 1px solid {DANGER};
    color: {DANGER};
    font-weight: 600;
}}

QPushButton[role="danger"]:hover {{
    background-color: {DANGER};
    color: {TEXT_PRIMARY};
}}

QPushButton[role="danger"]:disabled {{
    border: 1px solid {BORDER};
    color: {TEXT_SECONDARY};
}}

QCheckBox {{
    spacing: 8px;
    padding: 3px 0;
    color: {TEXT_PRIMARY};
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {BORDER};
    background-color: {BG_ELEVATED};
}}

QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border: 1px solid {ACCENT};
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {BORDER};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {ACCENT};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}

QProgressBar {{
    background-color: {BG_ELEVATED};
    border: 1px solid {BORDER};
    border-radius: 6px;
    text-align: center;
    color: {TEXT_PRIMARY};
    height: 22px;
}}

QProgressBar::chunk {{
    background-color: {ACCENT};
    border-radius: 5px;
}}

QScrollArea {{
    border: none;
    background: transparent;
}}

QStatusBar {{
    background-color: {BG_DARKEST};
    color: {TEXT_SECONDARY};
}}

QMenuBar {{
    background-color: {BG_DARKEST};
    color: {TEXT_PRIMARY};
}}

QMenuBar::item:selected {{
    background-color: {BG_ELEVATED};
}}

QMenu {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    color: {TEXT_PRIMARY};
}}

QMenu::item:selected {{
    background-color: {ACCENT};
    color: {BG_DARKEST};
}}

QToolTip {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER};
    padding: 4px 8px;
}}

#previewFrame {{
    background-color: {BG_ELEVATED};
    border: 1px dashed {BORDER};
    border-radius: 8px;
}}

#statCard {{
    background-color: {BG_ELEVATED};
    border-radius: 8px;
}}

#statValue {{
    font-size: 20px;
    font-weight: 700;
    color: {TEXT_PRIMARY};
}}

#statLabel {{
    font-size: 11px;
    color: {TEXT_SECONDARY};
}}

#statValueError {{
    font-size: 20px;
    font-weight: 700;
    color: {DANGER};
}}
"""
