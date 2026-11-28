"""Enlaces externos rápidos (MusicBrainz, Metal Archives, Discogs) y Genre Mapper."""

from __future__ import annotations

import webbrowser
from urllib.parse import quote_plus

from dkeytag.config import DEFAULT_GENRE_MAP

SUGGESTED_GENRES = [
    "Melodic Death Metal",
    "Technical/Progressive Death Metal",
    "Blackened Death/Doom Metal",
    "Gothic/Doom Metal",
    "Atmospheric Black Metal",
    "Death Metal",
    "Heavy Metal",
    "Thrash Metal",
    "Dark Electro",
    "Dark Electro/EBM",
    "EBM/Futurepop",
    "Futurepop/Synthpop",
    "Dark Electro/Aggrotech",
    "Ambient/Avant-Garde/Electronica",
]


def open_musicbrainz_search(artist: str, album: str) -> str:
    query = f"{artist} {album}".strip()
    url = f"https://musicbrainz.org/search?query={quote_plus(query)}&type=release"
    webbrowser.open(url)
    return url


def open_metal_archives_search(artist: str, album: str = "") -> str:
    target = artist.strip() or album.strip()
    search_type = "band_name" if artist.strip() else "album_title"
    url = f"https://www.metal-archives.com/search?searchString={quote_plus(target)}&type={search_type}"
    webbrowser.open(url)
    return url


def open_discogs_search(artist: str, album: str) -> str:
    query = f"{artist} {album}".strip()
    url = f"https://www.discogs.com/search/?q={quote_plus(query)}&type=release"
    webbrowser.open(url)
    return url


def map_genre_with_rules(raw_genre: str, custom_map: dict[str, str] | None = None) -> str:
    """Aplica el Genre Mapper preinstalado respetando géneros compuestos con '/'."""
    if not raw_genre:
        return ""
    mapping = {**DEFAULT_GENRE_MAP, **(custom_map or {})}
    key = raw_genre.strip().lower()
    if key in mapping:
        return mapping[key]
    # Normalizar espacios alrededor de '/' sin quitar la barra
    parts = [p.strip() for p in raw_genre.split("/") if p.strip()]
    return "/".join(parts)
