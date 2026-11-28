"""Rippeo de CD de audio para DKeyTag (Windows).

Motor: fre:ac (freaccmd.exe), gratuito y de código abierto, con CLI real.
Sintaxis verificada en la ayuda de freaccmd:
  freaccmd -e FLAC -cd <n> -track all -d <salida> -p "<track>" -cddb
Flags: -e encoder (LAME/FLAC/...), -d outdir, -o outfile (un solo
archivo), -p patrón ("<album>", "<year>", "<track>", "<title>"),
-cd unidad (0..n), -track pistas (1-5,7,9 o 'all'), -t timeout por
pista (120 s por defecto), -cddb (metadata), -quiet.

El CD se lee UNA sola vez a FLAC sin pérdidas (master). El MP3 320 kbps
lo hace después el convertidor FFmpeg de DKeyTag, ya verificado, para no
depender de las opciones LAME de fre:ac.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from dkeytag.config import get_app_dir, get_bundle_dir


class CDRipError(RuntimeError):
    """Fallo al rippear un CD (sin unidad, sin fre:ac, disco ilegible...)."""


@dataclass
class CDDrive:
    """Unidad de CD/DVD: índice fre:ac (0..n) en el orden de Windows."""

    index: int
    letter: str  # "E:"
    volume_label: str = ""
    media_loaded: bool = False

    @property
    def label(self) -> str:
        name = self.volume_label or "sin disco"
        loaded = "con disco" if self.media_loaded else "vacía"
        return f"Unidad {self.letter} ({self.index}) — {name} [{loaded}]"


def find_freaccmd() -> Path | None:
    """Localiza freaccmd.exe: PATH, fre:ac instalado, o bin/ del portable."""
    which = shutil.which("freaccmd")
    if which:
        return Path(which)
    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            cand = Path(base) / "fre:ac" / "freaccmd.exe"
            if cand.exists():
                return cand
    for base in (get_app_dir(), get_bundle_dir()):
        cand = base / "bin" / "freaccmd.exe"
        if cand.exists():
            return cand
    return None


def freaccmd_supports_cd(freaccmd: Path) -> bool:
    """Comprueba en vivo que este freaccmd sabe rippear CD (-cd y -track).

    freaccmd sin argumentos imprime su ayuda; si no menciona -cd/-track,
    esa versión no sirve para rippear y DKeyTag lo dice en vez de fallar
    a mitad del disco.
    """
    try:
        proc = subprocess.run(
            [str(freaccmd)], capture_output=True, text=True, timeout=15
        )
    except (OSError, subprocess.SubprocessError):
        return False
    out = (proc.stdout or "") + (proc.stderr or "")
    return "-cd" in out and "-track" in out


def list_cd_drives() -> list[CDDrive]:
    """Unidades de CD/DVD en Windows (Win32_CDROMDrive, en orden).

    Fuera de Windows devuelve []: el rippeo es solo Windows.
    """
    if os.name != "nt":
        return []
    ps = (
        "Get-CimInstance Win32_CDROMDrive | ForEach-Object { "
        "\"$($_.Drive)|$($_.VolumeName)|$($_.MediaLoaded)\" }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    drives: list[CDDrive] = []
    for line in (proc.stdout or "").splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3 or not parts[0]:
            continue
        drives.append(
            CDDrive(
                index=len(drives),
                letter=parts[0],
                volume_label=parts[1],
                media_loaded=parts[2].strip().lower() == "true",
            )
        )
    return drives


def rip_disc(
    freaccmd: Path,
    drive_index: int,
    out_dir: Path,
    *,
    timeout_sec: int = 300,
    progress_cb: Callable[[str], None] | None = None,
) -> list[Path]:
    """Rippea TODAS las pistas de un CD a FLAC sin pérdidas.

    El patrón "<track>" deja los archivos como 01.flac, 02.flac... (el
    número lo pone fre:ac; los títulos vienen en los tags CDDB que
    fre:ac incrusta, y DKeyTag los lee al ingresar el disco).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(freaccmd),
        "-e",
        "FLAC",
        "-cd",
        str(drive_index),
        "-track",
        "all",
        "-d",
        str(out_dir),
        "-p",
        "<track>",
        "-cddb",
        "-t",
        str(timeout_sec),
    ]
    if progress_cb:
        progress_cb(f"Rippeando CD (unidad {drive_index}) a FLAC...")
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout_sec + 180
        )
    except subprocess.TimeoutExpired as exc:
        raise CDRipError(
            f"El rippeo tardó más de {timeout_sec + 180} s y se canceló."
        ) from exc
    except OSError as exc:
        raise CDRipError(f"No se pudo ejecutar freaccmd: {exc}") from exc
    if proc.returncode != 0:
        tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip().splitlines()[-5:]
        raise CDRipError(
            "fre:ac no pudo rippear el CD (¿disco rayado, sin disco, o unidad ocupada?). "
            + " ".join(tail)
        )
    files = sorted(out_dir.glob("*.flac"))
    if not files:
        raise CDRipError(
            "fre:ac terminó sin errores pero no dejó ningún .flac en la salida."
        )
    if progress_cb:
        progress_cb(f"Rippeadas {len(files)} pistas a FLAC.")
    return files
