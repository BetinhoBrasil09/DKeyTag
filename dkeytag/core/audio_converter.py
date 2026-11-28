"""Convertidor de audio de cualquier formato a MP3 320 kbps 44.1 kHz ID3v2.3 con FFmpeg."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from dkeytag.config import get_app_dir, get_bundle_dir
from dkeytag.core.tagger_engine import read_audio_metadata, write_mp3_id3v23


class AudioConversionError(RuntimeError):
    """Error controlado en conversión de audio."""


def find_ffmpeg() -> Path | None:
    """Busca ffmpeg.exe junto al portable, en el bundle, en PATH o en WinGet."""
    app_dir = get_app_dir()
    bundle_dir = get_bundle_dir()
    local_candidates = [
        app_dir / "bin" / "ffmpeg.exe",
        app_dir / "ffmpeg.exe",
        bundle_dir / "bin" / "ffmpeg.exe",
    ]
    for cand in local_candidates:
        if cand.exists():
            return cand

    which_ffmpeg = shutil.which("ffmpeg")
    if which_ffmpeg:
        return Path(which_ffmpeg)

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        winget_link = Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
        if winget_link.exists():
            return winget_link
    return None


def convert_to_mp3_320(
    input_path: Path,
    output_dir: Path,
    *,
    keep_original: bool = True,
    bitrate: str = "320k",
    sample_rate: int = 44100,
    target_format: str = "mp3",
    progress_cb: Callable[[str], None] | None = None,
) -> Path:
    """Convierte un archivo de audio (FLAC, WAV, M4A, OGG, Opus, etc.) a MP3 320 kbps 44.1 kHz."""
    src_ext = input_path.suffix.lower()
    if target_format.lower().lstrip(".") == "flac" and src_ext == ".mp3":
        raise AudioConversionError(
            "DKeyTag no convierte MP3 a FLAC: de MP3 no se gana calidad."
        )
    if target_format.lower().lstrip(".") != "mp3":
        raise AudioConversionError("DKeyTag solo convierte hacia MP3 320 kbps.")

    if src_ext == ".mp3":
        return input_path

    ffmpeg_exe = find_ffmpeg()
    if ffmpeg_exe is None:
        raise AudioConversionError(
            "No se encontró FFmpeg en la carpeta portable ni en el sistema."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    output_mp3 = output_dir / f"{input_path.stem}.mp3"
    if output_mp3.resolve() == input_path.resolve():
        output_mp3 = output_dir / f"{input_path.stem}_320.mp3"

    # Leer metadatos y portada antes de convertir para preservarlos en el MP3
    meta = read_audio_metadata(input_path)

    if progress_cb:
        progress_cb(f"Convirtiendo {input_path.name} -> {output_mp3.name} (320 kbps)...")

    cmd = [
        str(ffmpeg_exe),
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ar",
        str(sample_rate),
        "-ac",
        "2",
        "-codec:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        "-id3v2_version",
        "3",
        str(output_mp3),
    ]
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    if proc.returncode != 0 or not output_mp3.exists():
        raise AudioConversionError(
            f"FFmpeg falló al convertir {input_path.name}: {proc.stderr.strip()}"
        )

    # Reaplicar metadatos básicos en ID3v2.3 limpio y borrar TPOS
    track_str = ""
    if meta["track_number"] > 0:
        if meta["total_tracks"] > 0:
            track_str = f"{meta['track_number']}/{meta['total_tracks']}"
        else:
            track_str = str(meta["track_number"])

    write_mp3_id3v23(
        output_mp3,
        title=meta["title"] or input_path.stem,
        artist=meta["artist"],
        album_artist=meta["album_artist"],
        album=meta["album"],
        year=meta["year"],
        genre=meta["genre"],
        track_str=track_str,
        cover_png_bytes=meta["cover_bytes"],
        embed_cover=bool(meta["cover_bytes"]),
        clear_discnumber=True,
    )

    if not keep_original:
        try:
            input_path.unlink()
        except OSError:
            pass

    return output_mp3
