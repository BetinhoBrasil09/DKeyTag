"""Extractor seguro de .zip y .rar para DKeyTag.

Reglas:
- Acepta .zip (stdlib zipfile) y .rar (7-Zip / WinRAR / UnRAR / bsdtar).
- Extrae SOLO archivos de audio soportados e imágenes de portada a una carpeta temporal.
- Ignora .nfo, .cue, .txt, .sfv, .log, .m3u, .url, etc.
- Protección estricta contra Zip Slip (path traversal).
- Soporte de contraseña cuando un archivo la requiere.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

AUDIO_EXTENSIONS = {
    ".mp3",
    ".flac",
    ".wav",
    ".m4a",
    ".aac",
    ".ogg",
    ".opus",
    ".wma",
    ".ape",
    ".mpc",
    ".wv",
    ".aiff",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class ArchiveExtractionError(RuntimeError):
    """Error controlado durante extracción de archivos comprimidos."""


class ArchivePasswordRequiredError(ArchiveExtractionError):
    """El archivo comprimido requiere contraseña o la proporcionada es incorrecta."""


def _is_safe_member_path(dest_root: Path, member_name: str) -> Path | None:
    """Valida que la ruta interna no escape de dest_root (protección anti-Zip Slip)."""
    clean_name = member_name.replace("\\", "/").lstrip("/")
    if not clean_name or clean_name.startswith("../") or "/../" in clean_name:
        return None
    if ":" in clean_name.split("/")[0]:
        return None
    target = (dest_root / clean_name).resolve()
    root_resolved = dest_root.resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError:
        return None
    return target


def find_rar_extractor() -> tuple[str, Path] | None:
    """Localiza 7-Zip, WinRAR/UnRAR o bsdtar en Windows."""
    candidates: list[tuple[str, Path]] = []

    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            candidates.append(("7z", Path(base) / "7-Zip" / "7z.exe"))
            candidates.append(("unrar", Path(base) / "WinRAR" / "UnRAR.exe"))
            candidates.append(("winrar", Path(base) / "WinRAR" / "WinRAR.exe"))

    for exe_name, kind in (("7z", "7z"), ("unrar", "unrar"), ("WinRAR", "winrar")):
        found = shutil.which(exe_name)
        if found:
            candidates.append((kind, Path(found)))

    bsdtar = Path(r"C:\Windows\System32\tar.exe")
    if bsdtar.exists():
        candidates.append(("bsdtar", bsdtar))

    for kind, path in candidates:
        if path.exists():
            return kind, path
    return None


def _filter_extracted_files(dest_dir: Path) -> tuple[list[Path], list[Path]]:
    """Conserva únicamente audio e imágenes dentro de dest_dir; borra archivos basura."""
    audio_files: list[Path] = []
    image_files: list[Path] = []
    for item in list(dest_dir.rglob("*")):
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        if ext in AUDIO_EXTENSIONS:
            audio_files.append(item)
        elif ext in IMAGE_EXTENSIONS:
            image_files.append(item)
        else:
            try:
                item.unlink()
            except OSError:
                pass
    audio_files.sort()
    image_files.sort()
    return audio_files, image_files


def extract_zip_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae solo audio y portadas desde un .zip protegiendo contra Zip Slip."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    pwd_bytes = password.encode("utf-8") if password else None

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                ext = Path(info.filename).suffix.lower()
                if ext not in AUDIO_EXTENSIONS and ext not in IMAGE_EXTENSIONS:
                    continue
                target = _is_safe_member_path(dest_dir, info.filename)
                if target is None:
                    raise ArchiveExtractionError(
                        f"Bloqueado intento de Zip Slip en {archive_path.name}: {info.filename}"
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with zf.open(info, "r", pwd=pwd_bytes) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                except RuntimeError as exc:
                    msg = str(exc).lower()
                    if "password" in msg or "encrypted" in msg:
                        raise ArchivePasswordRequiredError(
                            f"El archivo {archive_path.name} requiere contraseña."
                        ) from exc
                    raise
    except zipfile.BadZipFile as exc:
        raise ArchiveExtractionError(f"Archivo ZIP dañado o inválido: {archive_path.name}") from exc

    return _filter_extracted_files(dest_dir)


def extract_rar_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae solo audio y portadas desde un .rar usando 7-Zip / UnRAR / bsdtar."""
    extractor = find_rar_extractor()
    if extractor is None:
        raise ArchiveExtractionError(
            "No se encontró 7-Zip ni WinRAR/UnRAR instalados en Windows para abrir archivos .rar."
        )

    dest_dir.mkdir(parents=True, exist_ok=True)
    kind, exe_path = extractor
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    if kind == "7z":
        cmd = [str(exe_path), "x", "-y", f"-o{dest_dir}"]
        if password:
            cmd.append(f"-p{password}")
        else:
            cmd.append("-p")
        cmd.append(str(archive_path))
    elif kind in ("unrar", "winrar"):
        cmd = [str(exe_path), "x", "-o+", "-y"]
        if password:
            cmd.append(f"-p{password}")
        else:
            cmd.append("-p-")
        cmd.extend([str(archive_path), str(dest_dir)])
    else:
        # bsdtar
        cmd = [str(exe_path), "-xf", str(archive_path), "-C", str(dest_dir)]

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )

    combined_out = f"{proc.stdout}\n{proc.stderr}".lower()
    if proc.returncode != 0:
        if any(tok in combined_out for tok in ("password", "contraseña", "encrypted", "wrong password")):
            raise ArchivePasswordRequiredError(
                f"El archivo {archive_path.name} requiere contraseña."
            )
        raise ArchiveExtractionError(
            f"Error al descomprimir {archive_path.name} ({exe_path.name}): {proc.stderr.strip() or proc.stdout.strip()}"
        )

    # Validar anti-Zip Slip sobre los archivos extraídos
    root_resolved = dest_dir.resolve()
    for item in list(dest_dir.rglob("*")):
        try:
            item.resolve().relative_to(root_resolved)
        except ValueError as exc:
            raise ArchiveExtractionError(
                f"Ruta insegura detectada al extraer {archive_path.name}."
            ) from exc

    return _filter_extracted_files(dest_dir)


def extract_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae un .zip o .rar validando formato y seguridad."""
    ext = archive_path.suffix.lower()
    if ext == ".zip":
        return extract_zip_archive(archive_path, dest_dir, password=password)
    if ext == ".rar":
        return extract_rar_archive(archive_path, dest_dir, password=password)
    raise ArchiveExtractionError(f"Formato comprimido no soportado: {archive_path.name}")
