"""Vista 2: Archivos — Zona de arrastre MP3 y archivos comprimidos, árbol destino y lotes por disco."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dkeytag.config import AppSettings
from dkeytag.core.workspace import WorkspaceManager
from dkeytag.models import AlbumJob
from dkeytag.ui.icons import svg_icon


class _DropAreaFrame(QFrame):
    """Zona explícita de arrastre para MP3, FLAC/WAV, carpetas y archivos comprimidos."""

    paths_dropped = pyqtSignal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(76)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(svg_icon("archive", "#C7CBD1", 26).pixmap(26, 26))
        icon_lbl.setStyleSheet("background: transparent;")
        text_lbl = QLabel(
            "Arrastra aquí tus MP3, carpetas y archivos comprimidos (.zip, .rar, .7z, .tar…)\n"
            "Se crea una copia de trabajo aislada por disco (nunca se modifican los originales en Descargas)."
        )
        text_lbl.setStyleSheet("background: transparent; color: #F1F2F3;")
        lay.addWidget(icon_lbl)
        lay.addSpacing(10)
        lay.addWidget(text_lbl, 1)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.paths_dropped.emit(paths)
            event.acceptProposedAction()


class FilesView(QWidget):
    """Pestaña Archivos fiel a Organización de archivos musicales en DKeyTag-3.png."""

    paths_dropped = pyqtSignal(list)
    add_files_requested = pyqtSignal()
    add_folder_requested = pyqtSignal()
    add_archive_requested = pyqtSignal()
    destination_changed = pyqtSignal(str)
    album_selected = pyqtSignal(str)

    def __init__(self, settings: AppSettings, workspace: WorkspaceManager, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.workspace = workspace
        self._albums: list[AlbumJob] = []
        self._active_album: AlbumJob | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        # Cabecera + Botones
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Archivos")
        title.setObjectName("ViewTitle")
        subtitle = QLabel("Organiza y revisa tus archivos por disco y carpeta destino")
        subtitle.setObjectName("ViewSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col, 1)

        btn_files = QPushButton("Añadir archivos")
        btn_files.setIcon(svg_icon("add_file"))
        btn_files.clicked.connect(self.add_files_requested.emit)

        btn_folder = QPushButton("Añadir carpeta")
        btn_folder.setIcon(svg_icon("add_folder"))
        btn_folder.clicked.connect(self.add_folder_requested.emit)

        btn_zip = QPushButton("Añadir comprimidos")
        btn_zip.setIcon(svg_icon("archive"))
        btn_zip.setObjectName("PrimaryButton")
        btn_zip.clicked.connect(self.add_archive_requested.emit)

        header.addWidget(btn_files)
        header.addWidget(btn_folder)
        header.addWidget(btn_zip)
        layout.addLayout(header)

        # Zona de arrastre
        self.drop_zone = _DropAreaFrame()
        self.drop_zone.paths_dropped.connect(self.paths_dropped.emit)
        layout.addWidget(self.drop_zone)

        # Mitad superior: Árbol carpeta por carpeta (izq) + Destino & aviso copia (der)
        split_row = QHBoxLayout()
        split_row.setSpacing(16)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(210)
        split_row.addWidget(self.tree, 1)

        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        dest_lbl = QLabel("Destino (vista previa)")
        dest_lbl.setObjectName("SectionTitle")
        right_col.addWidget(dest_lbl)

        dest_row = QHBoxLayout()
        self.dest_edit = QLineEdit(settings.destination_root)
        self.dest_edit.textChanged.connect(self.destination_changed.emit)
        btn_browse = QPushButton("Examinar")
        btn_browse.clicked.connect(self._browse_dest)
        dest_row.addWidget(self.dest_edit, 1)
        dest_row.addWidget(btn_browse)
        right_col.addLayout(dest_row)

        self.route_preview_edit = QLineEdit()
        self.route_preview_edit.setReadOnly(True)
        self.route_preview_edit.setPlaceholderText("Música / Género / Banda / Álbum")
        right_col.addWidget(self.route_preview_edit)

        info_box = QFrame()
        info_box.setObjectName("InfoBanner")
        ib_lay = QVBoxLayout(info_box)
        ib_lay.setContentsMargins(14, 12, 14, 12)
        ib_lbl = QLabel(
            "Los cambios se aplicarán en copias de trabajo.\n"
            "Podrás revisar cada pista antes de guardar y se te pedirá confirmación explícita "
            "para aplicar los cambios."
        )
        ib_lbl.setWordWrap(True)
        ib_lbl.setStyleSheet("background: transparent;")
        ib_lay.addWidget(ib_lbl)
        right_col.addWidget(info_box)
        right_col.addStretch()

        split_row.addLayout(right_col, 1)
        layout.addLayout(split_row)

        # Tabla inferior: Nombre / Tamaño / Tipo / Estado / Destino
        self.table = QTableWidget(0, 5)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setHorizontalHeaderLabels(
            ["Nombre", "Tamaño", "Tipo", "Estado", "Destino"]
        )
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 90)
        self.table.setColumnWidth(2, 80)
        self.table.setColumnWidth(3, 195)
        self.table.verticalHeader().setVisible(False)
        self.table.cellClicked.connect(self._on_row_clicked)
        layout.addWidget(self.table, 1)

        self._row_album_ids: list[str] = []

    def _browse_dest(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Elegir carpeta destino Música", self.dest_edit.text())
        if folder:
            self.dest_edit.setText(folder)

    @staticmethod
    def _fmt_size(size_bytes: int) -> str:
        mb = size_bytes / (1024 * 1024)
        return f"{mb:.1f} MB" if mb >= 1.0 else f"{size_bytes // 1024} KB"

    def refresh(self, albums: list[AlbumJob], active_album: AlbumJob | None) -> None:
        self._albums = albums
        self._active_album = active_album
        self.dest_edit.blockSignals(True)
        self.dest_edit.setText(self.settings.destination_root)
        self.dest_edit.blockSignals(False)

        self.tree.clear()
        self.table.setRowCount(0)
        self._row_album_ids.clear()

        dest_root = Path(self.settings.destination_root)
        root_node = QTreeWidgetItem([dest_root.name or "Música"])
        self.tree.addTopLevelItem(root_node)

        if not albums:
            root_node.addChild(QTreeWidgetItem(["Metal / <Banda> / <Álbum> / 01 <Título>.mp3"]))
            root_node.addChild(QTreeWidgetItem(["Dark Electro / <Banda> / <Álbum> / 01 <Título>.mp3"]))
            self.tree.expandAll()
            self.route_preview_edit.setText("Metal o Dark Electro / Banda / Álbum")
            return

        # Llenar árbol jerárquico real por disco
        genre_nodes: dict[str, QTreeWidgetItem] = {}
        rows_data: list[tuple[str, str, str, str, str, str]] = []

        for alb in albums:
            plan = self.workspace.compute_album_plan(alb, dest_root, digits=self.settings.track_number_digits)
            g_name = alb.root_genre or "Sin confirmar (Metal / Dark Electro)"
            if g_name not in genre_nodes:
                g_node = QTreeWidgetItem([g_name])
                root_node.addChild(g_node)
                genre_nodes[g_name] = g_node

            band_node = QTreeWidgetItem([alb.artist or "Banda"])
            genre_nodes[g_name].addChild(band_node)
            alb_node = QTreeWidgetItem([alb.album or alb.source_label])
            band_node.addChild(alb_node)

            subfolder_nodes: dict[str, QTreeWidgetItem] = {}
            for item in plan["tracks"]:  # type: ignore[attr-defined]
                trk = item["track"]
                sub = item["subfolder"]
                parent_node = alb_node
                if sub:
                    if sub not in subfolder_nodes:
                        sn = QTreeWidgetItem([sub])
                        alb_node.addChild(sn)
                        subfolder_nodes[sub] = sn
                    parent_node = subfolder_nodes[sub]
                parent_node.addChild(QTreeWidgetItem([str(item["filename"])]))

                rel_dest = f"{g_name} / {alb.artist or 'Banda'} / {alb.album or 'Álbum'}"
                if sub:
                    rel_dest += f" / {sub}"
                rows_data.append(
                    (
                        alb.id,
                        trk.original_filename,
                        self._fmt_size(trk.size_bytes),
                        trk.ext.lstrip(".").upper(),
                        f"Copia de trabajo • {alb.status}",
                        rel_dest,
                    )
                )

            alb_node.addChild(QTreeWidgetItem([str(plan["cover_filename"])]))

            if active_album and alb.id == active_album.id:
                self.route_preview_edit.setText(f"{g_name} / {alb.artist or 'Banda'} / {alb.album or 'Álbum'}")

        self.tree.expandAll()

        self.table.setRowCount(len(rows_data))
        for r_idx, (alb_id, name, size_s, kind_s, status_s, dest_s) in enumerate(rows_data):
            self._row_album_ids.append(alb_id)
            self.table.setItem(r_idx, 0, QTableWidgetItem(name))
            self.table.setItem(r_idx, 1, QTableWidgetItem(size_s))
            self.table.setItem(r_idx, 2, QTableWidgetItem(kind_s))
            self.table.setItem(r_idx, 3, QTableWidgetItem(status_s))
            self.table.setItem(r_idx, 4, QTableWidgetItem(dest_s))

    def _on_row_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._row_album_ids):
            self.album_selected.emit(self._row_album_ids[row])
