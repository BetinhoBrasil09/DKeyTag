"""Diálogo Rippear CD para DKeyTag (Herramientas > Rippear CD)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from dkeytag import APP_NAME
from dkeytag.config import AppSettings
from dkeytag.core.cd_ripper import (
    CDRipError,
    find_freaccmd,
    freaccmd_supports_cd,
    list_cd_drives,
    rip_disc,
)
from dkeytag.core.workspace import WorkspaceManager
from dkeytag.models import AlbumJob
from dkeytag.ui.theme import apply_dark_titlebar


class _RipWorker(QThread):
    """Rippea en segundo plano para no congelar la ventana."""

    log_msg = pyqtSignal(str)
    done = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, freaccmd: Path, drive_index: int, out_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self._freaccmd = freaccmd
        self._drive_index = drive_index
        self._out_dir = out_dir

    def run(self) -> None:
        try:
            files = rip_disc(
                self._freaccmd,
                self._drive_index,
                self._out_dir,
                progress_cb=self.log_msg.emit,
            )
        except CDRipError as exc:
            self.failed.emit(str(exc))
            return
        self.done.emit([str(p) for p in files])


class RipCdDialog(QDialog):
    """Rippea un CD a FLAC master y lo deja como disco nuevo en DKeyTag.

    Flujo: fre:ac rippea a FLAC (sin pérdidas, una sola lectura del CD)
    en la copia de trabajo. Si el formato elegido es MP3, DKeyTag
    convierte esos FLAC a MP3 320 kbps 44.1 kHz ID3v2.3 con su
    convertidor FFmpeg verificado. Si es FLAC, los FLAC quedan como
    disco de trabajo y el guardado en Música pedirá convertir (la
    colección es MP3).
    """

    def __init__(self, settings: AppSettings, workspace: WorkspaceManager, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.workspace = workspace
        self.ripped_album: AlbumJob | None = None
        self._worker: _RipWorker | None = None
        self._rip_dir: Path | None = None

        self.setWindowTitle("Rippear CD — DKeyTag")
        self.resize(640, 480)
        apply_dark_titlebar(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Rippear CD de audio")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        layout.addWidget(
            QLabel(
                "Lee el CD una sola vez a FLAC sin pérdidas y lo deja como disco "
                "nuevo para revisar en Etiquetas, con tus reglas de siempre."
            )
        )

        drive_row = QHBoxLayout()
        drive_row.addWidget(QLabel("Unidad de CD:"))
        self.drive_combo = QComboBox()
        self._drives = list_cd_drives()
        if not self._drives:
            self.drive_combo.addItem("No se detectó unidad de CD/DVD")
        for drv in self._drives:
            self.drive_combo.addItem(drv.label, drv.index)
        if self._drives:
            idx = settings.ripper_drive_index
            self.drive_combo.setCurrentIndex(idx if 0 <= idx < len(self._drives) else 0)
        drive_row.addWidget(self.drive_combo, 1)
        layout.addLayout(drive_row)

        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Formato al rippear:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["MP3 320 kbps (colección)", "FLAC (master sin pérdidas)"])
        self.format_combo.setCurrentIndex(0 if settings.ripper_format == "MP3" else 1)
        fmt_row.addWidget(self.format_combo, 1)
        layout.addLayout(fmt_row)

        self.cb_keep_master = QCheckBox("Conservar el master FLAC tras convertir a MP3 (respaldo en la copia de trabajo)")
        self.cb_keep_master.setChecked(settings.ripper_keep_flac_master)
        layout.addWidget(self.cb_keep_master)

        self.info_lbl = QLabel()
        self.info_lbl.setWordWrap(True)
        self.info_lbl.setObjectName("MutedLabel")
        layout.addWidget(self.info_lbl)

        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        layout.addWidget(self.log_edit, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.close_btn = QPushButton("Cerrar")
        self.close_btn.clicked.connect(self.reject)
        self.rip_btn = QPushButton("Rippear CD")
        self.rip_btn.setObjectName("PrimaryButton")
        self.rip_btn.clicked.connect(self._on_rip)
        btn_row.addWidget(self.close_btn)
        btn_row.addWidget(self.rip_btn)
        layout.addLayout(btn_row)

        self._freaccmd = find_freaccmd()
        if self._freaccmd is None:
            self.info_lbl.setText(
                "fre:ac no detectado. Instálalo (gratis) desde https://freac.org "
                "o con: winget install fre:ac — luego vuelve a abrir este diálogo."
            )
            self.rip_btn.setEnabled(False)
        elif not freaccmd_supports_cd(self._freaccmd):
            self.info_lbl.setText(
                f"Se encontró {self._freaccmd}, pero este freaccmd no sabe rippear CD "
                "(le faltan -cd/-track). Actualiza fre:ac a la versión 1.1.x."
            )
            self.rip_btn.setEnabled(False)
        else:
            self.info_lbl.setText(f"Motor listo: {self._freaccmd} (fre:ac).")
        if not self._drives:
            self.rip_btn.setEnabled(False)

    def _log(self, text: str) -> None:
        self.log_edit.append(text)

    def _on_rip(self) -> None:
        if self._freaccmd is None or not self._drives:
            return
        drive_index = self.drive_combo.currentData()
        if drive_index is None:
            return
        self.settings.ripper_drive_index = int(drive_index)
        self.settings.ripper_format = "MP3" if self.format_combo.currentIndex() == 0 else "FLAC"
        self.settings.ripper_keep_flac_master = self.cb_keep_master.isChecked()
        self.settings.save()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._rip_dir = self.workspace.session_dir / "rip" / stamp
        self.rip_btn.setEnabled(False)
        self.close_btn.setEnabled(False)
        self._log(f"Rippeando unidad {drive_index} a FLAC en copia de trabajo...")
        self._worker = _RipWorker(self._freaccmd, int(drive_index), self._rip_dir, parent=self)
        self._worker.log_msg.connect(self._log)
        self._worker.done.connect(self._on_rip_done)
        self._worker.failed.connect(self._on_rip_failed)
        self._worker.start()

    def _on_rip_done(self, paths: list[str]) -> None:
        self._log(f"Rippeadas {len(paths)} pistas a FLAC.")
        assert self._rip_dir is not None
        jobs, logs = self.workspace.ingest_paths([self._rip_dir], self.settings)
        for line in logs:
            self._log(line)
        if not jobs:
            self._on_rip_failed(
                "El CD se rippeó pero DKeyTag no reconoció ningún disco en los archivos."
            )
            return
        job = jobs[0]
        if self.settings.ripper_format == "MP3":
            count = self.workspace.convert_album_tracks_to_mp3(
                job, self.settings, keep_original=self.settings.ripper_keep_flac_master
            )
            self._log(f"Convertidas {count} pistas a MP3 320 kbps 44.1 kHz ID3v2.3.")
            if self.settings.ripper_keep_flac_master:
                self._log("El master FLAC queda guardado en la copia de trabajo como respaldo.")
        else:
            self._log(
                "Formato FLAC: el disco queda en FLAC. Para guardarlo en Música "
                "habrá que convertirlo a MP3 (la colección es MP3)."
            )
        self.ripped_album = job
        QMessageBox.information(
            self,
            "CD rippeado",
            f"Disco listo para revisar en Etiquetas: "
            f"{job.artist or '—'} — {job.album or 'sin título'} ({len(job.tracks)} pistas).",
        )
        self.accept()

    def _on_rip_failed(self, message: str) -> None:
        self._log(f"ERROR: {message}")
        QMessageBox.critical(self, "No se pudo rippear el CD", message)
        self.rip_btn.setEnabled(True)
        self.close_btn.setEnabled(True)
