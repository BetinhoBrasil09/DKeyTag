"""Vista 1: Etiquetas — Editor principal de metadatos, portada y pistas por disco."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dkeytag.core.formatting import (
    build_track_filename,
    format_artist_name,
    format_tag_title,
)
from dkeytag.core.multidisc import recalculate_album_numbering
from dkeytag.core.tagger_engine import convert_image_to_png_bytes
from dkeytag.models import AlbumJob
from dkeytag.services.external_links import SUGGESTED_GENRES
from dkeytag.ui.icons import svg_icon


class _CoverDropLabel(QLabel):
    """Recuadro de portada que acepta arrastrar y soltar imágenes locales pulidas."""

    image_dropped = pyqtSignal(Path)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)
        self.setFixedSize(210, 210)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background-color: #17191F; border: 1px solid #313640; border-radius: 12px; color: #C7CBD1;"
        )
        self.setText("Sin portada\n\nArrastra aquí una\nportada (.PNG/.JPG)")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                self.image_dropped.emit(p)
                event.acceptProposedAction()
                return


class TagsView(QWidget):
    """Pestaña Etiquetas fiel a DKeyTag + selector de lotes y acciones MusicBrainz/Portadas."""

    add_files_requested = pyqtSignal()
    add_folder_requested = pyqtSignal()
    album_selected = pyqtSignal(str)
    search_musicbrainz_requested = pyqtSignal()
    search_covers_requested = pyqtSignal()
    open_metal_archives_requested = pyqtSignal()
    open_discogs_requested = pyqtSignal()
    album_edited = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._albums: list[AlbumJob] = []
        self._current_album: AlbumJob | None = None
        self._loading_ui = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        # Cabecera
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Etiquetas")
        title.setObjectName("ViewTitle")
        subtitle = QLabel("Revisa y organiza la información de tu música")
        subtitle.setObjectName("ViewSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col, 1)

        self.batch_combo = QComboBox()
        self.batch_combo.setMinimumWidth(240)
        self.batch_combo.currentIndexChanged.connect(self._on_batch_combo_changed)
        header.addWidget(self.batch_combo)

        btn_add_files = QPushButton("Añadir archivos")
        btn_add_files.setIcon(svg_icon("add_file"))
        btn_add_files.clicked.connect(self.add_files_requested.emit)

        btn_add_folder = QPushButton("Añadir carpeta")
        btn_add_folder.setIcon(svg_icon("add_folder"))
        btn_add_folder.clicked.connect(self.add_folder_requested.emit)

        header.addWidget(btn_add_files)
        header.addWidget(btn_add_folder)
        layout.addLayout(header)

        # Cuerpo superior: Portada izquierda + Formulario derecha
        top_card = QFrame()
        top_card.setObjectName("Card")
        top_layout = QHBoxLayout(top_card)
        top_layout.setContentsMargins(16, 16, 16, 16)
        top_layout.setSpacing(22)

        # Columna Portada
        cover_col = QVBoxLayout()
        cover_col.setSpacing(8)
        self.cover_box = _CoverDropLabel()
        self.cover_box.image_dropped.connect(self._load_local_cover_path)
        cover_col.addWidget(self.cover_box)

        self.cover_meta_lbl = QLabel("Portada: <Álbum>.png (.PNG)")
        self.cover_meta_lbl.setObjectName("MutedLabel")
        self.cover_meta_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cover_col.addWidget(self.cover_meta_lbl)

        btn_change_cover = QPushButton("Cambiar portada")
        btn_change_cover.setIcon(svg_icon("image"))
        btn_change_cover.clicked.connect(self._pick_local_cover)
        cover_col.addWidget(btn_change_cover)

        btn_online_cover = QPushButton("Buscar portada (Bandcamp)")
        btn_online_cover.setIcon(svg_icon("search"))
        btn_online_cover.clicked.connect(self.search_covers_requested.emit)
        cover_col.addWidget(btn_online_cover)

        top_layout.addLayout(cover_col)

        # Columna Formulario
        form_col = QVBoxLayout()
        form_col.setSpacing(10)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)

        self.artist_edit = QLineEdit()
        self.artist_edit.setPlaceholderText("Ej. Arch Enemy")
        self.artist_edit.textChanged.connect(self._on_field_changed)

        self.album_edit = QLineEdit()
        self.album_edit.setPlaceholderText("Ej. Blood Dynasty")
        self.album_edit.textChanged.connect(self._on_field_changed)

        year_row = QHBoxLayout()
        self.year_spin = QSpinBox()
        self.year_spin.setRange(1900, 2100)
        self.year_spin.setValue(2025)
        self.year_spin.setFixedWidth(110)
        self.year_spin.valueChanged.connect(self._on_field_changed)

        self.mb_btn = QPushButton("Buscar en MusicBrainz")
        self.mb_btn.setObjectName("PrimaryButton")
        self.mb_btn.setIcon(svg_icon("search"))
        self.mb_btn.clicked.connect(self.search_musicbrainz_requested.emit)

        self.match_badge = QLabel("Sin consultar")
        self.match_badge.setObjectName("BadgeViolet")

        year_row.addWidget(self.year_spin)
        year_row.addSpacing(8)
        year_row.addWidget(self.mb_btn)
        year_row.addWidget(self.match_badge)
        year_row.addStretch()

        genre_row = QHBoxLayout()
        self.genre_combo = QComboBox()
        self.genre_combo.setEditable(True)
        self.genre_combo.addItems([""] + SUGGESTED_GENRES)
        self.genre_combo.currentTextChanged.connect(self._on_field_changed)

        btn_ma = QPushButton("Metal Archives")
        btn_ma.setIcon(svg_icon("external"))
        btn_ma.clicked.connect(self.open_metal_archives_requested.emit)

        btn_dc = QPushButton("Discogs")
        btn_dc.setIcon(svg_icon("external"))
        btn_dc.clicked.connect(self.open_discogs_requested.emit)

        genre_row.addWidget(self.genre_combo, 1)
        genre_row.addWidget(btn_ma)
        genre_row.addWidget(btn_dc)

        root_row = QHBoxLayout()
        self.root_genre_combo = QComboBox()
        self.root_genre_combo.addItems(["Sin confirmar", "Metal", "Dark Electro"])
        self.root_genre_combo.currentTextChanged.connect(self._on_field_changed)

        self.multidisc_label = QLabel("Discos múltiples:")
        self.multidisc_label.setObjectName("MutedLabel")
        self.multidisc_combo = QComboBox()
        self.multidisc_combo.addItems(["Separados por CD (CD 1 / CD 2)", "Juntos en carpeta del álbum"])
        self.multidisc_combo.currentIndexChanged.connect(self._on_multidisc_changed)

        root_row.addWidget(self.root_genre_combo, 1)
        root_row.addSpacing(10)
        root_row.addWidget(self.multidisc_label)
        root_row.addWidget(self.multidisc_combo, 1)

        form.addRow("Artista", self.artist_edit)
        form.addRow("Álbum", self.album_edit)
        form.addRow("Año original", year_row)
        form.addRow("Género (tag)", genre_row)
        form.addRow("Carpeta raíz", root_row)

        form_col.addLayout(form)

        # Barra de herramientas rápidas de título
        actions_row = QHBoxLayout()
        btn_normalize_titles = QPushButton("Aplicar reglas DKeyTag a todas las pistas (Title Case + [])")
        btn_normalize_titles.clicked.connect(self._reformat_all_tracks)
        actions_row.addWidget(btn_normalize_titles)
        actions_row.addStretch()
        form_col.addLayout(actions_row)

        top_layout.addLayout(form_col, 1)
        layout.addWidget(top_card)

        # Tabla de pistas
        self.tracks_table = QTableWidget(0, 6)
        self.tracks_table.setAlternatingRowColors(True)
        self.tracks_table.setHorizontalHeaderLabels(
            ["CD", "#", "Tag TRCK", "Título (Tag ID3v2.3 — editable)", "Archivo Windows (vista previa)", "Duración"]
        )
        self.tracks_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tracks_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tracks_table.setColumnWidth(0, 48)
        self.tracks_table.setColumnWidth(1, 52)
        self.tracks_table.setColumnWidth(2, 82)
        self.tracks_table.setColumnWidth(5, 82)
        self.tracks_table.verticalHeader().setVisible(False)
        self.tracks_table.itemChanged.connect(self._on_track_item_edited)
        layout.addWidget(self.tracks_table, 1)

    def set_albums(self, albums: list[AlbumJob], active_album: AlbumJob | None) -> None:
        self._loading_ui = True
        self._albums = albums
        self.batch_combo.clear()
        if not albums:
            self.batch_combo.addItem("Sin discos cargados (arrastra a Archivos)")
            self._current_album = None
            self._clear_form()
            self._loading_ui = False
            return

        active_idx = 0
        for idx, alb in enumerate(albums):
            label = f"Disco {idx + 1}: {alb.artist or 'Artista'} — {alb.album or alb.source_label} ({len(alb.tracks)} pistas)"
            self.batch_combo.addItem(label, alb.id)
            if active_album and alb.id == active_album.id:
                active_idx = idx
        self.batch_combo.setCurrentIndex(active_idx)
        self._loading_ui = False
        self.load_album(albums[active_idx])

    def _on_batch_combo_changed(self, idx: int) -> None:
        if self._loading_ui or idx < 0 or idx >= len(self._albums):
            return
        self.album_selected.emit(self._albums[idx].id)

    def _clear_form(self) -> None:
        self.artist_edit.setText("")
        self.album_edit.setText("")
        self.year_spin.setValue(2025)
        self.genre_combo.setCurrentText("")
        self.root_genre_combo.setCurrentIndex(0)
        self.cover_box.setPixmap(QPixmap())
        self.cover_box.setText("Sin portada\n\nArrastra aquí una\nportada (.PNG/.JPG)")
        self.cover_meta_lbl.setText("Portada: <Álbum>.png (.PNG)")
        self.match_badge.setText("Sin consultar")
        self.match_badge.setObjectName("BadgeViolet")
        self.tracks_table.setRowCount(0)

    def load_album(self, album: AlbumJob | None) -> None:
        self._loading_ui = True
        self._current_album = album
        if album is None:
            self._clear_form()
            self._loading_ui = False
            return

        self.artist_edit.setText(album.artist)
        self.album_edit.setText(album.album)
        try:
            yr = int(album.year[:4]) if album.year else 2025
        except ValueError:
            yr = 2025
        self.year_spin.setValue(max(1900, min(2100, yr)))
        self.genre_combo.setCurrentText(album.genre)

        if album.root_genre in ("Metal", "Dark Electro"):
            self.root_genre_combo.setCurrentText(album.root_genre)
        else:
            self.root_genre_combo.setCurrentIndex(0)

        self.multidisc_combo.setCurrentIndex(0 if album.multidisc_mode == "separated" else 1)
        self.multidisc_label.setVisible(album.is_multidisc_detected)
        self.multidisc_combo.setVisible(album.is_multidisc_detected)

        self._refresh_cover_preview()
        self._refresh_match_badge()
        self._populate_tracks_table()
        self._loading_ui = False

    def _refresh_cover_preview(self) -> None:
        if self._current_album and self._current_album.cover_bytes:
            pix = QPixmap()
            pix.loadFromData(self._current_album.cover_bytes)
            self.cover_box.setPixmap(
                pix.scaled(204, 204, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
            raw_source = self._current_album.cover_source or ""
            if raw_source.startswith("Archivo local"):
                source = "Archivo local"
            elif raw_source.startswith("Incrustada"):
                source = "Incrustada en MP3"
            elif raw_source:
                source = raw_source
            else:
                source = "Local"
            self.cover_meta_lbl.setText(
                f"{self._current_album.cover_width}×{self._current_album.cover_height} px • {source}"
            )
        else:
            self.cover_box.setPixmap(QPixmap())
            self.cover_box.setText("Sin portada\n\nArrastra aquí una\nportada (.PNG/.JPG)")
            self.cover_meta_lbl.setText("Portada: <Álbum>.png (.PNG)")

    def _refresh_match_badge(self) -> None:
        alb = self._current_album
        if not alb or alb.mb_match_confidence == "none":
            self.match_badge.setText("Sin consultar")
            self.match_badge.setObjectName("BadgeViolet")
        elif alb.mb_match_confidence == "high":
            self.match_badge.setText(f"Match OK ({alb.mb_matched_tracks}/{alb.mb_total_tracks})")
            self.match_badge.setObjectName("BadgeGreen")
        elif alb.mb_match_confidence == "medium":
            self.match_badge.setText(f"Revisar ({alb.mb_matched_tracks}/{alb.mb_total_tracks})")
            self.match_badge.setObjectName("BadgeAmber")
        else:
            self.match_badge.setText(f"ROJO ({alb.mb_matched_tracks}/{alb.mb_total_tracks})")
            self.match_badge.setObjectName("BadgeRed")
        self.match_badge.style().unpolish(self.match_badge)
        self.match_badge.style().polish(self.match_badge)

    def _populate_tracks_table(self) -> None:
        alb = self._current_album
        if not alb:
            self.tracks_table.setRowCount(0)
            return
        recalculate_album_numbering(alb)
        self.tracks_table.blockSignals(True)
        self.tracks_table.setRowCount(len(alb.tracks))
        for row, trk in enumerate(alb.tracks):
            cd_item = QTableWidgetItem(f"CD {trk.disc_number}")
            cd_item.setFlags(cd_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            num_item = QTableWidgetItem(f"{trk.file_track_number:02d}")
            num_item.setFlags(num_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            trck_item = QTableWidgetItem(trk.tag_track_str)
            trck_item.setFlags(trck_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            tag_title = trk.formatted_title or trk.raw_title
            title_item = QTableWidgetItem(tag_title)

            ext = ".mp3" if trk.ext == ".mp3" else trk.ext
            win_name = build_track_filename(trk.file_track_number, tag_title, ext=ext)
            if trk.target_subfolder:
                win_name = f"{trk.target_subfolder}/{win_name}"
            file_item = QTableWidgetItem(win_name)
            file_item.setFlags(file_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            dur_item = QTableWidgetItem(trk.duration_text())
            dur_item.setFlags(dur_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            dur_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            self.tracks_table.setItem(row, 0, cd_item)
            self.tracks_table.setItem(row, 1, num_item)
            self.tracks_table.setItem(row, 2, trck_item)
            self.tracks_table.setItem(row, 3, title_item)
            self.tracks_table.setItem(row, 4, file_item)
            self.tracks_table.setItem(row, 5, dur_item)
        self.tracks_table.blockSignals(False)

    def _on_field_changed(self) -> None:
        if self._loading_ui or not self._current_album:
            return
        self._current_album.artist = format_artist_name(self.artist_edit.text())
        self._current_album.album_artist = self._current_album.artist
        self._current_album.album = self.album_edit.text().strip()
        self._current_album.year = str(self.year_spin.value())
        self._current_album.genre = self.genre_combo.currentText().strip()
        root_val = self.root_genre_combo.currentText()
        self._current_album.root_genre = root_val if root_val in ("Metal", "Dark Electro") else ""
        self.album_edited.emit()

    def _on_multidisc_changed(self, idx: int) -> None:
        if self._loading_ui or not self._current_album:
            return
        self._current_album.multidisc_mode = "separated" if idx == 0 else "merged"
        self._populate_tracks_table()
        self.album_edited.emit()

    def _on_track_item_edited(self, item: QTableWidgetItem) -> None:
        if self._loading_ui or not self._current_album or item.column() != 3:
            return
        row = item.row()
        if 0 <= row < len(self._current_album.tracks):
            trk = self._current_album.tracks[row]
            trk.formatted_title = item.text().strip()
            ext = ".mp3" if trk.ext == ".mp3" else trk.ext
            win_name = build_track_filename(trk.file_track_number, trk.formatted_title, ext=ext)
            if trk.target_subfolder:
                win_name = f"{trk.target_subfolder}/{win_name}"
            self.tracks_table.blockSignals(True)
            self.tracks_table.setItem(row, 4, QTableWidgetItem(win_name))
            self.tracks_table.blockSignals(False)
            self.album_edited.emit()

    def _reformat_all_tracks(self) -> None:
        if not self._current_album:
            return
        for trk in self._current_album.tracks:
            src = trk.formatted_title or trk.raw_title
            trk.formatted_title = format_tag_title(src, from_raw_filename=False, album=self._current_album.album)
        self._populate_tracks_table()
        self.album_edited.emit()

    def _pick_local_cover(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar portada local (se convertirá a .PNG)",
            "",
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if file_path:
            self._load_local_cover_path(Path(file_path))

    def _load_local_cover_path(self, path: Path) -> None:
        if not self._current_album:
            return
        try:
            png_bytes, w, h = convert_image_to_png_bytes(path)
        except Exception:
            return
        self._current_album.cover_bytes = png_bytes
        self._current_album.cover_width = w
        self._current_album.cover_height = h
        self._current_album.cover_source = f"Local ({path.name})"
        self._refresh_cover_preview()
        self.album_edited.emit()
