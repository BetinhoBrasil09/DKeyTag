"""Gestor de sandbox de copias de trabajo, ingesta de lotes y guardado seguro."""

from __future__ import annotations

import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable

from dkeytag.config import AppSettings, get_data_dir
from dkeytag.core.archive_extractor import (
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS,
    ArchivePasswordRequiredError,
    archive_kind,
    archive_stem,
    extract_archive,
)
from dkeytag.core.audio_converter import convert_to_mp3_320
from dkeytag.core.formatting import (
    build_cover_filename,
    build_track_filename,
    format_album_name,
    format_artist_name,
    format_tag_title,
    infer_root_genre,
    sanitize_windows_name,
    strip_leading_track_prefix,
    strip_live_album_bracket,
)
from dkeytag.core.multidisc import detect_disc_from_path, recalculate_album_numbering
from dkeytag.core.tagger_engine import (
    convert_image_to_png_bytes,
    read_audio_metadata,
    write_mp3_id3v23,
)
from dkeytag.models import AlbumJob, TrackItem


# Máximo de discos en un lote a la vez (decisión 2026-11-28, v1.1.1).
# Por qué 20: las portadas viven en RAM como PNG (hasta ~4 MB cada una a
# 1400×1400, o sea ~80 MB con 20 discos); el diálogo «Guardar lote
# completo» sigue siendo legible; y la búsqueda automática de portada
# lanza un hilo por disco (frenada además a 4 simultáneas). Cada disco se
# copia a trabajo/ (~50-150 MB por disco), así que el límite real de fondo
# es el espacio en disco, no el número de discos.
MAX_ALBUMS_PER_BATCH = 20


def _batch_limit_log(label: str) -> str:
    """Aviso estable (la ventana lo detecta por el prefijo) al rebasar el lote."""
    return (
        f"Límite de lote ({MAX_ALBUMS_PER_BATCH} discos): no se cargó '{label}' — "
        "cárgalo en otro lote."
    )


def album_save_blockers(album: AlbumJob) -> list[str]:
    """Bloqueos duros antes de guardar un disco.

    Son los mismos que muestra ConfirmSaveDialog (Revisar antes de
    guardar): sin pistas, pistas sin convertir, falta de raíz
    Metal/Dark Electro y match rojo de MusicBrainz. Un disco ya
    guardado también se bloquea aquí: para volver a guardarlo tras
    editarlo se usa "Revisar antes de guardar" en ese disco, no el lote.
    """
    blockers: list[str] = []
    if not album.tracks:
        blockers.append("Sin pistas.")
    if album.has_non_mp3:
        blockers.append(
            "Tiene pistas sin convertir a MP3 (usa Herramientas > Convertidor)."
        )
    if album.root_genre not in ("Metal", "Dark Electro"):
        blockers.append("Falta elegir la carpeta raíz: Metal o Dark Electro.")
    if album.mb_match_confidence == "low":
        blockers.append(
            f"ALERTA MATCH ROJO ({album.mb_matched_tracks}/{album.mb_total_tracks} pistas): "
            "MusicBrainz emparejó con un lanzamiento dudoso. NUNCA guardes con un match equivocado."
        )
    if album.destination_saved_dir:
        blockers.append(
            f"Ya guardado en {album.destination_saved_dir} "
            "(si lo editaste, usa 'Revisar antes de guardar' en ese disco)."
        )
    return blockers

class WorkspaceManager:
    """Administra copias aisladas por disco y el guardado transaccional en destino."""

    def __init__(self) -> None:
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        self.session_dir = get_data_dir() / "trabajo" / self.session_id
        self.session_dir.mkdir(parents=True, exist_ok=True)

    def cleanup_session(self) -> None:
        if self.session_dir.exists():
            shutil.rmtree(self.session_dir, ignore_errors=True)

    def _new_album_workdir(self, label: str) -> Path:
        slug = sanitize_windows_name(label or "Disco", is_folder=True)[:48]
        work_dir = self.session_dir / f"{slug}_{uuid.uuid4().hex[:6]}"
        work_dir.mkdir(parents=True, exist_ok=True)
        return work_dir

    def _build_album_job_from_copies(
        self,
        *,
        source_label: str,
        work_dir: Path,
        copied_audio_pairs: list[tuple[Path, Path]],
        cover_candidates: list[Path],
        settings: AppSettings,
    ) -> AlbumJob:
        album_id = uuid.uuid4().hex[:10]
        tracks: list[TrackItem] = []

        first_artist = ""
        first_album_artist = ""
        first_album = ""
        first_year = ""
        first_genre = ""
        embedded_cover = b""

        for idx, (orig_path, work_path) in enumerate(sorted(copied_audio_pairs, key=lambda p: str(p[1]).lower()), start=1):
            meta = read_audio_metadata(work_path)
            disc_from_dir = detect_disc_from_path(work_path, work_dir)
            disc_num = disc_from_dir if disc_from_dir > 1 else max(1, meta["disc_number"])

            parsed_num, parsed_stem = strip_leading_track_prefix(work_path.stem)
            track_num = meta["track_number"] if meta["track_number"] > 0 else (parsed_num or idx)

            raw_title = meta["title"] or parsed_stem
            from_filename = not bool(meta["title"])
            formatted_title = format_tag_title(raw_title, from_raw_filename=from_filename)

            if not first_artist and meta["artist"]:
                first_artist = meta["artist"]
            if not first_album_artist and meta["album_artist"]:
                first_album_artist = meta["album_artist"]
            if not first_album and meta["album"]:
                first_album = meta["album"]
            if not first_year and meta["year"]:
                first_year = meta["year"]
            if not first_genre and meta["genre"]:
                first_genre = meta["genre"]
            if not embedded_cover and meta["cover_bytes"]:
                embedded_cover = meta["cover_bytes"]

            tracks.append(
                TrackItem(
                    id=uuid.uuid4().hex[:8],
                    working_path=work_path,
                    original_path=orig_path,
                    original_filename=orig_path.name,
                    ext=work_path.suffix.lower(),
                    size_bytes=work_path.stat().st_size,
                    duration_sec=meta["duration_sec"],
                    bitrate_kbps=meta["bitrate_kbps"],
                    sample_rate_hz=meta["sample_rate_hz"],
                    disc_number=disc_num,
                    track_number_in_disc=track_num,
                    raw_title=raw_title,
                    formatted_title=formatted_title,
                    artist=format_artist_name(meta["artist"]),
                    album_artist=format_artist_name(meta["album_artist"]),
                    needs_conversion=(work_path.suffix.lower() != ".mp3"),
                )
            )

        artist = format_artist_name(first_album_artist or first_artist)
        album_name = format_album_name(first_album or source_label)
        # v1.1.7: en discos en vivo, quitar de cada título el corchete con
        # el nombre del álbum (p. ej. "[Live At The Symphonic Synergy]").
        # Se hace aquí, con el nombre final del disco, porque en el bucle
        # de pistas el nombre aún no se conoce (algunas pistas no traen
        # tag de álbum y el nombre viene de la carpeta o del .rar).
        for trk in tracks:
            trk.formatted_title = strip_live_album_bracket(trk.formatted_title, album_name)
        inferred_root = infer_root_genre(first_genre) or ""

        cover_bytes = b""
        cover_w = 0
        cover_h = 0
        cover_source = ""
        if cover_candidates:
            # Preferir archivo cuyo nombre coincida o el de mayor tamaño
            chosen_cover = max(cover_candidates, key=lambda p: p.stat().st_size)
            try:
                cover_bytes, cover_w, cover_h = convert_image_to_png_bytes(chosen_cover)
                cover_source = f"Archivo local ({chosen_cover.name})"
            except Exception:
                cover_bytes = b""
        if not cover_bytes and embedded_cover:
            try:
                cover_bytes, cover_w, cover_h = convert_image_to_png_bytes(embedded_cover)
                cover_source = "Incrustada en pista original"
            except Exception:
                cover_bytes = b""

        job = AlbumJob(
            id=album_id,
            working_dir=work_dir,
            source_label=source_label,
            artist=artist,
            album_artist=artist,
            album=album_name,
            year=first_year,
            genre=first_genre,
            root_genre=inferred_root,
            tracks=tracks,
            cover_bytes=cover_bytes,
            cover_width=cover_w,
            cover_height=cover_h,
            cover_source=cover_source,
            multidisc_mode=settings.multidisc_default_mode,  # type: ignore[arg-type]
        )
        recalculate_album_numbering(job)

        if job.has_non_mp3:
            job.status = "Requiere conversión a MP3"
        elif not job.root_genre or not job.genre:
            job.status = "Revisar género"
        else:
            job.status = "Pendiente de revisión"
        return job

    def ingest_paths(
        self,
        paths: list[Path],
        settings: AppSettings,
        password_provider: Callable[[Path], str | None] | None = None,
        existing_count: int = 0,
    ) -> tuple[list[AlbumJob], list[str]]:
        """Ingesta archivos sueltos, carpetas o comprimidos (.zip, .rar, .7z, .tar…) copiando SIEMPRE a trabajo seguro."""
        jobs: list[AlbumJob] = []
        logs: list[str] = []
        loose_audio: list[Path] = []

        for raw_path in paths:
            p = Path(raw_path)
            if not p.exists():
                logs.append(f"No existe la ruta: {p}")
                continue

            if p.is_file() and archive_kind(p) is not None:
                if existing_count + len(jobs) >= MAX_ALBUMS_PER_BATCH:
                    logs.append(_batch_limit_log(p.stem))
                    continue
                work_dir = self._new_album_workdir(archive_stem(p))
                extract_dir = work_dir / "origen"
                pwd: str | None = None
                while True:
                    try:
                        audio_files, image_files = extract_archive(p, extract_dir, password=pwd)
                        break
                    except ArchivePasswordRequiredError:
                        if password_provider is None:
                            logs.append(f"{p.name}: requiere contraseña y no se proporcionó.")
                            audio_files, image_files = [], []
                            break
                        pwd = password_provider(p)
                        if pwd is None:
                            logs.append(f"{p.name}: extracción cancelada por el usuario.")
                            audio_files, image_files = [], []
                            break
                    except Exception as exc:
                        logs.append(f"Error al extraer {p.name}: {exc}")
                        audio_files, image_files = [], []
                        break

                if audio_files:
                    pairs = [(a, a) for a in audio_files]
                    job = self._build_album_job_from_copies(
                        source_label=archive_stem(p),
                        work_dir=work_dir,
                        copied_audio_pairs=pairs,
                        cover_candidates=image_files,
                        settings=settings,
                    )
                    jobs.append(job)
                    logs.append(
                        f"Extraído {p.name} a copia temporal ({len(audio_files)} pistas, {len(image_files)} imágenes)."
                    )
                continue

            if p.is_dir():
                # Detectar si la carpeta contiene un álbum (con o sin CD 1/CD 2) o varios sub-álbumes
                direct_audio = [f for f in p.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS]
                sub_dirs = [d for d in p.iterdir() if d.is_dir()]
                cd_subdirs = [d for d in sub_dirs if detect_disc_from_path(d / "dummy.mp3", p) > 1 or d.name.lower().startswith(("cd", "disc"))]

                if direct_audio or cd_subdirs or not sub_dirs:
                    album_folders = [p]
                else:
                    album_folders = sub_dirs

                for folder in album_folders:
                    if existing_count + len(jobs) >= MAX_ALBUMS_PER_BATCH:
                        logs.append(_batch_limit_log(folder.name))
                        continue
                    folder_audio = [
                        f for f in folder.rglob("*")
                        if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS
                    ]
                    if not folder_audio:
                        # Revisar si dentro hay comprimidos
                        nested_archives = [
                            f for f in folder.iterdir()
                            if f.is_file() and archive_kind(f) is not None
                        ]
                        if nested_archives:
                            sub_jobs, sub_logs = self.ingest_paths(
                                nested_archives,
                                settings,
                                password_provider=password_provider,
                                existing_count=existing_count + len(jobs),
                            )
                            jobs.extend(sub_jobs)
                            logs.extend(sub_logs)
                        continue

                    work_dir = self._new_album_workdir(folder.name)
                    copied_pairs: list[tuple[Path, Path]] = []
                    copied_images: list[Path] = []

                    for src_file in folder.rglob("*"):
                        if not src_file.is_file():
                            continue
                        ext = src_file.suffix.lower()
                        if ext not in AUDIO_EXTENSIONS and ext not in IMAGE_EXTENSIONS:
                            continue
                        rel = src_file.relative_to(folder)
                        dst = work_dir / "origen" / rel
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src_file, dst)
                        if ext in AUDIO_EXTENSIONS:
                            copied_pairs.append((src_file, dst))
                        else:
                            copied_images.append(dst)

                    job = self._build_album_job_from_copies(
                        source_label=folder.name,
                        work_dir=work_dir,
                        copied_audio_pairs=copied_pairs,
                        cover_candidates=copied_images,
                        settings=settings,
                    )
                    jobs.append(job)
                    logs.append(f"Copiado disco '{folder.name}' a copia de trabajo ({len(copied_pairs)} pistas).")
                continue

            if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS:
                loose_audio.append(p)
            else:
                logs.append(f"Archivo ignorado (no es audio ni archivo comprimido): {p.name}")

        if loose_audio and existing_count + len(jobs) < MAX_ALBUMS_PER_BATCH:
            work_dir = self._new_album_workdir(loose_audio[0].parent.name or "Pistas")
            copied_pairs = []
            for src_file in loose_audio:
                dst = work_dir / "origen" / src_file.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst)
                copied_pairs.append((src_file, dst))
            job = self._build_album_job_from_copies(
                source_label=loose_audio[0].parent.name or "Pistas",
                work_dir=work_dir,
                copied_audio_pairs=copied_pairs,
                cover_candidates=[],
                settings=settings,
            )
            jobs.append(job)
            logs.append(f"Copiadas {len(loose_audio)} pistas sueltas a copia de trabajo.")
        elif loose_audio:
            logs.append(_batch_limit_log(loose_audio[0].parent.name or "Pistas"))

        return jobs, logs

    def convert_album_tracks_to_mp3(
        self,
        album: AlbumJob,
        settings: AppSettings,
        *,
        keep_original: bool | None = None,
        progress_cb: Callable[[str], None] | None = None,
    ) -> int:
        """Convierte pistas no-MP3 dentro de la copia de trabajo y las recarga al instante."""
        keep = settings.converter_keep_original if keep_original is None else keep_original
        converted_count = 0
        for track in album.tracks:
            if track.ext.lower() == ".mp3":
                continue
            out_dir = track.working_path.parent
            new_mp3 = convert_to_mp3_320(
                track.working_path,
                out_dir,
                keep_original=keep,
                bitrate=settings.converter_bitrate,
                sample_rate=settings.converter_sample_rate,
                progress_cb=progress_cb,
            )
            track.working_path = new_mp3
            track.ext = ".mp3"
            track.size_bytes = new_mp3.stat().st_size
            track.needs_conversion = False
            meta = read_audio_metadata(new_mp3)
            track.duration_sec = meta["duration_sec"] or track.duration_sec
            track.bitrate_kbps = meta["bitrate_kbps"] or 320
            track.sample_rate_hz = meta["sample_rate_hz"] or settings.converter_sample_rate
            converted_count += 1

        if not album.has_non_mp3 and album.status == "Requiere conversión a MP3":
            album.status = "Revisar género" if not album.root_genre else "Pendiente de revisión"
        return converted_count

    def compute_album_plan(
        self, album: AlbumJob, destination_root: Path, digits: int = 2
    ) -> dict[str, object]:
        """Calcula las rutas destino exactas carpeta por carpeta antes de guardar."""
        recalculate_album_numbering(album)
        root_genre = sanitize_windows_name(album.root_genre or "Metal", is_folder=True)
        artist_folder = sanitize_windows_name(album.artist or album.album_artist or "Artista", is_folder=True)
        album_folder = sanitize_windows_name(album.album or "Álbum", is_folder=True)

        album_dir = destination_root / root_genre / artist_folder / album_folder
        cover_filename = build_cover_filename(album.album or "Álbum")
        cover_path = album_dir / cover_filename

        track_plans: list[dict[str, object]] = []
        for track in album.tracks:
            target_ext = ".mp3" if track.ext.lower() == ".mp3" else track.ext.lower()
            filename = build_track_filename(
                track.file_track_number,
                track.formatted_title or track.raw_title,
                ext=target_ext,
                digits=digits,
            )
            dest_dir = album_dir / track.target_subfolder if track.target_subfolder else album_dir
            track_plans.append(
                {
                    "track": track,
                    "tag_title": track.formatted_title or track.raw_title,
                    "tag_track_str": track.tag_track_str,
                    "filename": filename,
                    "subfolder": track.target_subfolder,
                    "dest_path": dest_dir / filename,
                }
            )

        return {
            "album_dir": album_dir,
            "cover_filename": cover_filename,
            "cover_path": cover_path,
            "tracks": track_plans,
        }

    def commit_album_to_destination(
        self,
        album: AlbumJob,
        destination_root: Path,
        settings: AppSettings,
    ) -> dict[str, object]:
        """Escribe tags ID3v2.3 sobre la copia de trabajo y guarda el álbum en destino."""
        if album.has_non_mp3:
            raise ValueError(
                "El álbum aún contiene pistas que no son MP3. Conviértelas primero en Herramientas > Convertidor."
            )
        if not album.root_genre:
            raise ValueError("Debes confirmar la carpeta raíz (Metal o Dark Electro) antes de guardar.")

        plan = self.compute_album_plan(album, destination_root, digits=settings.track_number_digits)
        album_dir: Path = plan["album_dir"]  # type: ignore[assignment]
        album_dir.mkdir(parents=True, exist_ok=True)

        cover_png_bytes = b""
        if album.cover_bytes:
            cover_png_bytes, w, h = convert_image_to_png_bytes(album.cover_bytes)
            album.cover_bytes = cover_png_bytes
            album.cover_width = w
            album.cover_height = h

        written_files: list[Path] = []
        for item in plan["tracks"]:  # type: ignore[attr-defined]
            track: TrackItem = item["track"]
            dest_path: Path = item["dest_path"]
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            # Escribir etiquetas primero sobre una copia temporal de salida
            staged_mp3 = album.working_dir / f"staged_{track.id}.mp3"
            shutil.copy2(track.working_path, staged_mp3)

            write_mp3_id3v23(
                staged_mp3,
                title=item["tag_title"],
                artist=track.artist or album.artist,
                album_artist=album.album_artist or album.artist,
                album=album.album,
                year=album.year,
                genre=album.genre,
                track_str=item["tag_track_str"],
                cover_png_bytes=cover_png_bytes,
                embed_cover=settings.embed_cover and bool(cover_png_bytes),
                clear_discnumber=settings.always_clear_discnumber,
            )
            shutil.copy2(staged_mp3, dest_path)
            if dest_path.stat().st_size <= 0:
                raise IOError(f"El archivo guardado quedó vacío: {dest_path}")
            written_files.append(dest_path)

        cover_path: Path | None = None
        if settings.save_album_png and cover_png_bytes:
            cover_path = plan["cover_path"]  # type: ignore[assignment]
            cover_path.write_bytes(cover_png_bytes)

        album.status = "Listo / Guardado"
        album.destination_saved_dir = str(album_dir)
        return {
            "album_dir": str(album_dir),
            "written_files": [str(p) for p in written_files],
            "cover_path": str(cover_path) if cover_path else "",
        }
