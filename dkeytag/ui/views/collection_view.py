"""Vista 3: Colección — Explorador real de Metal y Dark Electro (Tarjetas y Lista)."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dkeytag.config import AppSettings
from dkeytag.core.collection_scanner import CollectionAlbumEntry, scan_music_collection
from dkeytag.ui.icons import svg_icon


class CollectionView(QWidget):
    """Pestaña Colección con filtros Todos / Metal / Dark Electro, buscador, Tarjetas y Lista."""

    load_album_into_workspace = pyqtSignal(Path)

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._entries: list[CollectionAlbumEntry] = []
        self._filtered: list[CollectionAlbumEntry] = []
        self._active_root_filter = "Todos"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        # Cabecera + Buscador
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Colección")
        title.setObjectName("ViewTitle")
        self.stats_lbl = QLabel("Tus álbumes, organizados a tu manera (0 bandas · 0 discos · 0 pistas)")
        self.stats_lbl.setObjectName("ViewSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(self.stats_lbl)
        header.addLayout(title_col, 1)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar banda, álbum o pista...")
        self.search_edit.setMinimumWidth(270)
        self.search_edit.textChanged.connect(self._apply_filters)
        header.addWidget(self.search_edit)

        btn_refresh = QPushButton("Actualizar")
        btn_refresh.clicked.connect(self.reload_collection)
        header.addWidget(btn_refresh)
        layout.addLayout(header)

        # Barra de filtros + Toggle Tarjetas/Lista + Orden
        bar = QHBoxLayout()
        self.btn_all = QPushButton("Todos")
        self.btn_metal = QPushButton("Metal")
        self.btn_dark = QPushButton("Dark Electro")
        for b, key in ((self.btn_all, "Todos"), (self.btn_metal, "Metal"), (self.btn_dark, "Dark Electro")):
            b.setObjectName("FilterPill")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self._set_root_filter(k))
            bar.addWidget(b)
        self.btn_all.setChecked(True)

        bar.addStretch()

        self.btn_grid = QPushButton()
        self.btn_grid.setIcon(svg_icon("grid"))
        self.btn_grid.setObjectName("FilterPill")
        self.btn_grid.setCheckable(True)
        self.btn_grid.setChecked(True)
        self.btn_grid.setToolTip("Vista en tarjetas")
        self.btn_grid.clicked.connect(lambda: self._set_view_mode(0))

        self.btn_list = QPushButton()
        self.btn_list.setIcon(svg_icon("list"))
        self.btn_list.setObjectName("FilterPill")
        self.btn_list.setCheckable(True)
        self.btn_list.setToolTip("Vista en lista")
        self.btn_list.clicked.connect(lambda: self._set_view_mode(1))

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Álbum (A - Z)", "Banda (A - Z)", "Año (Reciente)"])
        self.sort_combo.currentIndexChanged.connect(self._apply_filters)

        bar.addWidget(self.btn_grid)
        bar.addWidget(self.btn_list)
        bar.addSpacing(8)
        bar.addWidget(self.sort_combo)
        layout.addLayout(bar)

        # Pila de vistas: 0 = Tarjetas, 1 = Lista
        self.stack = QStackedWidget()

        self.cards_scroll = QScrollArea()
        self.cards_scroll.setWidgetResizable(True)
        self.cards_container = QWidget()
        self.cards_grid = QGridLayout(self.cards_container)
        self.cards_grid.setSpacing(14)
        self.cards_scroll.setWidget(self.cards_container)
        self.stack.addWidget(self.cards_scroll)

        self.list_table = QTableWidget(0, 6)
        self.list_table.setAlternatingRowColors(True)
        self.list_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.list_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.list_table.setHorizontalHeaderLabels(
            ["Raíz", "Banda", "Álbum", "Año", "Género", "Pistas"]
        )
        self.list_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.list_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.list_table.verticalHeader().setVisible(False)
        self.list_table.cellDoubleClicked.connect(self._on_list_double_clicked)
        self.stack.addWidget(self.list_table)

        layout.addWidget(self.stack, 1)

    def _set_root_filter(self, key: str) -> None:
        self._active_root_filter = key
        self.btn_all.setChecked(key == "Todos")
        self.btn_metal.setChecked(key == "Metal")
        self.btn_dark.setChecked(key == "Dark Electro")
        self._apply_filters()

    def _set_view_mode(self, mode_idx: int) -> None:
        self.btn_grid.setChecked(mode_idx == 0)
        self.btn_list.setChecked(mode_idx == 1)
        self.stack.setCurrentIndex(mode_idx)

    def reload_collection(self) -> None:
        dest = Path(self.settings.destination_root)
        stats = scan_music_collection(dest, self.settings.root_genres)
        self._entries = stats.entries
        self.stats_lbl.setText(
            f"Carpeta: {dest}  •  {stats.total_bands} bandas · {stats.total_albums} discos · {stats.total_tracks} pistas"
        )
        self._apply_filters()

    def _apply_filters(self) -> None:
        q = self.search_edit.text().strip().lower()
        filtered: list[CollectionAlbumEntry] = []
        for e in self._entries:
            if self._active_root_filter != "Todos" and e.root_genre != self._active_root_filter:
                continue
            if q:
                haystack = " ".join([e.artist, e.album, e.genre, *e.track_titles]).lower()
                if q not in haystack:
                    continue
            filtered.append(e)

        sort_idx = self.sort_combo.currentIndex()
        if sort_idx == 0:
            filtered.sort(key=lambda x: x.album.lower())
        elif sort_idx == 1:
            filtered.sort(key=lambda x: (x.artist.lower(), x.album.lower()))
        else:
            filtered.sort(key=lambda x: (x.year or "0000"), reverse=True)

        self._filtered = filtered
        self._render_cards()
        self._render_list()

    def _render_cards(self) -> None:
        while self.cards_grid.count():
            item = self.cards_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self._filtered:
            empty = QLabel(
                "Aún no hay álbumes guardados que coincidan con el filtro en tu carpeta Música.\n"
                "Cuando guardes un disco desde Etiquetas/Revisar, aparecerá aquí con su portada."
            )
            empty.setObjectName("MutedLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.cards_grid.addWidget(empty, 0, 0)
            return

        cols = 4
        for idx, entry in enumerate(self._filtered):
            card = QFrame()
            card.setObjectName("Card")
            card.setFixedWidth(220)
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(10, 10, 10, 10)
            c_lay.setSpacing(6)

            cover_lbl = QLabel()
            cover_lbl.setFixedSize(198, 198)
            cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cover_lbl.setStyleSheet("background-color: #16181D; border-radius: 8px; color: #C7CBD1;")
            pix = QPixmap()
            if entry.cover_path and entry.cover_path.exists():
                pix.load(str(entry.cover_path))
            elif entry.cover_bytes:
                pix.loadFromData(entry.cover_bytes)
            if not pix.isNull():
                cover_lbl.setPixmap(
                    pix.scaled(198, 198, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
            else:
                cover_lbl.setText("Sin portada")
            c_lay.addWidget(cover_lbl)

            band_lbl = QLabel(entry.artist)
            band_lbl.setStyleSheet("font-weight: 600; font-size: 14px; background: transparent;")
            alb_lbl = QLabel(entry.album)
            alb_lbl.setWordWrap(True)
            alb_lbl.setObjectName("MutedLabel")
            meta_lbl = QLabel(f"{entry.year or '—'} · {entry.track_count} pistas · {entry.root_genre}")
            meta_lbl.setObjectName("MutedLabel")

            open_btn = QPushButton("Editar copia")
            open_btn.clicked.connect(lambda _=False, p=entry.album_dir: self.load_album_into_workspace.emit(p))

            c_lay.addWidget(band_lbl)
            c_lay.addWidget(alb_lbl)
            c_lay.addWidget(meta_lbl)
            c_lay.addWidget(open_btn)
            self.cards_grid.addWidget(card, idx // cols, idx % cols)

    def _render_list(self) -> None:
        self.list_table.setRowCount(len(self._filtered))
        for row, entry in enumerate(self._filtered):
            self.list_table.setItem(row, 0, QTableWidgetItem(entry.root_genre))
            self.list_table.setItem(row, 1, QTableWidgetItem(entry.artist))
            self.list_table.setItem(row, 2, QTableWidgetItem(entry.album))
            self.list_table.setItem(row, 3, QTableWidgetItem(entry.year or "—"))
            self.list_table.setItem(row, 4, QTableWidgetItem(entry.genre))
            self.list_table.setItem(row, 5, QTableWidgetItem(str(entry.track_count)))

    def _on_list_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._filtered):
            self.load_album_into_workspace.emit(self._filtered[row].album_dir)
