"""Diálogo Acerca de DKeyTag."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from dkeytag import APP_AUTHOR, APP_NAME, APP_SLOGAN, APP_VERSION
from dkeytag.config import get_assets_dir
from dkeytag.core.archive_extractor import EXTRACTOR_FORMATS, find_archive_extractor
from dkeytag.core.audio_converter import find_ffmpeg
from dkeytag.ui.theme import apply_dark_titlebar


class AboutDialog(QDialog):
    """Muestra la identidad de DKeyTag y el estado de utilidades locales detectadas."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Acerca de {APP_NAME}")
        self.setFixedSize(520, 380)
        apply_dark_titlebar(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        logo_lbl = QLabel()
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_path = get_assets_dir() / "logo-dkeytag.png"
        if logo_path.exists():
            pix = QPixmap(str(logo_path))
            logo_lbl.setPixmap(
                pix.scaled(360, 105, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            logo_lbl.setText(f"{APP_NAME} {APP_VERSION}")
        layout.addWidget(logo_lbl)

        desc = QLabel(
            f"{APP_NAME} v{APP_VERSION} — {APP_SLOGAN}\n"
            f"Creada a la medida para organizar discos MP3 de Metal y Dark Electro.\n"
            f"Autoría: {APP_AUTHOR}."
        )
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        layout.addWidget(desc)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 12, 14, 12)
        c_layout.setSpacing(6)

        ffmpeg_path = find_ffmpeg()
        archive_info = find_archive_extractor()
        c_layout.addWidget(
            QLabel(
                f"FFmpeg (Convertidor 320 kbps): "
                f"{'Disponible (' + ffmpeg_path.name + ')' if ffmpeg_path else 'No detectado'}"
            )
        )
        if archive_info:
            kind, exe_path = archive_info
            archive_label = (
                f"Descompresor archivos: Disponible ({exe_path.name} — "
                f"{EXTRACTOR_FORMATS.get(kind, '.zip, .rar')})"
            )
        else:
            archive_label = "Descompresor archivos: No detectado en Windows"
        c_layout.addWidget(QLabel(archive_label))
        c_layout.addWidget(QLabel("Estándar de etiquetas: ID3v2.3 + Portada <Álbum>.png (.PNG)"))
        layout.addWidget(card)

        btn_row = QHBoxLayout()
        ok_btn = QPushButton("Cerrar")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.accept)
        btn_row.addStretch()
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)
