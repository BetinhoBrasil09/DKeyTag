"""Extractor seguro de archivos comprimidos para DKeyTag.

Reglas:
- Acepta .zip (stdlib zipfile), .rar y .7z (7-Zip / WinRAR / UnRAR / bsdtar)
  y .tar / .tar.gz / .tgz / .tar.bz2 / .tbz2 / .tar.xz / .txz (stdlib tarfile).
- Extrae SOLO archivos de audio soportados e imágenes de portada a una carpeta temporal.
- Ignora .nfo, .cue, .txt, .sfv, .log, .m3u, .url, etc.
- Protección estricta contra Zip Slip (path traversal).
- Soporte de contraseña cuando un archivo la requiere.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

from dkeytag.config import get_app_dir, get_bundle_dir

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

# Extensiones compuestas de tar: Path.suffix de "disco.tar.gz" solo da ".gz",
# así que se detectan por el nombre completo. Un "disco.gz" solo NO es un tar.
COMPOUND_ARCHIVE_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz")
SIMPLE_ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar"}
ARCHIVE_EXTENSIONS = SIMPLE_ARCHIVE_EXTENSIONS | set(COMPOUND_ARCHIVE_SUFFIXES)

_TAR_MODES = {
    ".tar": "r:",
    ".tar.gz": "r:gz",
    ".tgz": "r:gz",
    ".tar.bz2": "r:bz2",
    ".tbz2": "r:bz2",
    ".tar.xz": "r:xz",
    ".txz": "r:xz",
}

# Formatos que abre cada extractor externo (el .zip siempre va por stdlib).
EXTRACTOR_FORMATS = {
    "7z": ".zip, .rar, .7z, .tar…",
    "7zr": ".zip, .rar, .7z, .tar…",
    "unrar": ".zip, .rar",
    "winrar": ".zip, .rar",
    "bsdtar": ".zip, .rar, .7z, .tar…",
}


class ArchiveExtractionError(RuntimeError):
    """Error controlado durante extracción de archivos comprimidos."""


class ArchivePasswordRequiredError(ArchiveExtractionError):
    """El archivo comprimido requiere contraseña o la proporcionada es incorrecta."""


def archive_kind(path: Path | str) -> str | None:
    """Devuelve la clase de archivo comprimido por su nombre, o None si no lo es.

    Detecta extensiones compuestas (.tar.gz, .tgz...) porque Path.suffix
    de "disco.tar.gz" solo da ".gz" y un "disco.gz" solo NO es un .tar.gz.
    """
    name = Path(path).name.lower()
    for suffix in COMPOUND_ARCHIVE_SUFFIXES:
        if name.endswith(suffix):
            return suffix
    ext = Path(path).suffix.lower()
    if ext in SIMPLE_ARCHIVE_EXTENSIONS:
        return ext
    return None


def archive_stem(path: Path | str) -> str:
    """Nombre base de un archivo comprimido sin su extensión (compuesta o simple).

    Path.stem de "disco.tar.gz" deja "disco.tar": aquí sale "disco".
    """
    name = Path(path).name
    kind = archive_kind(path)
    if kind is None:
        return Path(path).stem
    return name[: -len(kind)]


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


def find_archive_extractor() -> tuple[str, Path] | None:
    """Localiza un descompresor externo: 7-Zip/7zr, WinRAR/UnRAR o bsdtar.

    Orden: primero el bundle portable (bin/ junto al .exe, para que un
    7z.exe o 7zr.exe metido ahí funcione sin instalar nada en Windows),
    luego 7-Zip y WinRAR en Program Files, luego PATH, y por último el
    tar.exe de Windows (bsdtar, que también abre .7z y .tar).
    """
    candidates: list[tuple[str, Path]] = []

    try:
        app_dir = get_app_dir()
        bundle_dir = get_bundle_dir()
    except Exception:
        app_dir = bundle_dir = None
    if app_dir is not None:
        for base in (app_dir, bundle_dir):
            if base is None:
                continue
            for exe_name, kind in (("7z.exe", "7z"), ("7zr.exe", "7zr")):
                candidates.append((kind, base / "bin" / exe_name))
                candidates.append((kind, base / exe_name))

    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            candidates.append(("7z", Path(base) / "7-Zip" / "7z.exe"))
            candidates.append(("unrar", Path(base) / "WinRAR" / "UnRAR.exe"))
            candidates.append(("winrar", Path(base) / "WinRAR" / "WinRAR.exe"))

    for exe_name, kind in (("7z", "7z"), ("7zr", "7zr"), ("unrar", "unrar"), ("WinRAR", "winrar")):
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


def find_rar_extractor() -> tuple[str, Path] | None:
    """Alias histórico de find_archive_extractor (mismo buscador general)."""
    return find_archive_extractor()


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


def extract_tar_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae solo audio y portadas desde un .tar/.tar.gz/.tgz/... con tarfile.

    Los .tar no admiten contraseña: si llega una, se ignora (un tar nunca
    la pide). Misma protección anti-Zip Slip y mismo filtro que el .zip.
    """
    kind = archive_kind(archive_path)
    mode = _TAR_MODES.get(kind or "")
    if mode is None:
        raise ArchiveExtractionError(f"Formato TAR no soportado: {archive_path.name}")

    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(archive_path, mode) as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                ext = Path(member.name).suffix.lower()
                if ext not in AUDIO_EXTENSIONS and ext not in IMAGE_EXTENSIONS:
                    continue
                target = _is_safe_member_path(dest_dir, member.name)
                if target is None:
                    raise ArchiveExtractionError(
                        f"Bloqueado intento de Zip Slip en {archive_path.name}: {member.name}"
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    continue
                with src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    except ArchiveExtractionError:
        raise
    except Exception as exc:
        raise ArchiveExtractionError(f"Archivo TAR dañado o inválido: {archive_path.name}") from exc

    return _filter_extracted_files(dest_dir)


def _run_external_extractor(
    kind: str,
    exe_path: Path,
    archive_path: Path,
    dest_dir: Path,
    password: str | None,
) -> tuple[list[Path], list[Path]]:
    """Extrae con 7z/7zr, UnRAR/WinRAR o bsdtar y valida anti-Zip Slip."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    if kind in ("7z", "7zr"):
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


def extract_rar_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae solo audio y portadas desde un .rar usando 7-Zip / UnRAR / bsdtar."""
    extractor = find_archive_extractor()
    if extractor is None:
        raise ArchiveExtractionError(
            "No se encontró 7-Zip ni WinRAR/UnRAR instalados en Windows para abrir archivos .rar."
        )

    kind, exe_path = extractor
    return _run_external_extractor(kind, exe_path, archive_path, dest_dir, password)


def extract_7z_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae solo audio y portadas desde un .7z usando 7-Zip/7zr o bsdtar.

    UnRAR/WinRAR no abren .7z: si solo hay UnRAR, el error lo dice claro
    (meter 7z.exe o 7zr.exe en bin/ junto al portable, o instalar 7-Zip).
    """
    extractor = find_archive_extractor()
    if extractor is None:
        raise ArchiveExtractionError(
            "No se encontró 7-Zip ni tar.exe en Windows para abrir archivos .7z."
        )
    kind, exe_path = extractor
    if kind in ("unrar", "winrar"):
        raise ArchiveExtractionError(
            "UnRAR no abre archivos .7z. Instala 7-Zip o mete 7z.exe/7zr.exe en bin/ junto a DKeyTag.exe."
        )
    return _run_external_extractor(kind, exe_path, archive_path, dest_dir, password)


def extract_archive(
    archive_path: Path,
    dest_dir: Path,
    password: str | None = None,
) -> tuple[list[Path], list[Path]]:
    """Extrae un archivo comprimido (.zip, .rar, .7z, .tar y variantes) validando formato y seguridad."""
    kind = archive_kind(archive_path)
    if kind == ".zip":
        return extract_zip_archive(archive_path, dest_dir, password=password)
    if kind in _TAR_MODES:
        return extract_tar_archive(archive_path, dest_dir, password=password)
    if kind == ".rar":
        return extract_rar_archive(archive_path, dest_dir, password=password)
    if kind == ".7z":
        return extract_7z_archive(archive_path, dest_dir, password=password)
    raise ArchiveExtractionError(f"Formato comprimido no soportado: {archive_path.name}")
