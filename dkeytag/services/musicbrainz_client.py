"""Cliente MusicBrainz WS/2 propio de DKeyTag con semáforo anti-match erróneo."""

from __future__ import annotations

import difflib
import time
from typing import Any

import requests

from dkeytag import USER_AGENT
from dkeytag.core.formatting import format_album_name, format_artist_name, format_tag_title
from dkeytag.models import AlbumJob, MatchConfidence, MusicBrainzReleaseMatch

MB_BASE = "https://musicbrainz.org/ws/2"
_last_request_ts = 0.0


def _throttle() -> None:
    global _last_request_ts
    elapsed = time.monotonic() - _last_request_ts
    if elapsed < 1.05:
        time.sleep(1.05 - elapsed)
    _last_request_ts = time.monotonic()


def _mb_get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    _throttle()
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    resp = requests.get(f"{MB_BASE}/{path}", params={**params, "fmt": "json"}, headers=headers, timeout=18)
    resp.raise_for_status()
    return resp.json()


def _extract_year(date_str: str) -> str:
    clean = (date_str or "").strip()
    return clean[:4] if len(clean) >= 4 and clean[:4].isdigit() else clean


def _score_match(album: AlbumJob, candidate_artist: str, candidate_title: str, candidate_tracks: list[str]) -> tuple[float, int, MatchConfidence]:
    local_count = len(album.tracks)
    cand_count = len(candidate_tracks)
    if local_count == 0 or cand_count == 0:
        return 0.0, 0, "low"

    artist_sim = difflib.SequenceMatcher(None, (album.artist or "").lower(), candidate_artist.lower()).ratio()
    album_sim = difflib.SequenceMatcher(None, (album.album or "").lower(), candidate_title.lower()).ratio()

    matched_tracks = 0
    if local_count == cand_count:
        for local_t, mb_title in zip(album.tracks, candidate_tracks):
            t_sim = difflib.SequenceMatcher(
                None,
                (local_t.formatted_title or local_t.raw_title).lower(),
                mb_title.lower(),
            ).ratio()
            if t_sim >= 0.55:
                matched_tracks += 1
    else:
        for local_t in album.tracks:
            lt = (local_t.formatted_title or local_t.raw_title).lower()
            if any(difflib.SequenceMatcher(None, lt, mt.lower()).ratio() >= 0.65 for mt in candidate_tracks):
                matched_tracks += 1

    track_ratio = matched_tracks / max(local_count, cand_count)
    score = 0.25 * artist_sim + 0.30 * album_sim + 0.45 * track_ratio

    if local_count == cand_count and matched_tracks >= max(1, int(local_count * 0.7)):
        confidence: MatchConfidence = "high"
    elif matched_tracks > 0 and abs(local_count - cand_count) <= 2 and score >= 0.45:
        confidence = "medium"
    else:
        confidence = "low"

    return score, matched_tracks, confidence


def search_musicbrainz_releases(album: AlbumJob, limit: int = 8) -> list[MusicBrainzReleaseMatch]:
    """Busca lanzamientos candidatos en MusicBrainz y evalúa la coincidencia real."""
    query_parts: list[str] = []
    if album.artist:
        query_parts.append(f'artist:"{album.artist}"')
    if album.album:
        query_parts.append(f'release:"{album.album}"')
    if not query_parts:
        query_parts.append(album.source_label or "Unknown")

    data = _mb_get("release", {"query": " AND ".join(query_parts), "limit": limit})
    releases = data.get("releases", []) or []

    results: list[MusicBrainzReleaseMatch] = []
    for rel in releases[:limit]:
        mbid = rel.get("id", "")
        if not mbid:
            continue
        try:
            detail = _mb_get(
                f"release/{mbid}",
                {"inc": "recordings+release-groups+artist-credits+labels+media+genres"},
            )
        except Exception:
            detail = rel

        rg = detail.get("release-group") or rel.get("release-group") or {}
        rg_id = rg.get("id", "")
        original_year = _extract_year(rg.get("first-release-date", "")) or _extract_year(detail.get("date", ""))
        edition_year = _extract_year(detail.get("date", "")) or original_year

        artist_credits = detail.get("artist-credit") or rel.get("artist-credit") or []
        artist_name = "".join(
            (ac.get("name") or ac.get("artist", {}).get("name", "")) + ac.get("joinphrase", "")
            for ac in artist_credits
            if isinstance(ac, dict)
        ).strip() or album.artist

        label_info = detail.get("label-info") or []
        label_name = ""
        if label_info and isinstance(label_info[0], dict):
            label_name = (label_info[0].get("label") or {}).get("name", "")

        media_list = detail.get("media") or []
        discs_tracks: list[list[dict[str, object]]] = []
        flat_titles: list[str] = []
        for d_idx, medium in enumerate(media_list, start=1):
            disc_items: list[dict[str, object]] = []
            for t_idx, trk in enumerate(medium.get("tracks") or [], start=1):
                rec = trk.get("recording") or {}
                raw_t = trk.get("title") or rec.get("title") or ""
                dur_ms = trk.get("length") or rec.get("length") or 0
                formatted_t = format_tag_title(raw_t, from_raw_filename=False, album=detail.get("title", ""))
                flat_titles.append(formatted_t)
                disc_items.append(
                    {
                        "disc": d_idx,
                        "number": t_idx,
                        "title": formatted_t,
                        "duration_sec": (dur_ms / 1000.0) if dur_ms else 0.0,
                    }
                )
            if disc_items:
                discs_tracks.append(disc_items)

        genres_raw = [g.get("name", "") for g in (rg.get("genres") or detail.get("genres") or []) if g.get("name")]
        score, matched_tracks, confidence = _score_match(
            album, artist_name, detail.get("title", ""), flat_titles
        )

        results.append(
            MusicBrainzReleaseMatch(
                release_id=mbid,
                release_group_id=rg_id,
                title=format_album_name(detail.get("title", "") or rel.get("title", "")),
                artist=format_artist_name(artist_name),
                original_year=original_year,
                edition_year=edition_year,
                country=detail.get("country", "") or rel.get("country", ""),
                label=label_name,
                media_count=max(1, len(discs_tracks) or len(media_list) or 1),
                total_tracks=len(flat_titles) or int(rel.get("track-count", 0) or 0),
                score_ratio=score,
                matched_tracks=matched_tracks,
                confidence=confidence,
                discs_tracks=discs_tracks,
                genres=genres_raw,
            )
        )

    results.sort(key=lambda r: (r.confidence == "high", r.score_ratio), reverse=True)
    return results
