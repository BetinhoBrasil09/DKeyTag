"""Modelos de dominio limpios para lotes, álbumes, pistas, portadas y reportes."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


MultidiscMode = Literal["separated", "merged"]
MatchConfidence = Literal["none", "high", "medium", "low"]


@dataclass
class TrackItem:
    """Representa una pista dentro de la copia de trabajo de un disco."""

    id: str
    working_path: Path
    original_path: Path
    original_filename: str
    ext: str
    size_bytes: int
    duration_sec: float = 0.0
    bitrate_kbps: int = 0
    sample_rate_hz: int = 0

    disc_number: int = 1
    track_number_in_disc: int = 1
    absolute_track_number: int = 1
    file_track_number: int = 1
    tag_track_str: str = "1/1"
    target_subfolder: str = ""

    raw_title: str = ""
    formatted_title: str = ""
    artist: str = ""
    album_artist: str = ""
    needs_conversion: bool = False
    selected: bool = True

    def duration_text(self) -> str:
        total = max(0, int(round(self.duration_sec)))
        minutes, seconds = divmod(total, 60)
        return f"{minutes}:{seconds:02d}"


@dataclass
class CoverCandidate:
    """Candidata de portada proveniente de Bandcamp, CAA, Discogs o archivo local."""

    provider: str
    title: str
    url: str
    width: int = 0
    height: int = 0
    image_bytes: bytes = b""
    mime: str = "image/png"

    @property
    def resolution_text(self) -> str:
        if self.width > 0 and self.height > 0:
            return f"{self.width} × {self.height} px"
        return "Resolución pendiente"


@dataclass
class MusicBrainzReleaseMatch:
    """Resultado de lanzamiento candidato en MusicBrainz con puntuación de coincidencia."""

    release_id: str
    release_group_id: str
    title: str
    artist: str
    original_year: str
    edition_year: str
    country: str = ""
    label: str = ""
    media_count: int = 1
    total_tracks: int = 0
    score_ratio: float = 0.0
    matched_tracks: int = 0
    confidence: MatchConfidence = "low"
    discs_tracks: list[list[dict[str, object]]] = field(default_factory=list)
    genres: list[str] = field(default_factory=list)


@dataclass
class AlbumJob:
    """Representa un disco independiente dentro de un lote de trabajo."""

    id: str
    working_dir: Path
    source_label: str
    artist: str = ""
    album_artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    root_genre: str = ""  # "Metal" o "Dark Electro" (confirmado antes de guardar)
    label: str = ""
    country: str = ""

    tracks: list[TrackItem] = field(default_factory=list)
    cover_bytes: bytes = b""
    cover_width: int = 0
    cover_height: int = 0
    cover_source: str = ""

    is_multidisc_detected: bool = False
    multidisc_mode: MultidiscMode = "separated"
    unmatched_loose: bool = False

    mb_release_id: str = ""
    mb_match_confidence: MatchConfidence = "none"
    mb_matched_tracks: int = 0
    mb_total_tracks: int = 0
    mb_match_warning: str = ""

    status: str = "Pendiente de revisión"
    destination_saved_dir: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def has_non_mp3(self) -> bool:
        return any(t.ext.lower() != ".mp3" for t in self.tracks)

    @property
    def total_discs(self) -> int:
        if not self.tracks:
            return 1
        return max(1, len({max(1, t.disc_number) for t in self.tracks}))


@dataclass
class BatchReportRow:
    """Resumen por disco para Herramientas > Reporte por lote."""

    album_id: str
    artist: str
    album: str
    track_count: int
    root_genre: str
    genre: str
    destination_preview: str
    status: str
    issues: str = ""
