"""Ventana principal de DKeyTag con menú exacto de 5 pestañas y barra de seguridad."""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from dkeytag import APP_NAME, APP_SLOGAN
from dkeytag.config import AppSettings, get_assets_dir
from dkeytag.core.archive_extractor import AUDIO_EXTENSIONS
from dkeytag.core.formatting import format_album_name, format_artist_name, format_tag_title, infer_root_genre
from dkeytag.core.multidisc import recalculate_album_numbering
from dkeytag.core.workspace import (
    MAX_ALBUMS_PER_BATCH,
    WorkspaceManager,
    album_save_blockers,
)
from dkeytag.models import AlbumJob, CoverCandidate
from dkeytag.services.external_links import (
    map_genre_with_rules,
    open_discogs_search,
    open_metal_archives_search,
    open_musicbrainz_search,
)
from dkeytag.ui.dialogs.about_dialog import AboutDialog
from dkeytag.ui.dialogs.confirm_save_dialog import ConfirmSaveDialog
from dkeytag.ui.dialogs.cover_picker_dialog import CoverPickerDialog
from dkeytag.ui.dialogs.musicbrainz_picker_dialog import MusicBrainzPickerDialog
from dkeytag.ui.dialogs.preview_changes_dialog import PreviewChangesDialog
from dkeytag.ui.cover_search_worker import CoverAutoSearchWorker
from dkeytag.ui.dialogs.rip_cd_dialog import RipCdDialog
from dkeytag.ui.icons import svg_icon
from dkeytag.ui.theme import apply_dark_titlebar
from dkeytag.ui.views.collection_view import CollectionView
from dkeytag.ui.views.files_view import FilesView
from dkeytag.ui.views.settings_view import SettingsView
from dkeytag.ui.views.tags_view import TagsView
from dkeytag.ui.views.tools_view import ToolsView


def _ask_yes_no(parent, title: str, text: str) -> bool:
    """v1.1.6: pregunta Sí/No con los botones en español.

    QMessageBox.question con botones estándar muestra "Yes/No" en inglés
    porque no hay traducción qtbase_es cargada. Con botones de texto
    explícito el diálogo siempre dice "Sí" y "No". "No" es el botón
    por defecto, como antes.
    """
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Question)
    yes_btn = box.addButton("Sí", QMessageBox.ButtonRole.YesRole)
    no_btn = box.addButton("No", QMessageBox.ButtonRole.NoRole)
    box.setDefaultButton(no_btn)
    box.exec()
    return box.clickedButton() is yes_btn


class MainWindow(QMainWindow):
    """Ventana principal de DKeyTag: Header + 5 Pestañas exactas + Barra inferior segura."""

    TAB_TITLES = ("Etiquetas", "Archivos", "Colección", "Herramientas", "Ajustes")

    def __init__(self, settings: AppSettings | None = None) -> None:
        super().__init__()
        self.settings = settings or AppSettings.load()
        self.workspace = WorkspaceManager()
        self.albums: list[AlbumJob] = []
        self.active_album: AlbumJob | None = None
        self._cover_workers: dict[str, CoverAutoSearchWorker] = {}

        self.setWindowTitle(APP_NAME)
        self.resize(1240, 780)
        self.setMinimumSize(1020, 660)
        self.setAcceptDrops(True)

        ico_path = get_assets_dir() / "dkeytag.ico"
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        central = QWidget()
        self.setCentralWidget(central)
        root_lay = QVBoxLayout(central)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # Barra superior DKeyTag
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(52)
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(16, 6, 16, 6)
        tb_lay.setSpacing(10)

        iso_lbl = QLabel()
        iso_path = get_assets_dir() / "isotipo-dkeytag.png"
        if iso_path.exists():
            pix = QPixmap(str(iso_path))
            iso_lbl.setPixmap(
                pix.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        brand_lbl = QLabel(APP_NAME)
        brand_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #F1F2F3;")
        slogan_lbl = QLabel(f"·  {APP_SLOGAN}")
        slogan_lbl.setObjectName("MutedLabel")

        self.status_pill = QLabel("Listo (arranque limpio)")
        self.status_pill.setObjectName("BadgeViolet")

        about_btn = QPushButton("Acerca de")
        about_btn.clicked.connect(self._open_about)

        tb_lay.addWidget(iso_lbl)
        tb_lay.addWidget(brand_lbl)
        tb_lay.addWidget(slogan_lbl)
        tb_lay.addStretch()
        tb_lay.addWidget(self.status_pill)
        tb_lay.addWidget(about_btn)
        root_lay.addWidget(top_bar)

        # Cuerpo: Sidebar (5 pestañas) + Stack de vistas
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(210)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 16, 12, 16)
        sb_lay.setSpacing(6)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []

        tab_specs = [
            ("Etiquetas", "tag"),
            ("Archivos", "folder"),
            ("Colección", "collection"),
            ("Herramientas", "tools"),
            ("Ajustes", "settings"),
        ]
        for idx, (label, icon_key) in enumerate(tab_specs):
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavTabButton")
            btn.setIcon(svg_icon(icon_key, "#C7CBD1", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, i=idx: self.switch_tab(i))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            sb_lay.addWidget(btn)

        sb_lay.addStretch()
        body.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.tags_view = TagsView()
        self.files_view = FilesView(self.settings, self.workspace)
        self.collection_view = CollectionView(self.settings)
        self.tools_view = ToolsView(self.settings, self.workspace)
        self.settings_view = SettingsView(self.settings)

        self.stack.addWidget(self.tags_view)
        self.stack.addWidget(self.files_view)
        self.stack.addWidget(self.collection_view)
        self.stack.addWidget(self.tools_view)
        self.stack.addWidget(self.settings_view)
        body.addWidget(self.stack, 1)
        root_lay.addLayout(body, 1)

        # Barra inferior persistente de seguridad
        bottom_bar = QFrame()
        bottom_bar.setObjectName("BottomBar")
        bottom_bar.setFixedHeight(58)
        bb_lay = QHBoxLayout(bottom_bar)
        bb_lay.setContentsMargins(18, 8, 24, 8)
        bb_lay.setSpacing(12)

        self.copy_btn = QPushButton("  Trabajando sobre una copia")
        self.copy_btn.setIcon(svg_icon("copy", "#C7CBD1", 16))
        self.copy_btn.setFlat(True)
        self.copy_btn.setToolTip(f"Carpeta temporal de trabajo: {self.workspace.session_dir}")
        self.copy_btn.clicked.connect(self._open_temp_workdir)

        self.preview_btn = QPushButton("Vista previa de cambios")
        self.preview_btn.setIcon(svg_icon("eye"))
        self.preview_btn.clicked.connect(self._open_preview_dialog)

        self.review_save_btn = QPushButton("Revisar antes de guardar")
        self.review_save_btn.setObjectName("PrimaryButton")
        self.review_save_btn.setIcon(svg_icon("check"))
        self.review_save_btn.clicked.connect(self._open_confirm_save)

        self.clear_batch_btn = QPushButton("Limpiar / Nuevo lote")
        self.clear_batch_btn.setToolTip(
            "Descarta el lote cargado y empieza de nuevo sin cerrar la app. "
            "Los originales y lo ya guardado en Música no se tocan."
        )
        self.clear_batch_btn.clicked.connect(self._clear_batch)

        self.save_batch_btn = QPushButton("Guardar lote completo")
        self.save_batch_btn.setObjectName("PrimaryButton")
        self.save_batch_btn.setIcon(svg_icon("check"))
        self.save_batch_btn.setToolTip(
            "Guarda todos los discos listos del lote, uno por uno, "
            "con un solo resumen de confirmación."
        )
        self.save_batch_btn.clicked.connect(self._open_confirm_save_batch)

        bb_lay.addWidget(self.copy_btn)
        bb_lay.addStretch()
        bb_lay.addWidget(self.preview_btn)
        bb_lay.addWidget(self.review_save_btn)
        bb_lay.addWidget(self.clear_batch_btn)
        bb_lay.addWidget(self.save_batch_btn)
        root_lay.addWidget(bottom_bar)

        self._wire_signals()
        self.switch_tab(0)
        self._sync_views()  # Botón de lote deshabilitado hasta cargar el primer disco.

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_dark_titlebar(self)

    def _stop_cover_workers(self) -> None:
        """Detiene los hilos de búsqueda de portada de forma segura (v1.1.4).

        Mismo patrón que closeEvent: quit() + wait(), y el hilo se borra
        con deleteLater() en vez de destruirlo al instante. Pero run()
        hace red bloqueante sin bucle de eventos, así que quit() no puede
        interrumpir una búsqueda a mitad de camino: un hilo que siga
        corriendo NO se destruye a la fuerza, se queda en el diccionario
        hasta que termina solo; cuando termina, _on_auto_cover_finished
        lo borra, y su resultado ya no aplica porque el lote está vacío
        (_on_auto_cover_found recorre self.albums). Lo usan tanto el
        cierre de la app como 'Limpiar / Nuevo lote' (v1.1.5).
        """
        still_running: dict[str, CoverAutoSearchWorker] = {}
        for album_id, worker in list(self._cover_workers.items()):
            try:
                worker.quit()
                worker.wait(1500)
            except Exception:
                pass
            if worker.isFinished():
                try:
                    worker.deleteLater()
                except Exception:
                    pass
            else:
                still_running[album_id] = worker
        self._cover_workers = still_running

    def closeEvent(self, event: QCloseEvent) -> None:
        self._stop_cover_workers()
        if self.settings.clean_temp_on_exit:
            self.workspace.cleanup_session()
        super().closeEvent(event)

    def _clear_batch(self) -> None:
        """v1.1.5: limpia el lote cargado y deja la app lista para otro.

        Pregunta antes si hay discos cargados. Nunca borra los archivos
        originales ni nada de lo ya guardado en Música: solo descarta las
        copias de trabajo de la sesión temporal y crea una sesión nueva.
        """
        if self.albums:
            if not _ask_yes_no(
                self,
                "Limpiar lote",
                f"¿Limpiar lote? Se descartan {len(self.albums)} disco(s) cargados.\n"
                "Los originales y lo ya guardado en Música no se tocan.",
            ):
                return
        if not self.albums:
            # Sin discos cargados: solo se resetean las vistas, sin tocar
            # la sesión temporal ni el reproductor de Colección.
            self._sync_views()
            self.switch_tab(0)
            self.status_pill.setText("Listo (lote limpio)")
            return
        # Parar primero lo que sigue corriendo: las portadas.
        # v1.1.7: el reproductor YA NO se para al limpiar: suena archivos
        # ya guardados en Música, que no se tocan al limpiar el lote, así
        # que la música sigue sonando mientras se empieza otro lote.
        self._stop_cover_workers()
        self.albums = []
        self.active_album = None
        # Sesión temporal nueva: se borra la vieja y se crea otra vacía.
        # FilesView y ToolsView guardan su propia referencia al workspace:
        # hay que actualizarlas, si no seguirían apuntando a la sesión vieja.
        try:
            self.workspace.cleanup_session()
        except Exception:
            pass
        self.workspace = WorkspaceManager()
        self.files_view.workspace = self.workspace
        self.tools_view.workspace = self.workspace
        self.copy_btn.setToolTip(f"Carpeta temporal de trabajo: {self.workspace.session_dir}")
        self._sync_views()
        self.switch_tab(0)
        self.status_pill.setText("Listo (lote limpio)")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.ingest_paths(paths)
            event.acceptProposedAction()

    def _wire_signals(self) -> None:
        self.tags_view.add_files_requested.connect(self._choose_files)
        self.tags_view.add_folder_requested.connect(self._choose_folder)
        self.tags_view.album_selected.connect(self._select_album_by_id)
        self.tags_view.search_musicbrainz_requested.connect(self._open_mb_picker)
        self.tags_view.search_covers_requested.connect(self._open_cover_picker)
        self.tags_view.open_metal_archives_requested.connect(self._open_metal_archives)
        self.tags_view.open_discogs_requested.connect(self._open_discogs)
        self.tags_view.album_edited.connect(self._sync_views)

        self.files_view.paths_dropped.connect(self.ingest_paths)
        self.files_view.add_files_requested.connect(self._choose_files)
        self.files_view.add_folder_requested.connect(self._choose_folder)
        self.files_view.add_archive_requested.connect(self._choose_archive)
        self.files_view.destination_changed.connect(self._on_destination_changed)
        self.files_view.album_selected.connect(self._select_album_by_id)

        self.collection_view.load_album_into_workspace.connect(self._load_from_collection)

        self.tools_view.convert_album_requested.connect(self._convert_active_album)
        self.tools_view.extract_archive_requested.connect(self._choose_archive)
        self.tools_view.batch_rename_requested.connect(self._reformat_active_album)
        self.tools_view.search_musicbrainz_requested.connect(self._open_mb_picker)
        self.tools_view.open_metal_archives_requested.connect(self._open_metal_archives)
        self.tools_view.open_discogs_requested.connect(self._open_discogs)
        self.tools_view.search_covers_requested.connect(self._open_cover_picker)
        self.tools_view.rip_cd_requested.connect(self._open_rip_cd)

        self.settings_view.settings_saved.connect(self._on_settings_saved)

    def switch_tab(self, idx: int) -> None:
        self.nav_buttons[idx].setChecked(True)
        self.stack.setCurrentIndex(idx)
        if idx == 2:
            self.collection_view.reload_collection()

    def _ask_archive_password(self, archive_path: Path) -> str | None:
        pwd, ok = QInputDialog.getText(
            self,
            "Archivo protegido con contraseña",
            f"Ingresa la contraseña para {archive_path.name}:",
            QLineEdit.EchoMode.Password,
        )
        return pwd if ok else None

    def ingest_paths(self, paths: list[Path]) -> None:
        jobs, logs = self.workspace.ingest_paths(
            paths,
            self.settings,
            password_provider=self._ask_archive_password,
            existing_count=len(self.albums),
        )
        limit_logs = [log for log in logs if log.startswith("Límite de lote")]
        if jobs:
            self.albums.extend(jobs)
            self.active_album = jobs[0]
            self._sync_views()
            pill = f"Copia lista: {len(self.albums)} disco(s) en lote"
            if limit_logs:
                pill += (
                    f" • {len(limit_logs)} no cargado(s) "
                    f"(límite de {MAX_ALBUMS_PER_BATCH})"
                )
            self.status_pill.setText(pill)
            if self.active_album.is_multidisc_detected:
                QMessageBox.information(
                    self,
                    "Disco múltiple detectado",
                    f"Se detectaron varios discos en '{self.active_album.album}'.\n"
                    "Por defecto se organizarán SEPARADOS en CD 1 / CD 2 con tag de pista consecutivo y discnumber vacío.\n"
                    "Puedes cambiarlo en Etiquetas > Discos múltiples.",
                )
        elif logs:
            QMessageBox.warning(self, APP_NAME, "\n".join(logs))
        if jobs and limit_logs:
            QMessageBox.warning(self, "Límite de lote", "\n".join(limit_logs))
        if not jobs and limit_logs:
            self.status_pill.setText(
                f"Lote completo ({MAX_ALBUMS_PER_BATCH} discos) • "
                f"{len(limit_logs)} no cargado(s)"
            )
        # v1.1.4: la búsqueda de portada arranca DESPUÉS de los diálogos
        # de la carga (multidisco y límite). Antes arrancaba antes del
        # diálogo de límite y un hilo podía reconstruir las vistas
        # mientras el modal seguía abierto: en Windows eso cerraba la app.
        if jobs:
            self._start_auto_cover_search(jobs)

    def _start_auto_cover_search(self, jobs: list[AlbumJob]) -> None:
        """Busca en segundo plano una portada en línea mejor que la local.

        Solo se aplica si la de línea tiene más resolución Y la coincidencia
        es segura (ver dkeytag/services/cover_auto.py). Sin internet o sin
        candidata segura no pasa nada: el disco se queda con su portada local.
        """
        if not self.settings.auto_cover_search:
            return
        for job in jobs:
            if not job.artist.strip() or not job.album.strip():
                continue
            worker = CoverAutoSearchWorker(
                album_id=job.id,
                artist=job.artist,
                album=job.album,
                local_width=job.cover_width,
                local_height=job.cover_height,
                local_signature=CoverAutoSearchWorker.signature_for(job.cover_bytes),
                release_id=job.mb_release_id,
                discogs_token=self.settings.discogs_token,
            )
            worker.cover_found.connect(self._on_auto_cover_found)
            worker.cover_finished.connect(self._on_auto_cover_finished)
            self._cover_workers[job.id] = worker
            worker.start()

    def _on_auto_cover_found(
        self, album_id: str, candidate: CoverCandidate, expected_signature: str
    ) -> None:
        for alb in self.albums:
            if alb.id != album_id:
                continue
            # No pisar un cambio manual del usuario ni un disco ya guardado.
            if alb.destination_saved_dir:
                return
            if CoverAutoSearchWorker.signature_for(alb.cover_bytes) != expected_signature:
                return
            alb.cover_bytes = candidate.image_bytes
            alb.cover_width = candidate.width
            alb.cover_height = candidate.height
            alb.cover_source = candidate.provider
            self.status_pill.setText(
                f"Portada mejorada: {candidate.provider} {candidate.width}×{candidate.height}"
            )
            # v1.1.4: con un diálogo modal abierto no se reconstruyen las
            # vistas; el dato ya quedó guardado y el próximo _sync_views
            # (cambiar de disco, otra portada) lo muestra. Reconstruir
            # bajo un modal cerraba la app en Windows al rebasar el lote.
            if QApplication.activeModalWidget() is None:
                self._sync_views()
            return

    def _on_auto_cover_finished(self, album_id: str) -> None:
        # v1.1.4: borrar el hilo de forma segura. Antes se sacaba del
        # diccionario y Python podía destruir el QThread mientras aún
        # se apagaba (cover_finished se emite DENTRO de run()).
        worker = self._cover_workers.pop(album_id, None)
        if worker is not None:
            worker.deleteLater()

    def _choose_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(AUDIO_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Añadir pistas de audio (se copiarán a trabajo seguro)",
            "",
            f"Audio ({exts})",
        )
        if files:
            self.ingest_paths([Path(f) for f in files])

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Añadir carpeta de disco o lote")
        if folder:
            self.ingest_paths([Path(folder)])

    def _choose_archive(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Añadir archivos comprimidos (.zip, .rar, .7z, .tar…)",
            "",
            "Archivos comprimidos (*.zip *.rar *.7z *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tar.xz *.txz)",
        )
        if files:
            self.ingest_paths([Path(f) for f in files])

    def _load_from_collection(self, album_dir: Path) -> None:
        self.ingest_paths([album_dir])
        self.switch_tab(0)

    def _select_album_by_id(self, album_id: str) -> None:
        for alb in self.albums:
            if alb.id == album_id:
                self.active_album = alb
                self._sync_views()
                break

    def _sync_views(self) -> None:
        self.tags_view.set_albums(self.albums, self.active_album)
        self.files_view.refresh(self.albums, self.active_album)
        self.tools_view.set_context(self.albums, self.active_album)
        self.save_batch_btn.setText(f"Guardar lote completo ({len(self.albums)} discos)")
        self.save_batch_btn.setEnabled(bool(self.albums))

    def _on_destination_changed(self, new_dest: str) -> None:
        if new_dest.strip():
            self.settings.destination_root = new_dest.strip()
            self.settings_view.dest_edit.setText(self.settings.destination_root)
            self.files_view.refresh(self.albums, self.active_album)

    def _on_settings_saved(self) -> None:
        self.status_pill.setText("Ajustes guardados")
        self._sync_views()

    def _open_mb_picker(self) -> None:
        if not self.active_album:
            QMessageBox.information(self, APP_NAME, "Carga primero un disco en Archivos o Etiquetas.")
            return
        dlg = MusicBrainzPickerDialog(self.active_album, parent=self)
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.selected_match:
            match = dlg.selected_match
            alb = self.active_album
            alb.mb_release_id = match.release_id
            alb.mb_match_confidence = match.confidence
            alb.mb_matched_tracks = match.matched_tracks
            alb.mb_total_tracks = len(alb.tracks)
            alb.artist = format_artist_name(match.artist)
            alb.album_artist = alb.artist
            alb.album = format_album_name(match.title)
            if match.original_year:
                alb.year = match.original_year
            if match.genres and not alb.genre:
                alb.genre = map_genre_with_rules("/".join(match.genres[:2]), self.settings.custom_genre_map)
                inferred = infer_root_genre(alb.genre)
                if inferred:
                    alb.root_genre = inferred
            alb.label = match.label
            alb.country = match.country

            # Aplicar títulos del tracklist si el número de pistas coincide
            flat_mb_tracks = [t for disc in match.discs_tracks for t in disc]
            if len(flat_mb_tracks) == len(alb.tracks):
                for local_t, mb_t in zip(alb.tracks, flat_mb_tracks):
                    local_t.disc_number = int(mb_t["disc"])
                    local_t.track_number_in_disc = int(mb_t["number"])
                    local_t.formatted_title = str(mb_t["title"])
                    local_t.artist = alb.artist
                    local_t.album_artist = alb.album_artist

            recalculate_album_numbering(alb)
            self._sync_views()

    def _open_cover_picker(self) -> None:
        if not self.active_album:
            QMessageBox.information(self, APP_NAME, "Carga primero un disco para buscar su portada.")
            return
        dlg = CoverPickerDialog(
            self.active_album.artist,
            self.active_album.album,
            release_id=self.active_album.mb_release_id,
            discogs_token=self.settings.discogs_token,
            parent=self,
        )
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.selected_candidate:
            cand = dlg.selected_candidate
            self.active_album.cover_bytes = cand.image_bytes
            self.active_album.cover_width = cand.width
            self.active_album.cover_height = cand.height
            self.active_album.cover_source = cand.provider
            self._sync_views()

    def _open_metal_archives(self) -> None:
        artist = self.active_album.artist if self.active_album else ""
        album = self.active_album.album if self.active_album else ""
        open_metal_archives_search(artist, album)

    def _open_discogs(self) -> None:
        artist = self.active_album.artist if self.active_album else ""
        album = self.active_album.album if self.active_album else ""
        open_discogs_search(artist, album)

    def _convert_active_album(self) -> None:
        if not self.active_album:
            QMessageBox.information(self, APP_NAME, "Carga primero un disco en Archivos.")
            return
        if not self.active_album.has_non_mp3:
            QMessageBox.information(self, APP_NAME, "Todas las pistas de este disco ya están en MP3.")
            return
        try:
            count = self.workspace.convert_album_tracks_to_mp3(self.active_album, self.settings)
        except Exception as exc:
            QMessageBox.critical(self, "Error en convertidor FFmpeg", str(exc))
            return
        self._sync_views()
        self.status_pill.setText(f"Convertidas {count} pistas a MP3 320 kbps")
        QMessageBox.information(
            self,
            "Conversión completada",
            f"Se convirtieron {count} pistas a MP3 320 kbps 44.1 kHz ID3v2.3.\n"
            "Ya están listas dentro de DKeyTag para revisar y guardar.",
        )

    def _reformat_active_album(self) -> None:
        if not self.active_album:
            return
        for trk in self.active_album.tracks:
            trk.formatted_title = format_tag_title(
                trk.formatted_title or trk.raw_title, album=self.active_album.album
            )
        recalculate_album_numbering(self.active_album)
        self._sync_views()

    def _open_preview_dialog(self) -> None:
        if not self.active_album:
            QMessageBox.information(self, APP_NAME, "Carga primero un disco para ver la vista previa de cambios.")
            return
        dlg = PreviewChangesDialog(
            self.active_album,
            self.workspace,
            Path(self.settings.destination_root),
            digits=self.settings.track_number_digits,
            parent=self,
        )
        dlg.exec()

    def _open_confirm_save(self) -> None:
        if not self.active_album:
            QMessageBox.information(self, APP_NAME, "Carga primero un disco antes de guardar.")
            return
        dlg = ConfirmSaveDialog(
            self.active_album,
            self.workspace,
            Path(self.settings.destination_root),
            parent=self,
        )
        if dlg.exec() == dlg.DialogCode.Accepted:
            try:
                result = self.workspace.commit_album_to_destination(
                    self.active_album,
                    Path(self.settings.destination_root),
                    self.settings,
                )
            except Exception as exc:
                QMessageBox.critical(self, "No se pudo guardar el disco", str(exc))
                return
            self._sync_views()
            self.status_pill.setText(f"Guardado: {self.active_album.album}")
            QMessageBox.information(
                self,
                "Disco guardado correctamente",
                f"Se guardaron {len(result['written_files'])} pistas MP3 (ID3v2.3) en:\n{result['album_dir']}",
            )

    def _open_confirm_save_batch(self) -> None:
        """Guarda todos los discos listos del lote, uno por uno.

        Regla del lote (boceto v2, 2026-11-26): cada disco conserva su
        propia data y su propia carpeta destino; el lote solo evita
        repetir el diálogo disco por disco. Un disco no listo se omite
        con su motivo y un disco que falla no cancela los demás: al
        final sale el reporte.
        """
        if not self.albums:
            QMessageBox.information(self, APP_NAME, "Carga primero al menos un disco en Archivos.")
            return
        dest_root = Path(self.settings.destination_root)
        ready: list[AlbumJob] = []
        skipped: list[tuple[AlbumJob, list[str]]] = []
        for alb in self.albums:
            blockers = album_save_blockers(alb)
            if blockers:
                skipped.append((alb, blockers))
            else:
                ready.append(alb)
        if not ready:
            lines = ["Ningún disco del lote está listo para guardar:"]
            for alb, blockers in skipped:
                lines.append(
                    f"• {alb.artist or '—'} — {alb.album or alb.source_label}: {'; '.join(blockers)}"
                )
            QMessageBox.information(self, "Lote sin discos listos", "\n".join(lines))
            return
        lines = [f"Se guardarán {len(ready)} disco(s) en Música, uno por uno:"]
        for alb in ready:
            plan = self.workspace.compute_album_plan(
                alb, dest_root, digits=self.settings.track_number_digits
            )
            lines.append(
                f"• {alb.artist} — {alb.album} ({len(alb.tracks)} pistas) → {plan['album_dir']}"
            )
        if skipped:
            lines.append("")
            lines.append("Se omiten por ahora:")
            for alb, blockers in skipped:
                lines.append(
                    f"• {alb.artist or '—'} — {alb.album or alb.source_label}: {'; '.join(blockers)}"
                )
        lines.append("")
        lines.append(
            "Cada disco se guarda con sus propias reglas (ID3v2.3, TPOS vacío, "
            "portada <Álbum>.png). Si un disco falla, los demás se guardan igual "
            "y verás el reporte al final."
        )
        if not _ask_yes_no(self, "Guardar lote completo", "\n".join(lines)):
            return
        saved: list[tuple[AlbumJob, dict]] = []
        failed: list[tuple[AlbumJob, str]] = []
        for alb in ready:
            try:
                result = self.workspace.commit_album_to_destination(alb, dest_root, self.settings)
                saved.append((alb, result))
            except Exception as exc:  # noqa: BLE001 - un disco no cancela el lote
                failed.append((alb, str(exc)))
        self._sync_views()
        self.status_pill.setText(f"Guardado lote: {len(saved)} de {len(ready)} disco(s)")
        report = [f"Guardados: {len(saved)} de {len(ready)} disco(s) listos."]
        for alb, result in saved:
            report.append(
                f"• {alb.artist} — {alb.album}: {len(result['written_files'])} pistas en {result['album_dir']}"
            )
        for alb, err in failed:
            report.append(f"• {alb.artist} — {alb.album}: FALLÓ — {err}")
        for alb, blockers in skipped:
            report.append(
                f"• {alb.artist or '—'} — {alb.album or alb.source_label}: omitido — {'; '.join(blockers)}"
            )
        QMessageBox.information(self, "Lote guardado", "\n".join(report))
    def _open_rip_cd(self) -> None:
        dlg = RipCdDialog(self.settings, self.workspace, parent=self)
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.ripped_album is not None:
            self.albums.append(dlg.ripped_album)
            self.active_album = dlg.ripped_album
            self._sync_views()
            self.switch_tab(0)
            self.status_pill.setText(
                f"CD rippeado: {dlg.ripped_album.album or 'disco nuevo'} — revisa en Etiquetas"
            )
    def _open_temp_workdir(self) -> None:
        if os.name == "nt":
            os.startfile(str(self.workspace.session_dir))  # type: ignore[attr-defined]

    def _open_about(self) -> None:
        AboutDialog(parent=self).exec()
