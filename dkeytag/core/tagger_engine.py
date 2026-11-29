"""Motor de lectura multiformato y escritura estricta ID3v2.3 + portada PNG para DKeyTag."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from mutagen import File as MutagenFile
from mutagen.flac import FLAC
from mutagen.id3 import APIC, ID3, ID3NoHeaderError, TALB, TCON, TIT2, TPE1, TPE2, TRCK, TYER, Encoding
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4
from PIL import Image

from dkeytag.core.formatting import format_artist_name, strip_feat_from_artist


def convert_image_to_png_bytes(source: bytes | Path) -> tuple[bytes, int, int]:
    """Convierte cualquier imagen (JPG, WebP, BMP, PNG) a PNG real y devuelve (bytes, w, h)."""
    if isinstance(source, Path):
        raw = source.read_bytes()
    else:
        raw = source
    with Image.open(io.BytesIO(raw)) as img:
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), img.width, img.height


def _first_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (list, tuple)):
        if not val:
            return ""
        return str(val[0]).strip()
    return str(val).strip()


def _parse_int_pair(raw: str) -> tuple[int, int]:
    """Parsea cadenas tipo '1/11' o '02' a (numero, total)."""
    clean = (raw or "").strip()
    if not clean:
        return 0, 0
    if "/" in clean:
        left, right = clean.split("/", 1)
        try:
            n = int(left.strip())
        except ValueError:
            n = 0
        try:
            tot = int(right.strip())
        except ValueError:
            tot = 0
        return n, tot
    try:
        return int(clean), 0
    except ValueError:
        return 0, 0


def _extract_embedded_cover(audio: Any) -> bytes:
    """Extrae bytes de portada incrustada desde MP3, FLAC, MP4 u otros contenedores."""
    if audio is None:
        return b""
    try:
        if isinstance(audio, MP3) or hasattr(audio, "tags") and isinstance(audio.tags, ID3):
            tags: ID3 = audio.tags  # type: ignore[assignment]
            if tags:
                apics = tags.getall("APIC")
                if apics:
                    return bytes(apics[0].data)
        if isinstance(audio, FLAC):
            if audio.pictures:
                return bytes(audio.pictures[0].data)
        if isinstance(audio, MP4) and audio.tags:
            covr = audio.tags.get("covr")
            if covr:
                return bytes(covr[0])
        if hasattr(audio, "pictures") and audio.pictures:
            return bytes(audio.pictures[0].data)
    except Exception:
        return b""
    return b""


def read_audio_metadata(path: Path) -> dict[str, Any]:
    """Lee metadatos técnicos y etiquetas desde cualquier formato soportado por Mutagen."""
    info: dict[str, Any] = {
        "title": "",
        "artist": "",
        "album_artist": "",
        "album": "",
        "year": "",
        "genre": "",
        "track_number": 0,
        "total_tracks": 0,
        "disc_number": 1,
        "duration_sec": 0.0,
        "bitrate_kbps": 0,
        "sample_rate_hz": 0,
        "cover_bytes": b"",
    }
    try:
        easy = MutagenFile(path, easy=True)
        raw_audio = MutagenFile(path, easy=False)
    except Exception:
        return info

    if raw_audio is not None and getattr(raw_audio, "info", None) is not None:
        audio_info = raw_audio.info
        info["duration_sec"] = float(getattr(audio_info, "length", 0.0) or 0.0)
        bitrate = getattr(audio_info, "bitrate", 0) or 0
        info["bitrate_kbps"] = int(round(bitrate / 1000)) if bitrate > 1000 else int(bitrate)
        info["sample_rate_hz"] = int(getattr(audio_info, "sample_rate", 0) or 0)
        info["cover_bytes"] = _extract_embedded_cover(raw_audio)

    if easy is not None and getattr(easy, "tags", None):
        tags = easy.tags
        info["title"] = _first_str(tags.get("title"))
        info["artist"] = format_artist_name(_first_str(tags.get("artist")))
        info["album_artist"] = format_artist_name(_first_str(tags.get("albumartist"))) or info["artist"]
        info["album"] = _first_str(tags.get("album"))
        date_val = _first_str(tags.get("date")) or _first_str(tags.get("originaldate"))
        info["year"] = date_val[:4] if len(date_val) >= 4 else date_val
        info["genre"] = _first_str(tags.get("genre"))
        trk_n, trk_tot = _parse_int_pair(_first_str(tags.get("tracknumber")))
        dsc_n, _ = _parse_int_pair(_first_str(tags.get("discnumber")))
        info["track_number"] = trk_n
        info["total_tracks"] = trk_tot
        info["disc_number"] = dsc_n if dsc_n > 0 else 1

    return info


def write_mp3_id3v23(
    mp3_path: Path,
    *,
    title: str,
    artist: str,
    album_artist: str,
    album: str,
    year: str,
    genre: str,
    track_str: str,
    cover_png_bytes: bytes = b"",
    embed_cover: bool = True,
    clear_discnumber: bool = True,
) -> None:
    """Escribe tags ID3v2.3 compatibles con Windows/celular/carro en un archivo MP3.

    Reglas obligatorias:
    - ID3v2.3 UTF-16.
    - Título con signos reales (? y :) sin sustituir.
    - Género compuesto con '/' tal cual.
    - discnumber / totaldiscs (TPOS) borrado siempre si clear_discnumber=True.
    - Portada incrustada en formato PNG.
    - v1.1.3 lista blanca: al guardar SOLO quedan TIT2, TPE1, TPE2, TALB,
      TYER (que Mutagen guarda como TDRC en v2.3), TRCK, TCON y la portada APIC. Todo lo demás que trajera el
      archivo original (TCOM, TPE3, TPE4, TPUB, TCOP, TBPM, TENC, TEXT,
      TKEY, TCMP, TMED, TXXX, COMM, USLT, UFID, PRIV, POPM, GEOB…)
      (El TDRC viejo también se borra antes de reescribir el año.)
      se borra. La limpieza NO es retroactiva: solo limpia al guardar.
    - v1.1.3 feat.: artista e intérprete del álbum quedan solo con la
      banda; el [Feat. X] vive solo en el título, que no se toca.
    """
    # v1.1.3: el [Feat.] nunca llega a TPE1/TPE2, ni aunque venga en el tag
    # original, en MusicBrainz o escrito a mano en Etiquetas.
    artist = strip_feat_from_artist(artist)
    album_artist = strip_feat_from_artist(album_artist) or artist

    try:
        tags = ID3(mp3_path)
    except ID3NoHeaderError:
        tags = ID3()

    # v1.1.3 lista blanca: solo sobreviven las 7 tramas de texto que
    # DKeyTag escribe (y TPOS solo si clear_discnumber=False, por respeto
    # a ese ajuste). La portada APIC se borra aquí y se repone abajo solo
    # si embed_cover trae portada, así que una portada vieja tampoco queda.
    _kept = {"TIT2", "TPE1", "TPE2", "TALB", "TYER", "TRCK", "TCON"}
    if not clear_discnumber:
        _kept.add("TPOS")
    for key in list(tags.keys()):
        if key.split(":", 1)[0].upper() not in _kept:
            del tags[key]
    # Limpiar las tramas que reescribimos para evitar duplicados o residuos
    for frame_id in ("TIT2", "TPE1", "TPE2", "TALB", "TYER", "TRCK", "TCON"):
        tags.delall(frame_id)

    enc = Encoding.UTF16
    if title:
        tags.add(TIT2(encoding=enc, text=title))
    if artist:
        tags.add(TPE1(encoding=enc, text=artist))
    if album_artist or artist:
        tags.add(TPE2(encoding=enc, text=album_artist or artist))
    if album:
        tags.add(TALB(encoding=enc, text=album))
    if year:
        tags.add(TYER(encoding=enc, text=year[:4]))
    if track_str:
        tags.add(TRCK(encoding=enc, text=track_str))
    if genre:
        tags.add(TCON(encoding=enc, text=genre))

    if embed_cover and cover_png_bytes:
        png_bytes, _, _ = convert_image_to_png_bytes(cover_png_bytes)
        tags.delall("APIC")
        tags.add(
            APIC(
                encoding=Encoding.LATIN1,
                mime="image/png",
                type=3,
                desc="Cover",
                data=png_bytes,
            )
        )

    tags.save(mp3_path, v2_version=3, v1=0)
