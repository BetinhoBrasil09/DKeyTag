"""Diálogo Revisar antes de guardar con Checklist de 8 puntos y alerta anti-match erróneo."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from dkeytag.core.workspace import WorkspaceManager
from dkeytag.models import AlbumJob
from dkeytag.ui.theme import apply_dark_titlebar


class ConfirmSaveDialog(QDialog):
    """Confirmación explícita obligatoria antes de escribir en la carpeta Música."""

    def __init__(
        self,
        album: AlbumJob,
        workspace: WorkspaceManager,
        destination_root: Path,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Revisar antes de guardar — DKeyTag")
        self.resize(700, 560)
        apply_dark_titlebar(self)

        plan = workspace.compute_album_plan(album, destination_root)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel(f"Confirmar guardado: {album.artist or '—'} — {album.album or '—'}")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        dest_lbl = QLabel(f"Destino exacto: {plan['album_dir']}")
        dest_lbl.setWordWrap(True)
        dest_lbl.setObjectName("MutedLabel")
        layout.addWidget(dest_lbl)

        # Alertas críticas (match rojo / archivos sin convertir / falta raíz)
        blocking_errors: list[str] = []
        if album.has_non_mp3:
            blocking_errors.append(
                "El disco tiene pistas sin convertir a MP3 (FLAC/WAV/etc.). Conviértelas en Herramientas > Convertidor."
            )
        if album.root_genre not in ("Metal", "Dark Electro"):
            blocking_errors.append(
                "Falta elegir la carpeta raíz obligatoria: Metal o Dark Electro."
            )
        if album.mb_match_confidence == "low":
            blocking_errors.append(
                f"ALERTA MATCH ROJO ({album.mb_matched_tracks}/{album.mb_total_tracks} pistas): "
                "MusicBrainz emparejó con un lanzamiento dudoso. NUNCA guardes con un match equivocado."
            )

        if blocking_errors:
            alert_frame = QFrame()
            alert_frame.setObjectName("AlertBannerRed")
            af_layout = QVBoxLayout(alert_frame)
            for err in blocking_errors:
                err_lbl = QLabel(f"• {err}")
                err_lbl.setWordWrap(True)
                err_lbl.setStyleSheet("color: #F4A9B0; font-weight: 600; background: transparent;")
                af_layout.addWidget(err_lbl)
            layout.addWidget(alert_frame)

        # Checklist de 8 puntos de Betinho Brasil
        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 14, 14, 14)
        c_layout.setSpacing(8)

        c_title = QLabel("Checklist obligatorio antes de guardar")
        c_title.setObjectName("SectionTitle")
        c_layout.addWidget(c_title)

        checks_spec = [
            (
                "Banda / Álbum / Año original correctos",
                bool(album.artist and album.album and album.year),
            ),
            (
                f"Género raíz correcto: {album.root_genre or 'Sin seleccionar (Metal o Dark Electro)'}",
                album.root_genre in ("Metal", "Dark Electro"),
            ),
            (
                "Pistas en orden, Title Case y corchetes [] en lugar de ()",
                len(album.tracks) > 0,
            ),
            (
                f"Género verificado en Metal Archives o Discogs: {album.genre or 'Sin definir'}",
                bool(album.genre),
            ),
            (
                f"Portada incrustada y archivo {plan['cover_filename']} (.PNG)",
                bool(album.cover_bytes),
            ),
            (
                "Carpeta destino: Música / Género / Banda / Álbum /",
                bool(album.root_genre and album.artist and album.album),
            ),
            (
                "Discnumber (TPOS) vacío; si es disco doble, tag consecutivo",
                True,
            ),
            (
                "Archivo vs Tag revisados (? -> ¿ y : -> ' - ' solo en archivo)",
                True,
            ),
        ]

        self.checkboxes: list[QCheckBox] = []
        for label_text, auto_ok in checks_spec:
            cb = QCheckBox(label_text)
            cb.setChecked(auto_ok)
            self.checkboxes.append(cb)
            c_layout.addWidget(cb)

        layout.addWidget(card)

        warn_lbl = QLabel(
            "Trabajando sobre una copia: los archivos originales en Descargas no serán tocados. "
            "Los cambios guardados en destino no se pueden deshacer automáticamente."
        )
        warn_lbl.setWordWrap(True)
        warn_lbl.setObjectName("MutedLabel")
        layout.addWidget(warn_lbl)

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("Cancelar y seguir revisando")
        cancel_btn.clicked.connect(self.reject)

        self.save_btn = QPushButton("Confirmar y Guardar en Música")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setEnabled(not blocking_errors)
        self.save_btn.clicked.connect(self._on_confirm)

        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

    def _on_confirm(self) -> None:
        self.accept()
