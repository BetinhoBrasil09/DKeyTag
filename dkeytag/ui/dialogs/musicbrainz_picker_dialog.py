"""Diálogo de búsqueda MusicBrainz con semáforo anti-match erróneo."""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from dkeytag.models import AlbumJob, MusicBrainzReleaseMatch
from dkeytag.services.musicbrainz_client import search_musicbrainz_releases
from dkeytag.ui.theme import apply_dark_titlebar


class _MBSearchWorker(QThread):
    finished_results = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, album: AlbumJob) -> None:
        super().__init__()
        self.album = album

    def run(self) -> None:
        try:
            results = search_musicbrainz_releases(self.album, limit=8)
            self.finished_results.emit(results)
        except Exception as exc:
            self.failed.emit(str(exc))


class MusicBrainzPickerDialog(QDialog):
    """Permite revisar y elegir un lanzamiento de MusicBrainz antes de aplicarlo a la copia."""

    def __init__(self, album: AlbumJob, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Buscar lanzamiento en MusicBrainz — DKeyTag")
        self.resize(920, 520)
        apply_dark_titlebar(self)

        self.album = album
        self.results: list[MusicBrainzReleaseMatch] = []
        self.selected_match: MusicBrainzReleaseMatch | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        self.status_lbl = QLabel(
            f"Consultando MusicBrainz para '{album.artist}' — '{album.album}' ({len(album.tracks)} pistas)..."
        )
        self.status_lbl.setObjectName("MutedLabel")
        layout.addWidget(self.status_lbl)

        self.table = QTableWidget(0, 7)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setHorizontalHeaderLabels(
            ["Coincidencia", "Artista", "Álbum", "Año Orig.", "Pistas", "Discos", "País / Sello"]
        )
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, 1)

        btn_row = QHBoxLayout()
        warn = QLabel(
            "Regla de seguridad: si el resultado está en ROJO (ej. 0 coincidencias), NO lo apliques."
        )
        warn.setObjectName("MutedLabel")
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton("Aplicar metadatos a copia de trabajo")
        self.apply_btn.setObjectName("PrimaryButton")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._on_apply)

        btn_row.addWidget(warn, 1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.apply_btn)
        layout.addLayout(btn_row)

        self.table.itemSelectionChanged.connect(self._on_selection)

        self._worker = _MBSearchWorker(album)
        self._worker.finished_results.connect(self._populate)
        self._worker.failed.connect(lambda err: self.status_lbl.setText(f"No se pudo consultar MusicBrainz: {err}"))
        self._worker.start()

    def _populate(self, results: list[MusicBrainzReleaseMatch]) -> None:
        self.results = results
        if not results:
            self.status_lbl.setText("Sin resultados en MusicBrainz para esta búsqueda.")
            return
        self.status_lbl.setText(f"Se encontraron {len(results)} lanzamientos candidatos:")
        self.table.setRowCount(len(results))
        local_n = len(self.album.tracks)
        for row, match in enumerate(results):
            if match.confidence == "high":
                badge = f"ALTA ({match.matched_tracks}/{local_n})"
            elif match.confidence == "medium":
                badge = f"MEDIA ({match.matched_tracks}/{local_n})"
            else:
                badge = f"ROJA / BAJA ({match.matched_tracks}/{local_n})"

            self.table.setItem(row, 0, QTableWidgetItem(badge))
            self.table.setItem(row, 1, QTableWidgetItem(match.artist))
            self.table.setItem(row, 2, QTableWidgetItem(match.title))
            self.table.setItem(row, 3, QTableWidgetItem(match.original_year or match.edition_year))
            self.table.setItem(row, 4, QTableWidgetItem(str(match.total_tracks)))
            self.table.setItem(row, 5, QTableWidgetItem(str(match.media_count)))
            self.table.setItem(row, 6, QTableWidgetItem(f"{match.country or '—'} / {match.label or '—'}"))

        if results:
            self.table.selectRow(0)

    def _on_selection(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        self.apply_btn.setEnabled(bool(rows))

    def _on_apply(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        self.selected_match = self.results[idx]
        self.accept()
