"""Gestión de rutas portables y configuración persistente de DKeyTag."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dkeytag import APP_NAME

DEFAULT_GENRE_MAP: dict[str, str] = {
    "melodic death": "Melodic Death Metal",
    "melodic death metal": "Melodic Death Metal",
    "technical death metal": "Technical/Progressive Death Metal",
    "progressive death metal": "Technical/Progressive Death Metal",
    "blackened death": "Blackened Death/Doom Metal",
    "gothic doom": "Gothic/Doom Metal",
    "atmospheric black": "Atmospheric Black Metal",
    "dark electro": "Dark Electro",
    "dark electro / ebm": "Dark Electro/EBM",
    "ebm / futurepop": "EBM/Futurepop",
    "futurepop / synthpop": "Futurepop/Synthpop",
    "aggrotech": "Dark Electro/Aggrotech",
    "electro-industrial": "Dark Electro/Industrial",
}


def get_bundle_dir() -> Path:
    """Devuelve la raíz donde viven los assets empaquetados o del proyecto."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def get_app_dir() -> Path:
    """Devuelve el directorio donde reside el ejecutable o la raíz del código."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    """Carpeta portable de datos junto al ejecutable: DKeyTag-Data."""
    data_dir = get_app_dir() / f"{APP_NAME}-Data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_assets_dir() -> Path:
    """Localiza la carpeta assets tanto en desarrollo como en el ejecutable."""
    bundle_assets = get_bundle_dir() / "assets"
    if bundle_assets.exists():
        return bundle_assets
    return get_app_dir() / "assets"


def default_music_root() -> str:
    """Ruta predeterminada de destino en Windows: C:\\Users\\<Usuario>\\Music\\Música."""
    home = Path.home()
    music_dir = home / "Music"
    if not music_dir.exists():
        music_dir = home / "Música"
    return str(music_dir / "Música")


@dataclass
class AppSettings:
    """Preferencias persistentes del usuario en DKeyTag-Data/settings.json."""

    destination_root: str = field(default_factory=default_music_root)
    root_genres: list[str] = field(default_factory=lambda: ["Metal", "Dark Electro"])
    tag_format: str = "ID3v2.3"
    track_number_digits: int = 2
    embed_cover: bool = True
    save_album_png: bool = True
    cover_priority: list[str] = field(
        default_factory=lambda: ["Bandcamp", "Cover Art Archive", "Discogs"]
    )
    auto_cover_search: bool = True  # Buscar portada en línea al cargar (se queda la de mayor resolución)
    multidisc_default_mode: str = "separated"  # "separated" (CD 1 / CD 2) o "merged"
    always_clear_discnumber: bool = True
    converter_keep_original: bool = True
    converter_bitrate: str = "320k"
    converter_sample_rate: int = 44100
    ripper_format: str = "MP3"  # "MP3" (320 kbps, colección) o "FLAC" (master)
    ripper_keep_flac_master: bool = True
    ripper_drive_index: int = 0
    work_on_copy: bool = True
    confirm_before_save: bool = True
    clean_temp_on_exit: bool = False
    discogs_token: str = ""
    custom_genre_map: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_GENRE_MAP)
    )

    @property
    def converter_delete_original(self) -> bool:
        return not self.converter_keep_original

    def save(self, path: Path | None = None) -> Path:
        target = path or (get_data_dir() / "settings.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        target.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> "AppSettings":
        target = path or (get_data_dir() / "settings.json")
        if not target.exists():
            instance = cls()
            instance.save(target)
            return instance
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            instance = cls()
            return instance

        defaults = cls()
        kwargs: dict[str, object] = {}
        for key, default_val in asdict(defaults).items():
            if key in raw:
                kwargs[key] = raw[key]
            else:
                kwargs[key] = default_val
        # Asegurar reglas obligatorias de portada y seguridad por defecto si faltan raíces
        if not kwargs.get("root_genres"):
            kwargs["root_genres"] = ["Metal", "Dark Electro"]
        return cls(**kwargs)  # type: ignore[arg-type]
