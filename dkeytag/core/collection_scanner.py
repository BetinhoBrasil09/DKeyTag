"""Escáner de la colección local organizada en Música / Metal y Música / Dark Electro."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from dkeytag.core.archive_extractor import AUDIO_EXTENSIONS
from dkeytag.core.tagger_engine import read_audio_metadata


@dataclass
class CollectionAlbumEntry:
    root_genre: str
    artist: str
    album: str
    year: str
    genre: str
    track_count: int
    album_dir: Path
    cover_path: Path | None
    cover_bytes: bytes = b""
    track_titles: list[str] = field(default_factory=list)
    # v1.1.5: rutas de las pistas, en el mismo orden que track_titles.
    # Las usa el reproductor de Colección (solo archivos ya guardados).
    track_files: list[Path] = field(default_factory=list)


@dataclass
class CollectionStats:
    total_bands: int
    total_albums: int
    total_tracks: int
    entries: list[CollectionAlbumEntry]


def scan_music_collection(destination_root: Path, root_genres: list[str]) -> CollectionStats:
    """Escanea la carpeta de colección real y devuelve bandas, discos y pistas.

    v1.1.5: cada entrada trae también track_files (rutas ordenadas) para el
    reproductor de Colección.
    """
    entries: list[CollectionAlbumEntry] = []
    bands_seen: set[tuple[str, str]] = set()
    total_tracks = 0

    if not destination_root.exists():
        return CollectionStats(0, 0, 0, [])

    for root_name in root_genres:
        root_dir = destination_root / root_name
        if not root_dir.is_dir():
            continue
        for band_dir in sorted(root_dir.iterdir(), key=lambda p: p.name.lower()):
            if not band_dir.is_dir():
                continue
            for album_dir in sorted(band_dir.iterdir(), key=lambda p: p.name.lower()):
                if not album_dir.is_dir():
                    continue
                audio_files = sorted(
                    f for f in album_dir.rglob("*")
                    if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS
                )
                if not audio_files:
                    continue

                bands_seen.add((root_name, band_dir.name))
                total_tracks += len(audio_files)

                # Portada prioritaria: <Álbum>.png
                expected_png = album_dir / f"{album_dir.name}.png"
                cover_path: Path | None = expected_png if expected_png.exists() else None
                if cover_path is None:
                    for ext in (".png", ".jpg", ".jpeg", ".webp"):
                        found = list(album_dir.glob(f"*{ext}"))
                        if found:
                            cover_path = found[0]
                            break

                first_meta = read_audio_metadata(audio_files[0])
                track_titles: list[str] = []
                for af in audio_files:
                    if af == audio_files[0]:
                        track_titles.append(first_meta["title"] or af.stem)
                    else:
                        # Para búsqueda rápida usamos el nombre de archivo limpio (y título si hace falta)
                        track_titles.append(af.stem)

                entries.append(
                    CollectionAlbumEntry(
                        root_genre=root_name,
                        artist=first_meta["album_artist"] or first_meta["artist"] or band_dir.name,
                        album=first_meta["album"] or album_dir.name,
                        year=first_meta["year"],
                        genre=first_meta["genre"] or root_name,
                        track_count=len(audio_files),
                        album_dir=album_dir,
                        cover_path=cover_path,
                        cover_bytes=b"" if cover_path else first_meta["cover_bytes"],
                        track_titles=track_titles,
                        track_files=list(audio_files),
                    )
                )

    return CollectionStats(
        total_bands=len(bands_seen),
        total_albums=len(entries),
        total_tracks=total_tracks,
        entries=entries,
    )
