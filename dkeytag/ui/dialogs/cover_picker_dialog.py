"""Diálogo selector de portadas: Bandcamp primero, luego CAA y Discogs, o archivo local."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from dkeytag.core.tagger_engine import convert_image_to_png_bytes
from dkeytag.models import CoverCandidate
from dkeytag.services.cover_providers import fetch_ordered_covers
from dkeytag.ui.theme import apply_dark_titlebar


class _CoverSearchWorker(QThread):
    finished_covers = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(
        self,
        artist: str,
        album: str,
        release_id: str,
        discogs_token: str,
    ) -> None:
        super().__init__()
        self.artist = artist
        self.album = album
        self.release_id = release_id
        self.discogs_token = discogs_token

    def run(self) -> None:
        try:
            results = fetch_ordered_covers(
                self.artist,
                self.album,
                release_id=self.release_id,
                discogs_token=self.discogs_token,
            )
            self.finished_covers.emit(results)
        except Exception as exc:
            self.failed.emit(str(exc))


class CoverPickerDialog(QDialog):
    """Permite elegir portada en alta resolución (Bandcamp primero) o imagen local pulida."""

    def __init__(
        self,
        artist: str,
        album: str,
        release_id: str = "",
        discogs_token: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Buscar portada en alta resolución — DKeyTag")
        self.resize(840, 580)
        apply_dark_titlebar(self)

        self.selected_candidate: CoverCandidate | None = None
        self._worker: _CoverSearchWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        header = QLabel(f"Portadas para: {artist or '—'} — {album or '—'}")
        header.setObjectName("SectionTitle")
        local_btn = QPushButton("Elegir portada local pulida (.PNG/.JPG)...")
        local_btn.clicked.connect(self._choose_local)
        top_row.addWidget(header, 1)
        top_row.addWidget(local_btn)
        layout.addLayout(top_row)

        self.status_lbl = QLabel(
            "Buscando en orden DKeyTag: 1.º Bandcamp (alta resolución) → 2.º Cover Art Archive → 3.º Discogs..."
        )
        self.status_lbl.setObjectName("MutedLabel")
        layout.addWidget(self.status_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(12)
        scroll.setWidget(self.grid_container)
        layout.addWidget(scroll, 1)

        footer = QHBoxLayout()
        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.reject)
        footer.addStretch()
        footer.addWidget(close_btn)
        layout.addLayout(footer)

        self._worker = _CoverSearchWorker(artist, album, release_id, discogs_token)
        self._worker.finished_covers.connect(self._populate_covers)
        self._worker.failed.connect(lambda err: self.status_lbl.setText(f"Aviso de búsqueda: {err}"))
        self._worker.start()

    def _choose_local(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar portada local (se convertirá a .PNG)",
            "",
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not file_path:
            return
        p = Path(file_path)
        png_bytes, w, h = convert_image_to_png_bytes(p)
        self.selected_candidate = CoverCandidate(
            provider="Local",
            title=p.name,
            url=str(p),
            width=w,
            height=h,
            image_bytes=png_bytes,
            mime="image/png",
        )
        self.accept()

    def _populate_covers(self, candidates: list[CoverCandidate]) -> None:
        if not candidates:
            self.status_lbl.setText(
                "No se encontraron portadas en línea. Puedes elegir una portada local pulida con el botón superior."
            )
            return

        self.status_lbl.setText(
            f"Se encontraron {len(candidates)} opciones (siempre se guardará como <Álbum>.png)."
        )
        for idx, cand in enumerate(candidates):
            card = QFrame()
            card.setObjectName("Card")
            c_layout = QVBoxLayout(card)
            c_layout.setContentsMargins(10, 10, 10, 10)
            c_layout.setSpacing(6)

            img_lbl = QLabel()
            img_lbl.setFixedSize(180, 180)
            img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pix = QPixmap()
            pix.loadFromData(cand.image_bytes)
            img_lbl.setPixmap(
                pix.scaled(176, 176, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
            c_layout.addWidget(img_lbl, 0, Qt.AlignmentFlag.AlignCenter)

            prov_lbl = QLabel(f"{cand.provider}  •  {cand.resolution_text}")
            prov_lbl.setObjectName("BadgeViolet")
            prov_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            c_layout.addWidget(prov_lbl)

            title_lbl = QLabel(cand.title)
            title_lbl.setWordWrap(True)
            title_lbl.setObjectName("MutedLabel")
            c_layout.addWidget(title_lbl)

            pick_btn = QPushButton("Usar esta portada (.PNG)")
            pick_btn.setObjectName("PrimaryButton")
            pick_btn.clicked.connect(lambda _=False, c=cand: self._select(c))
            c_layout.addWidget(pick_btn)

            self.grid_layout.addWidget(card, idx // 3, idx % 3)

    def _select(self, candidate: CoverCandidate) -> None:
        self.selected_candidate = candidate
        self.accept()
