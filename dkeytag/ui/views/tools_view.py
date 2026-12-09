"""Vista 4: Herramientas — Las 6 herramientas de v1 + enlaces externos + Vista previa Tag vs Archivo."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dkeytag.config import AppSettings
from dkeytag.core.formatting import build_track_filename, format_tag_title
from dkeytag.core.workspace import WorkspaceManager
from dkeytag.models import AlbumJob
from dkeytag.services.external_links import map_genre_with_rules
from dkeytag.ui.icons import svg_icon
from dkeytag.ui.theme import apply_dark_titlebar


class _BatchReportDialog(QDialog):
    """Ventana de Reporte por lote para tandas de 10-20 discos."""

    def __init__(self, albums: list[AlbumJob], workspace: WorkspaceManager, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Reporte por lote — DKeyTag")
        self.resize(900, 480)
        apply_dark_titlebar(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        lbl = QLabel(f"Resumen de la tanda actual ({len(albums)} discos en copia de trabajo)")
        lbl.setObjectName("SectionTitle")
        layout.addWidget(lbl)

        table = QTableWidget(len(albums), 6)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setHorizontalHeaderLabels(
            ["Disco", "Banda — Álbum", "Pistas", "Raíz / Género", "Estado", "Observaciones"]
        )
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().setVisible(False)

        for row, alb in enumerate(albums):
            issues: list[str] = []
            if alb.has_non_mp3:
                issues.append("Requiere conversión MP3")
            if not alb.root_genre:
                issues.append("Confirmar Metal/Dark Electro")
            if not alb.genre:
                issues.append("Verificar género")
            if not alb.cover_bytes:
                issues.append("Sin portada")
            if alb.mb_match_confidence == "low":
                issues.append("Match rojo MusicBrainz")

            table.setItem(row, 0, QTableWidgetItem(f"Disco {row + 1}"))
            table.setItem(row, 1, QTableWidgetItem(f"{alb.artist or '—'} — {alb.album or alb.source_label}"))
            table.setItem(row, 2, QTableWidgetItem(str(len(alb.tracks))))
            table.setItem(row, 3, QTableWidgetItem(f"{alb.root_genre or '?'} / {alb.genre or '—'}"))
            table.setItem(row, 4, QTableWidgetItem(alb.status))
            table.setItem(row, 5, QTableWidgetItem(", ".join(issues) if issues else "Listo para revisar/guardar"))

        layout.addWidget(table, 1)
        close_btn = QPushButton("Cerrar")
        close_btn.setObjectName("PrimaryButton")
        close_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


class ToolsView(QWidget):
    """Pestaña Herramientas con las 6 tarjetas operativas, enlaces externos y visor Tag vs Archivo."""

    convert_album_requested = pyqtSignal()
    extract_archive_requested = pyqtSignal()
    batch_rename_requested = pyqtSignal()
    search_musicbrainz_requested = pyqtSignal()
    open_metal_archives_requested = pyqtSignal()
    open_discogs_requested = pyqtSignal()
    search_covers_requested = pyqtSignal()
    rip_cd_requested = pyqtSignal()

    def __init__(self, settings: AppSettings, workspace: WorkspaceManager, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.workspace = workspace
        self._albums: list[AlbumJob] = []
        self._active_album: AlbumJob | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        title = QLabel("Herramientas")
        title.setObjectName("ViewTitle")
        subtitle = QLabel("Recursos para revisar cada detalle, convertir, descomprimir y verificar metadatos")
        subtitle.setObjectName("ViewSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Grid de 6 tarjetas de herramientas v1 + accesos externos
        grid = QGridLayout()
        grid.setSpacing(12)

        self.btn_convert = self._make_tool_card(
            grid,
            0,
            0,
            "convert",
            "Convertidor a MP3 320 kbps",
            "Convierte FLAC, WAV, M4A, OGG/Opus y más con FFmpeg a MP3 320 kbps 44.1 kHz ID3v2.3 y recarga de inmediato.",
            "Convertir disco actual",
            self.convert_album_requested.emit,
        )
        self._make_tool_card(
            grid,
            0,
            1,
            "archive",
            "Descomprimir archivos",
            "Extrae solo audio e imagen de portada a copia temporal segura (.zip, .rar, .7z, .tar y variantes; ignora .nfo/.cue/.txt, soporta contraseña).",
            "Añadir comprimidos",
            self.extract_archive_requested.emit,
        )
        self._make_tool_card(
            grid,
            0,
            2,
            "tag",
            "Renombrado masivo",
            "Aplica Title Case, corchetes [] en lugar de (), 2 dígitos sin guion y divergencia Tag vs Archivo a todas las pistas.",
            "Aplicar reglas al disco",
            self.batch_rename_requested.emit,
        )
        self._make_tool_card(
            grid,
            1,
            0,
            "external",
            "Verificar género",
            "Consulta MusicBrainz, Metal Archives (Metal) o Discogs (Dark Electro) y normaliza con el Genre Mapper.",
            "Aplicar Genre Mapper",
            self._run_genre_mapper,
        )
        self._make_tool_card(
            grid,
            1,
            1,
            "image",
            "Portada (Bandcamp primero)",
            "Busca portadas en Bandcamp (alta resolución), Cover Art Archive / Discogs o reemplaza con portada local pulida (.PNG).",
            "Buscar o elegir portada",
            self.search_covers_requested.emit,
        )
        self._make_tool_card(
            grid,
            1,
            2,
            "report",
            "Reporte por lote",
            "Genera resumen por tanda de 10-20 discos mostrando listos, pendientes de género, portada o match.",
            "Ver reporte del lote",
            self._open_batch_report,
        )

        self._make_tool_card(
            grid,
            2,
            0,
            "disc",
            "Rippear CD",
            "Lee un CD de audio con fre:ac (FLAC sin pérdidas) y lo deja como disco nuevo: a MP3 320 kbps o FLAC, con tus reglas.",
            "Rippear un CD",
            self.rip_cd_requested.emit,
        )
        layout.addLayout(grid)

        # Fila rápida de enlaces externos (MusicBrainz / Metal Archives / Discogs)
        links_card = QFrame()
        links_card.setObjectName("InfoBanner")
        lc_lay = QVBoxLayout(links_card)
        lc_lay.setContentsMargins(14, 12, 14, 12)
        lc_lay.setSpacing(8)
        lc_info = QLabel(
            "Enlaces de género: MusicBrainz, Metal Archives y Discogs son referencias externas para revisar y confirmar "
            "manualmente el género exacto. DKeyTag nunca inventa ni scrapea Metal Archives en v1."
        )
        lc_info.setWordWrap(True)
        lc_info.setStyleSheet("background: transparent;")
        lc_lay.addWidget(lc_info)

        links_btns = QHBoxLayout()
        for label, cb in (
            ("Consultar MusicBrainz", self.search_musicbrainz_requested.emit),
            ("Abrir Metal Archives", self.open_metal_archives_requested.emit),
            ("Abrir Discogs", self.open_discogs_requested.emit),
        ):
            b = QPushButton(label)
            b.setIcon(svg_icon("external"))
            b.clicked.connect(cb)
            links_btns.addWidget(b)
        links_btns.addStretch()
        lc_lay.addLayout(links_btns)
        layout.addWidget(links_card)

        # Visor inferior: Vista previa de nombres (Etiqueta vs Nombre de archivo)
        preview_card = QFrame()
        preview_card.setObjectName("Card")
        pv_lay = QVBoxLayout(preview_card)
        pv_lay.setContentsMargins(16, 14, 16, 14)
        pv_lay.setSpacing(10)

        pv_title = QLabel("Vista previa de nombres")
        pv_title.setObjectName("SectionTitle")
        pv_sub = QLabel("Así quedarán la etiqueta y el nombre de archivo en Windows según las reglas DKeyTag:")
        pv_sub.setObjectName("MutedLabel")
        pv_lay.addWidget(pv_title)
        pv_lay.addWidget(pv_sub)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Etiqueta (Título):"))
        self.preview_input = QLineEdit("War Out (The End?)")
        self.preview_input.textChanged.connect(self._update_name_preview)
        row1.addWidget(self.preview_input, 1)
        pv_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Nombre de archivo:"))
        self.preview_output = QLineEdit()
        self.preview_output.setReadOnly(True)
        row2.addWidget(self.preview_output, 1)
        pv_lay.addLayout(row2)

        layout.addWidget(preview_card)
        layout.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll)
        self._update_name_preview()

    def _make_tool_card(
        self,
        grid: QGridLayout,
        row: int,
        col: int,
        icon_name: str,
        title_text: str,
        desc_text: str,
        btn_text: str,
        callback,
    ) -> QPushButton:
        card = QFrame()
        card.setObjectName("SectionCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(svg_icon(icon_name, "#807397", 22).pixmap(22, 22))
        ic.setStyleSheet("background: transparent;")
        t_lbl = QLabel(title_text)
        t_lbl.setObjectName("SectionTitle")
        head.addWidget(ic)
        head.addWidget(t_lbl, 1)
        lay.addLayout(head)

        d_lbl = QLabel(desc_text)
        d_lbl.setWordWrap(True)
        d_lbl.setObjectName("MutedLabel")
        lay.addWidget(d_lbl, 1)

        btn = QPushButton(btn_text)
        btn.clicked.connect(callback)
        lay.addWidget(btn)
        grid.addWidget(card, row, col)
        return btn

    def set_context(self, albums: list[AlbumJob], active_album: AlbumJob | None) -> None:
        self._albums = albums
        self._active_album = active_album
        if active_album and active_album.tracks:
            sample = active_album.tracks[0].formatted_title or active_album.tracks[0].raw_title
            if sample:
                self.preview_input.setText(sample)

    def _update_name_preview(self) -> None:
        tag_title = format_tag_title(self.preview_input.text(), from_raw_filename=False)
        track_num = 10 if "?" in tag_title else 1
        filename = build_track_filename(track_num, tag_title, ext=".mp3")
        self.preview_output.setText(filename)

    def _run_genre_mapper(self) -> None:
        if not self._active_album:
            return
        self._active_album.genre = map_genre_with_rules(
            self._active_album.genre, self.settings.custom_genre_map
        )

    def _open_batch_report(self) -> None:
        dlg = _BatchReportDialog(self._albums, self.workspace, self.settings, parent=self)
        dlg.exec()
