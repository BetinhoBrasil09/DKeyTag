"""Búsqueda automática de portada por default para DKeyTag v1.1.1.

Regla de Betinho (2026-11-28): al cargar un disco, buscar la portada en línea
por default (Bandcamp primero, luego Cover Art Archive, luego Discogs). Si la
portada local (del .rar / carpeta) tiene mejor resolución, se queda esa; de lo
contrario, se queda la de línea. La de línea solo reemplaza a la local cuando
la coincidencia es segura: el título del resultado debe mencionar a la banda y
al disco (Bandcamp y Discogs no verifican la coincidencia por sí solos), o
venir anclada a un release de MusicBrainz (Cover Art Archive).
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from dkeytag.models import CoverCandidate
from dkeytag.services.cover_providers import fetch_ordered_covers

# Proveedores en el orden estricto DKeyTag (el mismo de Ajustes > Portadas).
PROVIDER_RANK = {"Bandcamp": 0, "Cover Art Archive": 1, "Discogs": 2}

# Coincidencia mínima título↔disco para aceptar una portada de Bandcamp/Discogs
# sin intervención del usuario (mismo umbral que el match "high" de MusicBrainz).
TITLE_SIMILARITY_MIN = 0.70


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    ascii_text = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    lowered = ascii_text.lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def cover_title_matches(artist: str, album: str, candidate_title: str) -> bool:
    """¿El resultado en línea es (casi seguro) este disco? Banda + álbum en el título."""
    norm_title = _normalize_text(candidate_title)
    norm_artist = _normalize_text(artist)
    norm_album = _normalize_text(album)
    if norm_album and norm_artist and norm_album in norm_title and norm_artist in norm_title:
        return True
    # Respaldo: similitud global "banda álbum" contra el título del resultado.
    query = f"{norm_artist} {norm_album}".strip()
    if query and norm_title:
        return SequenceMatcher(None, query, norm_title).ratio() >= TITLE_SIMILARITY_MIN
    return False


def _is_confident(candidate: CoverCandidate, artist: str, album: str) -> bool:
    # Cover Art Archive viene anclada a un release de MusicBrainz elegido:
    # su coincidencia ya está verificada por el match de metadatos.
    if candidate.provider == "Cover Art Archive":
        return True
    return cover_title_matches(artist, album, candidate.title)


def pick_better_cover(
    local_width: int,
    local_height: int,
    online: list[CoverCandidate],
    artist: str,
    album: str,
) -> CoverCandidate | None:
    """Elige la portada en línea que gana a la local, o None si la local se queda.

    Entre las candidatas en línea seguras se respeta el orden DKeyTag
    (Bandcamp primero, luego CAA, luego Discogs) y, dentro de cada proveedor,
    la de mayor área. Gana solo si su área (ancho × alto) supera a la local;
    sin portada local, gana cualquier candidata segura.
    """
    local_area = max(0, local_width) * max(0, local_height)
    confident = [c for c in online if _is_confident(c, artist, album)]
    if not confident:
        return None
    confident.sort(key=lambda c: (PROVIDER_RANK.get(c.provider, 9), -(c.width * c.height)))
    best = confident[0]
    if local_area <= 0:
        return best
    return best if best.width * best.height > local_area else None


def auto_search_online_cover(
    artist: str,
    album: str,
    *,
    release_id: str = "",
    discogs_token: str = "",
) -> list[CoverCandidate]:
    """Busca portadas en línea en el orden DKeyTag. Nunca lanza excepciones."""
    try:
        return fetch_ordered_covers(
            artist,
            album,
            release_id=release_id,
            discogs_token=discogs_token,
        )
    except Exception:
        return []
