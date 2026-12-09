"""Vista 3: Colección — Explorador real de Metal y Dark Electro (Tarjetas y Lista)."""

from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

# v1.1.5: reproductor sencillo en Colección (QMediaPlayer). Si QtMultimedia
# no está disponible en el equipo, el reproductor se deshabilita con aviso
# y el resto de la app sigue funcionando igual.
try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

    _MULTIMEDIA_OK = True
except Exception:  # noqa: BLE001 - en ese equipo no hay reproductor, no es fatal
    QAudioOutput = None  # type: ignore[assignment]
    QMediaPlayer = None  # type: ignore[assignment]
    _MULTIMEDIA_OK = False

from dkeytag.config import AppSettings
from dkeytag.core.collection_scanner import CollectionAlbumEntry, scan_music_collection
from dkeytag.ui.icons import svg_icon, svg_icon_filled


class CollectionView(QWidget):
    """Pestaña Colección con filtros Todos / Metal / Dark Electro, buscador, Tarjetas y Lista."""

    load_album_into_workspace = pyqtSignal(Path)

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._entries: list[CollectionAlbumEntry] = []
        self._filtered: list[CollectionAlbumEntry] = []
        self._active_root_filter = "Todos"
        # v1.1.5: estado del reproductor (la cola es el disco seleccionado).
        self._queue: list[Path] = []
        self._queue_titles: list[str] = []
        self._queue_index = 0
        self._queue_label = ""
        self._seeking = False
        self._current_duration_ms = 0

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
        self.list_table.cellClicked.connect(self._on_list_clicked)
        self.stack.addWidget(self.list_table)

        layout.addWidget(self.stack, 1)

        # v1.1.5: reproductor sencillo al pie de Colección. Solo reproduce
        # archivos ya guardados en Música (nunca las copias sin guardar de
        # Etiquetas). Sin ecualizador ni listas: play/pausa, anterior,
        # siguiente, progreso, tiempo y volumen, con avance automático.
        self.player_bar = QFrame()
        self.player_bar.setObjectName("Card")
        p_lay = QVBoxLayout(self.player_bar)
        p_lay.setContentsMargins(12, 10, 12, 10)
        p_lay.setSpacing(6)

        controls = QHBoxLayout()
        # v1.1.8: botonera con ADN DKeyTag: 4 botones compactos en el mismo
        # espacio, sin ampliar la barra. El play es el botón principal
        # violeta. Los iconos son SVG rellenos (los emoji de texto ⏮ ▶ ⏹ ⏭
        # se veían diminutos en Qt/Windows); cada botón guarda su icono
        # actual en la property "icon_name" para poder verificarlo en tests.
        self.btn_prev = QPushButton()
        self.btn_prev.setIcon(svg_icon_filled("prev_filled"))
        self.btn_prev.setIconSize(QSize(18, 18))
        self.btn_prev.setProperty("icon_name", "prev_filled")
        self.btn_prev.setToolTip("Pista anterior")
        self.btn_prev.clicked.connect(self._play_previous)
        self.btn_play = QPushButton()
        self.btn_play.setIcon(svg_icon_filled("play_filled"))
        self.btn_play.setIconSize(QSize(18, 18))
        self.btn_play.setProperty("icon_name", "play_filled")
        self.btn_play.setToolTip("Reproducir / Pausa")
        self.btn_play.setObjectName("PrimaryButton")
        self.btn_play.clicked.connect(self._toggle_play)
        self.btn_stop = QPushButton()
        self.btn_stop.setIcon(svg_icon_filled("stop_filled"))
        self.btn_stop.setIconSize(QSize(18, 18))
        self.btn_stop.setProperty("icon_name", "stop_filled")
        self.btn_stop.setToolTip("Detener")
        self.btn_stop.clicked.connect(self._stop_playback)
        self.btn_next = QPushButton()
        self.btn_next.setIcon(svg_icon_filled("next_filled"))
        self.btn_next.setIconSize(QSize(18, 18))
        self.btn_next.setProperty("icon_name", "next_filled")
        self.btn_next.setToolTip("Pista siguiente")
        self.btn_next.clicked.connect(self._play_next)
        for _player_btn in (self.btn_prev, self.btn_play, self.btn_stop, self.btn_next):
            _player_btn.setFixedSize(34, 30)
        self.now_playing_lbl = QLabel("Reproductor: elige un disco para escuchar")
        self.now_playing_lbl.setObjectName("MutedLabel")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(self._on_seek_pressed)
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        self.seek_slider.sliderMoved.connect(self._on_seek_moved)
        self.time_lbl = QLabel("0:00 / 0:00")
        self.time_lbl.setObjectName("MutedLabel")
        vol_lbl = QLabel("Volumen")
        vol_lbl.setObjectName("MutedLabel")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(110)
        self.vol_slider.valueChanged.connect(self._on_volume_changed)
        controls.addWidget(self.btn_prev)
        controls.addWidget(self.btn_play)
        controls.addWidget(self.btn_stop)
        controls.addWidget(self.btn_next)
        controls.addWidget(self.now_playing_lbl)
        controls.addWidget(self.seek_slider, 1)
        controls.addWidget(self.time_lbl)
        controls.addWidget(vol_lbl)
        controls.addWidget(self.vol_slider)
        p_lay.addLayout(controls)

        self.track_list = QListWidget()
        self.track_list.setMaximumHeight(110)
        self.track_list.itemDoubleClicked.connect(self._on_track_double_clicked)
        self.track_list.addItem("Elige un disco de la colección para ver sus pistas aquí.")
        p_lay.addWidget(self.track_list)
        layout.addWidget(self.player_bar)

        self._player = None
        self._audio_output = None
        if _MULTIMEDIA_OK:
            self._audio_output = QAudioOutput()
            self._audio_output.setVolume(0.8)
            self._player = QMediaPlayer()
            self._player.setAudioOutput(self._audio_output)
            self._player.positionChanged.connect(self._on_position_changed)
            self._player.durationChanged.connect(self._on_duration_changed)
            self._player.mediaStatusChanged.connect(self._on_media_status_changed)
            self._player.playbackStateChanged.connect(self._on_playback_state_changed)
            self._player.errorOccurred.connect(self._on_player_error)
        else:
            self.now_playing_lbl.setText(
                "Reproductor no disponible en este equipo (falta QtMultimedia): "
                "la colección sigue funcionando igual."
            )
            for w in (self.btn_prev, self.btn_play, self.btn_stop, self.btn_next, self.seek_slider, self.vol_slider):
                w.setEnabled(False)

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

            # v1.1.6: botones apilados en vertical a ancho completo. En
            # horizontal cada botón quedaba con ~99 px y "▶ Reproducir"
            # se recortaba como "Reproduci" en Windows.
            btn_col = QVBoxLayout()
            btn_col.setSpacing(6)
            play_btn = QPushButton("▶ Reproducir")
            play_btn.clicked.connect(lambda _=False, e=entry: self._load_queue(e, autoplay=True))
            open_btn = QPushButton("Editar copia")
            open_btn.clicked.connect(lambda _=False, p=entry.album_dir: self.load_album_into_workspace.emit(p))
            btn_col.addWidget(play_btn)
            btn_col.addWidget(open_btn)

            c_lay.addWidget(band_lbl)
            c_lay.addWidget(alb_lbl)
            c_lay.addWidget(meta_lbl)
            c_lay.addLayout(btn_col)
            # v1.1.5: clic en la tarjeta (fuera de los botones) carga el
            # disco como cola del reproductor; "Editar copia" sigue intacto.
            card.mousePressEvent = lambda ev, e=entry: self._load_queue(e)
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

    def _on_list_clicked(self, row: int, _col: int) -> None:
        # v1.1.5: un clic en la lista carga el disco como cola del
        # reproductor; el doble clic sigue cargándolo en Etiquetas.
        if 0 <= row < len(self._filtered):
            self._load_queue(self._filtered[row])

    # ---------------- Reproductor v1.1.5 ----------------

    @staticmethod
    def _fmt_time(ms: int) -> str:
        total_s = max(0, int(ms) // 1000)
        return f"{total_s // 60}:{total_s % 60:02d}"

    def _set_play_icon(self, icon_name: str) -> None:
        """v1.1.8: cambia el icono play/pausa del reproductor (SVG, sin texto)."""
        self.btn_play.setIcon(svg_icon_filled(icon_name))
        self.btn_play.setProperty("icon_name", icon_name)

    def stop_player(self) -> None:
        """Detiene el reproductor sin borrar la cola (desde v1.1.7 ya no lo usa 'Limpiar lote')."""
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
        self._set_play_icon("play_filled")
        if self._queue:
            self.now_playing_lbl.setText(f"En pausa: {self._queue_label} — pulsa ▶ para seguir")

    def _stop_playback(self) -> None:
        """v1.1.7: Stop detiene y vuelve al inicio de la pista actual, sin borrar la cola.

        Pulsar ▶ después retoma desde la pista actual, desde el inicio
        (el origen sigue cargado y la posición es 0).
        """
        if self._player is not None:
            try:
                self._player.stop()
                self._player.setPosition(0)
            except Exception:
                pass
        self.seek_slider.setValue(0)
        self.time_lbl.setText(f"0:00 / {self._fmt_time(self._current_duration_ms)}")
        self._set_play_icon("play_filled")
        if self._queue:
            self.now_playing_lbl.setText(f"Detenido: {self._queue_label} — pulsa ▶ para escuchar desde el inicio")

    @staticmethod
    def _clean_display_title(title: str) -> str:
        """v1.1.6 (Luna): quita el número de pista que ya trae el título en pantalla.

        El escáner solo toma el título limpio del ID3 en la primera pista;
        las demás llegan como el stem del archivo ("02 I Am Ice.mp3"), y
        _load_queue volvía a poner el número delante ("02 02 I Am Ice").
        Es solo visual: el etiquetado no se toca. Caso borde aceptado: un
        título real que empiece por número ("99 Luftballons") también se
        limpia en la lista del reproductor.
        """
        limpio = re.sub(r"^\d{1,2}\s*[-–—.]\s*", "", title.strip())
        return re.sub(r"^\d{1,2}\s+", "", limpio)

    def _load_queue(self, entry: CollectionAlbumEntry, autoplay: bool = False) -> None:
        """Carga un disco de la colección como cola del reproductor.

        No toca el botón "Editar copia": ese sigue cargando el disco en
        Etiquetas. Aquí solo se prepara la lista de pistas para escuchar.
        """
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
        self._queue = list(entry.track_files)
        self._queue_titles = list(entry.track_titles)
        self._queue_index = 0
        self._queue_label = f"{entry.artist} — {entry.album}"
        self._current_duration_ms = 0
        self.seek_slider.setRange(0, 0)
        self.seek_slider.setValue(0)
        self.time_lbl.setText("0:00 / 0:00")
        self.track_list.clear()
        for idx, title in enumerate(self._queue_titles):
            self.track_list.addItem(f"{idx + 1:02d} {self._clean_display_title(title)}")
        if self.track_list.count():
            self.track_list.setCurrentRow(0)
        if self._player is None:
            self.now_playing_lbl.setText(
                f"{self._queue_label} ({len(self._queue)} pistas) — reproductor no disponible en este equipo."
            )
        elif autoplay and self._queue:
            self._play_index(0)
        else:
            self.now_playing_lbl.setText(
                f"{self._queue_label} ({len(self._queue)} pistas) — listo para reproducir"
            )

    def _play_index(self, idx: int) -> None:
        if self._player is None or not self._queue:
            return
        if idx < 0 or idx >= len(self._queue):
            return
        self._queue_index = idx
        self.track_list.setCurrentRow(idx)
        self._player.setSource(QUrl.fromLocalFile(str(self._queue[idx])))
        self._player.play()
        title = self._clean_display_title(
            self._queue_titles[idx] if idx < len(self._queue_titles) else self._queue[idx].stem
        )
        self.now_playing_lbl.setText(f"Sonando: {self._queue_label} — {title}")

    def _toggle_play(self) -> None:
        if self._player is None:
            return
        if not self._queue:
            self.now_playing_lbl.setText("Reproductor: elige primero un disco de la colección")
            return
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        elif self._current_duration_ms > 0 and self._player.position() >= self._current_duration_ms:
            self._play_index(0)
        else:
            self._player.play()

    def _play_next(self) -> None:
        if self._queue and self._queue_index + 1 < len(self._queue):
            self._play_index(self._queue_index + 1)

    def _play_previous(self) -> None:
        if not self._queue:
            return
        # Si lleva más de 3 segundos, vuelve al inicio de la pista actual.
        if self._player is not None and self._player.position() > 3000:
            self._player.setPosition(0)
            return
        if self._queue_index > 0:
            self._play_index(self._queue_index - 1)

    def _on_track_double_clicked(self, item: QListWidgetItem) -> None:
        row = self.track_list.row(item)
        if 0 <= row < len(self._queue):
            self._play_index(row)

    def _on_position_changed(self, pos: int) -> None:
        if not self._seeking:
            self.seek_slider.setValue(pos)
        self.time_lbl.setText(f"{self._fmt_time(pos)} / {self._fmt_time(self._current_duration_ms)}")

    def _on_duration_changed(self, dur: int) -> None:
        self._current_duration_ms = max(0, dur)
        self.seek_slider.setRange(0, self._current_duration_ms)
        pos = self._player.position() if self._player is not None else 0
        self.time_lbl.setText(f"{self._fmt_time(pos)} / {self._fmt_time(self._current_duration_ms)}")

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status != QMediaPlayer.MediaStatus.EndOfMedia:
            return
        if self._queue_index + 1 < len(self._queue):
            self._play_index(self._queue_index + 1)
        else:
            self.now_playing_lbl.setText(f"Fin del disco: {self._queue_label}")
            self.seek_slider.setValue(0)

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        self._set_play_icon(
            "pause_filled" if state == QMediaPlayer.PlaybackState.PlayingState else "play_filled"
        )

    def _on_player_error(self, _error: QMediaPlayer.Error, error_string: str) -> None:
        self.now_playing_lbl.setText(f"No se pudo reproducir: {error_string or 'error de audio'}")
        self._set_play_icon("play_filled")

    def _on_seek_pressed(self) -> None:
        self._seeking = True

    def _on_seek_released(self) -> None:
        self._seeking = False
        if self._player is not None:
            self._player.setPosition(self.seek_slider.value())

    def _on_seek_moved(self, value: int) -> None:
        self.time_lbl.setText(f"{self._fmt_time(value)} / {self._fmt_time(self._current_duration_ms)}")
        if self._player is not None and self._seeking:
            self._player.setPosition(value)

    def _on_volume_changed(self, value: int) -> None:
        if self._audio_output is not None:
            self._audio_output.setVolume(value / 100.0)
