"""Lógica de discos múltiples (dobles/triples) para DKeyTag.

Regla confirmada (ejemplo C-Lekktor — 2.0):
- discnumber / totaldiscs (TPOS) se borra SIEMPRE en todos los MP3.
- Tag de pista (TRCK) consecutivo en todo el álbum: CD1 1-9, CD2 10-19 (1/19..19/19).
- Modo por defecto: 'separated' -> carpetas CD 1 / CD 2 con archivo reiniciado en 01 por CD.
- Variante 'merged' (juntos): una sola carpeta, archivo y tag ambos consecutivos.
- Si son archivos sueltos sin coincidencia de álbum (unmatched_loose=True), no renumera.
"""

from __future__ import annotations

import re
from pathlib import Path

from dkeytag.models import AlbumJob

_CD_FOLDER_RE = re.compile(r"^(?:cd|disc|disco)\s*0*(\d+)$", re.IGNORECASE)


def detect_disc_from_path(path: Path, base_dir: Path) -> int:
    """Detecta si un archivo está dentro de una subcarpeta tipo 'CD 1', 'Disc 2', etc."""
    try:
        rel_parts = path.relative_to(base_dir).parts[:-1]
    except ValueError:
        rel_parts = path.parts[:-1]
    for part in rel_parts:
        m = _CD_FOLDER_RE.match(part.strip())
        if m:
            return max(1, int(m.group(1)))
    return 1


def recalculate_album_numbering(album: AlbumJob) -> None:
    """Recalcula numeración de archivo, tag TRCK consecutivo y subcarpeta CD N."""
    tracks = album.tracks
    if not tracks:
        album.is_multidisc_detected = False
        return

    if album.unmatched_loose:
        # Archivos sueltos sin álbum: no se renumeran, solo se mantiene su número original
        album.is_multidisc_detected = False
        for t in tracks:
            t.target_subfolder = ""
            t.file_track_number = max(1, t.track_number_in_disc)
            t.absolute_track_number = t.file_track_number
            t.tag_track_str = str(t.file_track_number)
        return

    # Ordenar por disco y número de pista dentro del disco
    tracks.sort(key=lambda t: (max(1, t.disc_number), max(0, t.track_number_in_disc), t.original_filename.lower()))

    distinct_discs = sorted({max(1, t.disc_number) for t in tracks})
    total_discs = len(distinct_discs)
    album.is_multidisc_detected = total_discs > 1

    total_tracks = len(tracks)

    # Contadores por disco por si alguna pista venía con track_number_in_disc == 0
    per_disc_counter: dict[int, int] = {}
    for abs_idx, track in enumerate(tracks, start=1):
        disc_num = max(1, track.disc_number)
        per_disc_counter[disc_num] = per_disc_counter.get(disc_num, 0) + 1
        in_disc_num = (
            track.track_number_in_disc
            if track.track_number_in_disc > 0
            else per_disc_counter[disc_num]
        )
        track.disc_number = disc_num
        track.track_number_in_disc = in_disc_num
        track.absolute_track_number = abs_idx
        track.tag_track_str = f"{abs_idx}/{total_tracks}"

        if total_discs > 1 and album.multidisc_mode == "separated":
            track.target_subfolder = f"CD {disc_num}"
            track.file_track_number = in_disc_num
        elif total_discs > 1 and album.multidisc_mode == "merged":
            track.target_subfolder = ""
            track.file_track_number = abs_idx
        else:
            track.target_subfolder = ""
            track.file_track_number = in_disc_num
