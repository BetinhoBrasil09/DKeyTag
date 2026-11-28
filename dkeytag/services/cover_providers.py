"""Proveedores de portadas para DKeyTag: Bandcamp (1.º), Cover Art Archive (2.º), Discogs (3.º)."""

from __future__ import annotations

import html
import re
from urllib.parse import quote_plus

import requests

from dkeytag import USER_AGENT
from dkeytag.core.tagger_engine import convert_image_to_png_bytes
from dkeytag.models import CoverCandidate

_BANDCAMP_RESULT_RE = re.compile(
    r'<li class="searchresult data-search"[^>]*>.*?<div class="art">\s*<img[^>]+src="([^"]+)"[^>]*>.*?<div class="heading">\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?<div class="subhead">\s*(.*?)\s*</div>',
    re.DOTALL | re.IGNORECASE,
)


def _download_and_measure(url: str, provider: str, title: str) -> CoverCandidate | None:
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
        resp.raise_for_status()
        png_bytes, w, h = convert_image_to_png_bytes(resp.content)
        return CoverCandidate(
            provider=provider,
            title=title,
            url=url,
            width=w,
            height=h,
            image_bytes=png_bytes,
            mime="image/png",
        )
    except Exception:
        return None


def search_bandcamp_covers(artist: str, album: str, max_results: int = 4) -> list[CoverCandidate]:
    """Busca portadas en Bandcamp en la máxima resolución disponible (_0 / _10)."""
    query = f"{artist} {album}".strip()
    if not query:
        return []
    url = f"https://bandcamp.com/search?q={quote_plus(query)}&item_type=a"
    results: list[CoverCandidate] = []
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
        resp.raise_for_status()
        matches = _BANDCAMP_RESULT_RE.findall(resp.text)
        for thumb_url, album_url, raw_title, raw_subhead in matches[:max_results]:
            clean_title = re.sub(r"<[^>]+>", "", html.unescape(raw_title)).strip()
            clean_sub = re.sub(r"<[^>]+>", "", html.unescape(raw_subhead)).strip()
            label = f"{clean_title} ({clean_sub})" if clean_sub else clean_title
            # Convertir miniatura _7.jpg / _9.jpg -> _0.jpg (original full-res) o _10.jpg (1200px)
            hi_res_url = re.sub(r"_\d+\.(jpg|jpeg|png)$", "_0.png", thumb_url, flags=re.IGNORECASE)
            cand = _download_and_measure(hi_res_url, "Bandcamp", label)
            if cand is None:
                hi_res_jpg = re.sub(r"_\d+\.(jpg|jpeg|png)$", "_10.jpg", thumb_url, flags=re.IGNORECASE)
                cand = _download_and_measure(hi_res_jpg, "Bandcamp", label)
            if cand is not None:
                results.append(cand)
    except Exception:
        return results
    return results


def search_caa_covers(release_id: str, release_group_id: str = "") -> list[CoverCandidate]:
    """Busca portadas frontales en Cover Art Archive (Release y Release Group)."""
    candidates: list[CoverCandidate] = []
    endpoints = []
    if release_id:
        endpoints.append((f"https://coverartarchive.org/release/{release_id}", "Release"))
    if release_group_id:
        endpoints.append((f"https://coverartarchive.org/release-group/{release_group_id}", "Release Group"))

    for endpoint, scope in endpoints:
        try:
            resp = requests.get(endpoint, headers={"User-Agent": USER_AGENT}, timeout=12)
            if resp.status_code != 200:
                continue
            images = resp.json().get("images") or []
            for img_info in images:
                if not img_info.get("front", False) and len(images) > 1:
                    continue
                img_url = img_info.get("image", "")
                if not img_url:
                    continue
                cand = _download_and_measure(
                    img_url,
                    "Cover Art Archive",
                    f"Cover Art Archive ({scope})",
                )
                if cand is not None:
                    candidates.append(cand)
                    if len(candidates) >= 3:
                        return candidates
        except Exception:
            continue
    return candidates


def search_discogs_covers_and_genres(
    artist: str,
    album: str,
    discogs_token: str = "",
) -> tuple[list[CoverCandidate], list[str]]:
    """Consulta Discogs para obtener portadas y estilos/géneros (ej. Dark Electro/EBM)."""
    covers: list[CoverCandidate] = []
    genres_found: list[str] = []
    query = f"{artist} {album}".strip()
    if not query:
        return covers, genres_found

    headers = {"User-Agent": USER_AGENT}
    if discogs_token.strip():
        headers["Authorization"] = f"Discogs token={discogs_token.strip()}"

    try:
        resp = requests.get(
            "https://api.discogs.com/database/search",
            params={"q": query, "type": "release", "per_page": 5},
            headers=headers,
            timeout=14,
        )
        if resp.status_code != 200:
            return covers, genres_found
        items = resp.json().get("results") or []
        for item in items[:3]:
            styles = [s for s in (item.get("style") or []) if s]
            genres = [g for g in (item.get("genre") or []) if g]
            combined = styles or genres
            if combined:
                genres_found.append("/".join(combined))
            cover_url = item.get("cover_image", "")
            if cover_url and "spacer.gif" not in cover_url:
                cand = _download_and_measure(
                    cover_url,
                    "Discogs",
                    item.get("title", "Discogs Release"),
                )
                if cand is not None:
                    covers.append(cand)
    except Exception:
        pass
    return covers, genres_found


def fetch_ordered_covers(
    artist: str,
    album: str,
    *,
    release_id: str = "",
    release_group_id: str = "",
    discogs_token: str = "",
) -> list[CoverCandidate]:
    """Orden estricto DKeyTag: Bandcamp primero, luego Cover Art Archive, luego Discogs."""
    all_covers: list[CoverCandidate] = []
    all_covers.extend(search_bandcamp_covers(artist, album, max_results=3))
    all_covers.extend(search_caa_covers(release_id, release_group_id))
    discogs_covers, _ = search_discogs_covers_and_genres(artist, album, discogs_token=discogs_token)
    all_covers.extend(discogs_covers)
    # Ordenar dentro de cada proveedor por mayor área de píxeles
    provider_rank = {"Bandcamp": 0, "Cover Art Archive": 1, "Discogs": 2}
    all_covers.sort(
        key=lambda c: (provider_rank.get(c.provider, 9), -(c.width * c.height))
    )
    return all_covers
