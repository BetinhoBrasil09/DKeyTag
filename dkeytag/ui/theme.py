"""Paleta cerrada de DKeyTag y hoja de estilos QSS completa.

Paleta obligatoria:
- Obsidiana:        #111216
- Grafito:          #202329
- Plata Suave:      #C7CBD1
- Blanco Humo:      #F1F2F3
- Violeta Nocturno: #807397
"""

from __future__ import annotations

import ctypes
import os

from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication, QWidget

OBSIDIANA = "#111216"
OBSIDIANA_SIDEBAR = "#15161B"
GRAFITO = "#202329"
GRAFITO_ELEVADO = "#272B33"
BORDE_SUTIL = "#313640"
PLATA_SUAVE = "#C7CBD1"
BLANCO_HUMO = "#F1F2F3"
VIOLETA_NOCTURNO = "#807397"
VIOLETA_HOVER = "#9284AA"
VIOLETA_SUAVE = "rgba(128, 115, 151, 0.24)"
VERDE_OK = "#5BA87D"
AMBAR_WARN = "#D4A152"
ROJO_ALERTA = "#C85B64"


def apply_dark_titlebar(widget: QWidget) -> None:
    """Aplica barra de título oscura nativa en Windows 10/11 en Obsidiana #111216."""
    if os.name != "nt":
        return
    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.windll.dwmapi
        use_dark = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(use_dark), ctypes.sizeof(use_dark))
        # DWMWA_CAPTION_COLOR = 35 (COLORREF = 0x00BBGGRR para #111216 -> 0x00161211)
        caption_color = ctypes.c_int(0x00161211)
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
    except Exception:
        pass


DKEYTAG_QSS = f"""
QWidget {{
    background-color: {OBSIDIANA};
    color: {BLANCO_HUMO};
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}

/* v1.1.7: ningún QLabel pinta su propia caja negra. La regla global
   QWidget ponía fondo Obsidiana a cada etiqueta sin nombre y sobre una
   tarjeta Grafito se veía como caja negra (Ajustes, Etiquetas, Vista
   previa de nombres, Acerca de, Rippear CD). Las reglas con #id
   (SectionTitle, MutedLabel, badges) y los setStyleSheet en línea
   (portadas, banners) tienen prioridad y siguen con su fondo propio. */
QLabel {{
    background-color: transparent;
}}

QMainWindow {{
    background-color: {OBSIDIANA};
}}

/* Barra superior y sidebar */
QFrame#TopBar {{
    background-color: {OBSIDIANA};
    border-bottom: 1px solid {BORDE_SUTIL};
}}

QFrame#Sidebar {{
    background-color: {OBSIDIANA_SIDEBAR};
    border-right: 1px solid {BORDE_SUTIL};
}}

QFrame#BottomBar {{
    background-color: {OBSIDIANA};
    border-top: 1px solid {BORDE_SUTIL};
}}

QPushButton#NavTabButton {{
    background-color: transparent;
    color: {PLATA_SUAVE};
    border: none;
    border-radius: 10px;
    padding: 11px 14px;
    text-align: left;
    font-size: 14px;
    font-weight: 500;
}}

QPushButton#NavTabButton:hover {{
    background-color: {GRAFITO};
    color: {BLANCO_HUMO};
}}

QPushButton#NavTabButton:checked {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6E6285, stop:1 {VIOLETA_NOCTURNO});
    color: {BLANCO_HUMO};
    font-weight: 600;
}}

/* Tarjetas y contenedores */
QFrame#Card {{
    background-color: {GRAFITO};
    border: 1px solid {BORDE_SUTIL};
    border-radius: 12px;
}}

/* v1.1.7: tarjetas de sección con ADN DKeyTag (Ajustes y Herramientas):
   acento violeta discreto a la izquierda. Las demás tarjetas de la app
   siguen con #Card. */
QFrame#SectionCard {{
    background-color: {GRAFITO};
    border: 1px solid {BORDE_SUTIL};
    border-left-width: 3px;
    border-left-style: solid;
    border-left-color: {VIOLETA_NOCTURNO};
    border-radius: 12px;
}}

QFrame#DropZone {{
    background-color: #181A20;
    border: 2px dashed {VIOLETA_NOCTURNO};
    border-radius: 12px;
}}

QFrame#InfoBanner {{
    background-color: rgba(128, 115, 151, 0.14);
    border: 1px solid {VIOLETA_NOCTURNO};
    border-radius: 10px;
}}

QFrame#AlertBannerRed {{
    background-color: rgba(200, 91, 100, 0.16);
    border: 1px solid {ROJO_ALERTA};
    border-radius: 10px;
}}

/* Botones */
QPushButton {{
    background-color: {GRAFITO};
    color: {BLANCO_HUMO};
    border: 1px solid {BORDE_SUTIL};
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {GRAFITO_ELEVADO};
    border-color: {VIOLETA_NOCTURNO};
}}

QPushButton:pressed {{
    background-color: #1A1D23;
}}

QPushButton:disabled {{
    color: #6B707B;
    border-color: #252830;
    background-color: #181A1F;
}}

QPushButton#PrimaryButton {{
    background-color: {VIOLETA_NOCTURNO};
    color: {BLANCO_HUMO};
    border: 1px solid #9689AE;
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {VIOLETA_HOVER};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: #3E394A;
    border-color: #4A4458;
    color: #9397A1;
}}

QPushButton#FilterPill {{
    background-color: {GRAFITO};
    color: {PLATA_SUAVE};
    border: 1px solid {BORDE_SUTIL};
    border-radius: 8px;
    padding: 6px 14px;
}}

QPushButton#FilterPill:checked {{
    background-color: {VIOLETA_NOCTURNO};
    color: {BLANCO_HUMO};
    border-color: #9B8EB5;
    font-weight: 600;
}}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background-color: #191B21;
    color: {BLANCO_HUMO};
    border: 1px solid {BORDE_SUTIL};
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: {VIOLETA_NOCTURNO};
    selection-color: {BLANCO_HUMO};
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
    border: 1px solid {VIOLETA_NOCTURNO};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {GRAFITO};
    color: {BLANCO_HUMO};
    border: 1px solid {VIOLETA_NOCTURNO};
    selection-background-color: {VIOLETA_NOCTURNO};
}}

/* CheckBoxes */
QCheckBox {{
    spacing: 8px;
    color: {BLANCO_HUMO};
    background-color: transparent;
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #525866;
    background-color: #191B21;
}}

QCheckBox::indicator:checked {{
    background-color: {VIOLETA_NOCTURNO};
    border-color: #9E91B8;
}}

/* Tablas y árboles */
QTableWidget, QTreeWidget, QListWidget {{
    background-color: #17191E;
    alternate-background-color: {GRAFITO};
    color: {BLANCO_HUMO};
    border: 1px solid {BORDE_SUTIL};
    border-radius: 10px;
    gridline-color: #272B34;
    selection-background-color: rgba(128, 115, 151, 0.35);
    selection-color: {BLANCO_HUMO};
}}

QHeaderView::section {{
    background-color: {GRAFITO};
    color: {PLATA_SUAVE};
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {BORDE_SUTIL};
    font-weight: 600;
}}

QTreeWidget::item, QTableWidget::item {{
    padding: 4px 6px;
}}

QTreeWidget::item:selected, QListWidget::item:selected {{
    background-color: rgba(128, 115, 151, 0.38);
    color: {BLANCO_HUMO};
    border-radius: 6px;
}}

/* Scrollbars */
QScrollBar:vertical {{
    background: {OBSIDIANA};
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #3A3F4B;
    border-radius: 5px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: {VIOLETA_NOCTURNO};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollArea {{
    border: none;
    background: transparent;
}}

QLabel#ViewTitle {{
    font-size: 24px;
    font-weight: 700;
    color: {BLANCO_HUMO};
    background-color: transparent;
}}

QLabel#ViewSubtitle {{
    font-size: 13px;
    color: {PLATA_SUAVE};
    background-color: transparent;
}}

QLabel#SectionTitle {{
    font-size: 15px;
    font-weight: 600;
    color: {BLANCO_HUMO};
    background-color: transparent;
}}

QLabel#MutedLabel {{
    color: {PLATA_SUAVE};
    background-color: transparent;
}}

QLabel#BadgeViolet {{
    background-color: rgba(128, 115, 151, 0.25);
    color: {BLANCO_HUMO};
    border: 1px solid {VIOLETA_NOCTURNO};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}}

QLabel#BadgeGreen {{
    background-color: rgba(91, 168, 125, 0.20);
    color: #9EE2BA;
    border: 1px solid {VERDE_OK};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}}

QLabel#BadgeAmber {{
    background-color: rgba(212, 161, 82, 0.20);
    color: #F4CF8E;
    border: 1px solid {AMBAR_WARN};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}}

QLabel#BadgeRed {{
    background-color: rgba(200, 91, 100, 0.22);
    color: #F4A9B0;
    border: 1px solid {ROJO_ALERTA};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}}
"""


def apply_dkeytag_theme(app: QApplication) -> None:
    """Aplica la paleta oscura cerrada y la hoja de estilos de DKeyTag."""
    app.setStyle("Fusion")
    font = QFont("Segoe UI", 10)
    app.setFont(font)

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(OBSIDIANA))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(BLANCO_HUMO))
    palette.setColor(QPalette.ColorRole.Base, QColor(GRAFITO))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#181A20"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(GRAFITO))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(BLANCO_HUMO))
    palette.setColor(QPalette.ColorRole.Text, QColor(BLANCO_HUMO))
    palette.setColor(QPalette.ColorRole.Button, QColor(GRAFITO))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(BLANCO_HUMO))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(VIOLETA_NOCTURNO))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(BLANCO_HUMO))
    app.setPalette(palette)
    app.setStyleSheet(DKEYTAG_QSS)
