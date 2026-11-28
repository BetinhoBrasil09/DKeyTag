"""Diálogo Vista previa de cambios (Tag exacto vs Nombre de archivo Windows)."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from dkeytag.core.workspace import WorkspaceManager
from dkeytag.models import AlbumJob
from dkeytag.ui.theme import apply_dark_titlebar


class PreviewChangesDialog(QDialog):
    """Muestra pista por pista los tags ID3v2.3 vs los nombres finales de archivo."""

    def __init__(
        self,
        album: AlbumJob,
        workspace: WorkspaceManager,
        destination_root: Path,
        digits: int = 2,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Vista previa de cambios — DKeyTag")
        self.resize(980, 620)
        apply_dark_titlebar(self)

        plan = workspace.compute_album_plan(album, destination_root, digits=digits)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # Cabecera resumen del disco
        header_card = QFrame()
        header_card.setObjectName("Card")
        hc_layout = QHBoxLayout(header_card)
        hc_layout.setContentsMargins(14, 14, 14, 14)
        hc_layout.setSpacing(16)

        cover_lbl = QLabel()
        cover_lbl.setFixedSize(92, 92)
        cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cover_lbl.setStyleSheet("background-color: #16181D; border: 1px solid #313640; border-radius: 8px;")
        if album.cover_bytes:
            pix = QPixmap()
            pix.loadFromData(album.cover_bytes)
            cover_lbl.setPixmap(
                pix.scaled(90, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            cover_lbl.setText("Sin\nportada")
        hc_layout.addWidget(cover_lbl)

        info_col = QVBoxLayout()
        title_lbl = QLabel(f"{album.artist or 'Artista'} — {album.album or 'Álbum'}")
        title_lbl.setObjectName("SectionTitle")
        meta_lbl = QLabel(
            f"Año original: {album.year or '—'}  |  Género tag: {album.genre or '—'}  |  "
            f"Carpeta raíz: {album.root_genre or 'Sin confirmar'}  |  Formato: ID3v2.3 (TPOS vacío)"
        )
        meta_lbl.setObjectName("MutedLabel")
        dest_lbl = QLabel(f"Carpeta destino: {plan['album_dir']}")
        dest_lbl.setWordWrap(True)
        cover_name_lbl = QLabel(
            f"Portada: {plan['cover_filename']} "
            f"({album.cover_width}×{album.cover_height} px)" if album.cover_bytes else "Portada: No seleccionada"
        )
        cover_name_lbl.setObjectName("MutedLabel")

        info_col.addWidget(title_lbl)
        info_col.addWidget(meta_lbl)
        info_col.addWidget(dest_lbl)
        info_col.addWidget(cover_name_lbl)
        hc_layout.addLayout(info_col, 1)
        layout.addWidget(header_card)

        # Tabla comparativa pista por pista
        table = QTableWidget(len(plan["tracks"]), 5)  # type: ignore[arg-type]
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setHorizontalHeaderLabels(
            ["TRCK (Tag)", "Subcarpeta", "Título en Tag (ID3v2.3)", "Archivo Windows final", "TPOS (Disco)"]
        )
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().setVisible(False)

        for row, item in enumerate(plan["tracks"]):  # type: ignore[arg-type]
            table.setItem(row, 0, QTableWidgetItem(str(item["tag_track_str"])))
            table.setItem(row, 1, QTableWidgetItem(item["subfolder"] or "— (Raíz álbum)"))
            table.setItem(row, 2, QTableWidgetItem(str(item["tag_title"])))
            table.setItem(row, 3, QTableWidgetItem(str(item["filename"])))
            table.setItem(row, 4, QTableWidgetItem("Vacío (borrado)"))

        layout.addWidget(table, 1)

        btn_row = QHBoxLayout()
        note = QLabel("Solo es vista previa: ningún archivo en destino ha sido modificado todavía.")
        note.setObjectName("MutedLabel")
        close_btn = QPushButton("Cerrar vista previa")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(note)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
