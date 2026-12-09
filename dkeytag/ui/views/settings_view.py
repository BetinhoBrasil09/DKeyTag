"""Vista 5: Ajustes — Preferencias exactas de DKeyTag y persistencia portable."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from dkeytag.config import AppSettings
from dkeytag.ui.icons import svg_icon


class SettingsView(QWidget):
    """Pestaña Ajustes con los 6 bloques de configuración y reglas cerradas."""

    settings_saved = pyqtSignal()

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(14)

        head = QHBoxLayout()
        t_col = QVBoxLayout()
        title = QLabel("Ajustes")
        title.setObjectName("ViewTitle")
        subtitle = QLabel("Configura DKeyTag a tu medida (se guarda en DKeyTag-Data/settings.json)")
        subtitle.setObjectName("ViewSubtitle")
        t_col.addWidget(title)
        t_col.addWidget(subtitle)
        head.addLayout(t_col, 1)

        save_btn = QPushButton("Guardar ajustes")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setIcon(svg_icon("check"))
        save_btn.clicked.connect(self.save_to_settings)
        head.addWidget(save_btn)
        layout.addLayout(head)

        grid = QGridLayout()
        grid.setSpacing(14)

        # 1. Etiquetas
        c1 = self._card("tag", "Etiquetas", "Formato y escritura compatible con Windows / celular / carro.")
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Formato:"))
        self.tag_format_combo = QComboBox()
        self.tag_format_combo.addItems(["ID3v2.3"])
        r1.addWidget(self.tag_format_combo, 1)
        c1.layout().addLayout(r1)  # type: ignore[union-attr]
        grid.addWidget(c1, 0, 0)

        # 2. Portadas (SIEMPRE .PNG <Álbum>.png)
        c2 = self._card("image", "Portadas", "Bandcamp primero, luego Cover Art Archive / Discogs / local.")
        self.cb_embed_cover = QCheckBox("Incrustar portada en el archivo MP3")
        self.cb_embed_cover.setChecked(settings.embed_cover)
        self.cb_save_png = QCheckBox("Guardar como <Álbum>.png en la carpeta del álbum (siempre .PNG)")
        self.cb_save_png.setChecked(settings.save_album_png)
        c2.layout().addWidget(self.cb_embed_cover)  # type: ignore[union-attr]
        c2.layout().addWidget(self.cb_save_png)  # type: ignore[union-attr]
        self.cb_auto_cover = QCheckBox("Buscar portada en línea al cargar (se queda la de mayor resolución)")
        self.cb_auto_cover.setChecked(settings.auto_cover_search)
        c2.layout().addWidget(self.cb_auto_cover)  # type: ignore[union-attr]
        grid.addWidget(c2, 0, 1)

        # 3. Nombres y Convertidor
        c3 = self._card("convert", "Nombres y Convertidor", "Reglas de pista y conversión FFmpeg a MP3 320 kbps 44.1 kHz.")
        r3 = QHBoxLayout()
        r3.addWidget(QLabel("Número de pista:"))
        self.digits_combo = QComboBox()
        self.digits_combo.addItems(["2 dígitos (01, 02, ...)"])
        r3.addWidget(self.digits_combo, 1)
        c3.layout().addLayout(r3)  # type: ignore[union-attr]
        self.cb_keep_orig = QCheckBox("Conservar archivo original tras convertir (desmarcar para borrarlo)")
        self.cb_keep_orig.setChecked(settings.converter_keep_original)
        c3.layout().addWidget(self.cb_keep_orig)  # type: ignore[union-attr]
        grid.addWidget(c3, 1, 0)

        # 4. Colección y Carpeta destino Música
        c4 = self._card("collection", "Colección y Carpeta destino", "Raíces Metal y Dark Electro dentro de Música.")
        dest_row = QHBoxLayout()
        self.dest_edit = QLineEdit(settings.destination_root)
        btn_browse = QPushButton("Examinar")
        btn_browse.clicked.connect(self._browse_music)
        dest_row.addWidget(self.dest_edit, 1)
        dest_row.addWidget(btn_browse)
        c4.layout().addLayout(dest_row)  # type: ignore[union-attr]
        c4.layout().addWidget(QLabel("Carpetas raíz activas: Metal  •  Dark Electro"))  # type: ignore[union-attr]
        grid.addWidget(c4, 1, 1)

        # 5. Discos múltiples
        c5 = self._card("disc", "Discos múltiples", "Discos dobles/triples: discnumber vacío, tag consecutivo.")
        r5 = QHBoxLayout()
        r5.addWidget(QLabel("Por defecto:"))
        self.multidisc_combo = QComboBox()
        self.multidisc_combo.addItems(["Separados por CD (CD 1 / CD 2)", "Juntos en la carpeta del álbum"])
        self.multidisc_combo.setCurrentIndex(0 if settings.multidisc_default_mode == "separated" else 1)
        r5.addWidget(self.multidisc_combo, 1)
        c5.layout().addLayout(r5)  # type: ignore[union-attr]
        self.cb_clear_disc = QCheckBox("Borrar siempre discnumber / totaldiscs (TPOS vacío)")
        self.cb_clear_disc.setChecked(settings.always_clear_discnumber)
        c5.layout().addWidget(self.cb_clear_disc)  # type: ignore[union-attr]
        grid.addWidget(c5, 2, 0)

        # 6. Seguridad y Discogs
        c6 = self._card("shield", "Seguridad", "Reglas obligatorias de trabajo seguro sobre copia.")
        self.cb_work_copy = QCheckBox("Trabajar siempre sobre una copia (no modificar originales)")
        self.cb_work_copy.setChecked(settings.work_on_copy)
        self.cb_confirm_save = QCheckBox("Confirmar siempre antes de guardar los cambios")
        self.cb_confirm_save.setChecked(settings.confirm_before_save)
        self.cb_clean_exit = QCheckBox("Limpiar carpetas temporales de sesión al salir")
        self.cb_clean_exit.setChecked(settings.clean_temp_on_exit)
        c6.layout().addWidget(self.cb_work_copy)  # type: ignore[union-attr]
        c6.layout().addWidget(self.cb_confirm_save)  # type: ignore[union-attr]
        c6.layout().addWidget(self.cb_clean_exit)  # type: ignore[union-attr]
        grid.addWidget(c6, 2, 1)

        # 7. Rippear CD
        c7 = self._card("disc", "Rippear CD", "Lee un CD con fre:ac (FLAC) y lo convierte a MP3 320 kbps o lo deja en FLAC.")
        r7 = QHBoxLayout()
        r7.addWidget(QLabel("Formato al rippear:"))
        self.rip_format_combo = QComboBox()
        self.rip_format_combo.addItems(["MP3 320 kbps (colección)", "FLAC (master sin pérdidas)"])
        self.rip_format_combo.setCurrentIndex(0 if settings.ripper_format == "MP3" else 1)
        r7.addWidget(self.rip_format_combo, 1)
        c7.layout().addLayout(r7)  # type: ignore[union-attr]
        self.cb_rip_keep_flac = QCheckBox("Conservar el master FLAC tras convertir a MP3")
        self.cb_rip_keep_flac.setChecked(settings.ripper_keep_flac_master)
        c7.layout().addWidget(self.cb_rip_keep_flac)  # type: ignore[union-attr]
        grid.addWidget(c7, 3, 0)

        layout.addLayout(grid)

        # Token opcional Discogs
        discogs_card = QFrame()
        discogs_card.setObjectName("Card")
        dc_lay = QHBoxLayout(discogs_card)
        dc_lay.setContentsMargins(14, 12, 14, 12)
        dc_lay.addWidget(QLabel("Token API Discogs (opcional, mejora límites de búsqueda):"))
        self.discogs_token_edit = QLineEdit(settings.discogs_token)
        self.discogs_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.discogs_token_edit.setPlaceholderText("Opcional...")
        dc_lay.addWidget(self.discogs_token_edit, 1)
        layout.addWidget(discogs_card)
        layout.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _card(self, icon_name: str, title: str, subtitle: str) -> QFrame:
        card = QFrame()
        card.setObjectName("SectionCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)
        head = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(svg_icon(icon_name, "#807397", 20).pixmap(20, 20))
        ic.setStyleSheet("background: transparent;")
        t_lbl = QLabel(title)
        t_lbl.setObjectName("SectionTitle")
        head.addWidget(ic)
        head.addWidget(t_lbl, 1)
        lay.addLayout(head)
        sub = QLabel(subtitle)
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        return card

    def _browse_music(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta destino Música", self.dest_edit.text())
        if folder:
            self.dest_edit.setText(folder)

    def save_to_settings(self) -> None:
        self.settings.embed_cover = self.cb_embed_cover.isChecked()
        self.settings.save_album_png = self.cb_save_png.isChecked()
        self.settings.auto_cover_search = self.cb_auto_cover.isChecked()
        self.settings.converter_keep_original = self.cb_keep_orig.isChecked()
        self.settings.ripper_format = "MP3" if self.rip_format_combo.currentIndex() == 0 else "FLAC"
        self.settings.ripper_keep_flac_master = self.cb_rip_keep_flac.isChecked()
        self.settings.destination_root = self.dest_edit.text().strip() or self.settings.destination_root
        self.settings.multidisc_default_mode = (
            "separated" if self.multidisc_combo.currentIndex() == 0 else "merged"
        )
        self.settings.always_clear_discnumber = self.cb_clear_disc.isChecked()
        self.settings.work_on_copy = self.cb_work_copy.isChecked()
        self.settings.confirm_before_save = self.cb_confirm_save.isChecked()
        self.settings.clean_temp_on_exit = self.cb_clean_exit.isChecked()
        self.settings.discogs_token = self.discogs_token_edit.text().strip()
        self.settings.save()
        self.settings_saved.emit()
