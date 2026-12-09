"""Suite integral de pruebas de DKeyTag v1.1.3.

Verifica:
- Todas las reglas de formateo y renombrado de pistas.
- Los 6 discos de prueba exactos sobre copia (sin modificar jamás los originales).
- Discos dobles separados (CD 1 / CD 2) y juntos, con TPOS vacío y TRCK consecutivo.
- Extractor .zip con filtro de archivos basura y bloqueo anti-Zip Slip.
- Convertidor FFmpeg a MP3 320 kbps 44.1 kHz ID3v2.3 y bloqueo MP3 -> FLAC.
- Arranque limpio de MainWindow con las 5 pestañas exactas.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import struct
import tarfile
import wave
import zipfile
from pathlib import Path

import pytest
from mutagen.id3 import ID3
from mutagen.mp3 import MP3
from PIL import Image

from dkeytag.config import AppSettings
from dkeytag.core.archive_extractor import (
    ArchiveExtractionError,
    archive_kind,
    extract_archive,
    extract_tar_archive,
    extract_zip_archive,
)
from dkeytag.core.audio_converter import AudioConversionError, convert_to_mp3_320, find_ffmpeg
from dkeytag.core.formatting import (
    build_cover_filename,
    build_track_filename,
    format_album_name,
    format_artist_name,
    format_tag_title,
)
from dkeytag.core.multidisc import recalculate_album_numbering
from dkeytag.core.tagger_engine import write_mp3_id3v23
from dkeytag.core.workspace import WorkspaceManager
from dkeytag.models import AlbumJob, TrackItem


def _make_dummy_mp3(path: Path) -> None:
    """Crea un MP3 mínimo válido de 1 frame MPEG1 Layer3 128kbps 44.1kHz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Frame header 0xFF 0xFB 0x90 0x00 (MPEG1 Layer3 128kbps 44100Hz stereo = 417 bytes)
    frame = b"\xff\xfb\x90\x00" + (b"\x00" * 413)
    path.write_bytes(frame * 4)


def _make_dummy_png_bytes(color: tuple[int, int, int] = (128, 115, 151)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (600, 600), color).save(buf, format="PNG")
    return buf.getvalue()


def _make_dummy_wav(path: Path, duration_sec: float = 0.25) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 44100
    n_samples = int(sr * duration_sec)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_samples):
            val = int(12000 * math.sin(2 * math.pi * 440 * i / sr))
            frames.extend(struct.pack("<hh", val, val))
        wf.writeframes(bytes(frames))


def test_track_renaming_rules_exact() -> None:
    # 1 y 2. Dos dígitos sin guion
    t1 = format_tag_title("dream stealer")
    assert t1 == "Dream Stealer"
    assert build_track_filename(1, t1) == "01 Dream Stealer.mp3"

    # 3. Title Case + contracción con apóstrofe + &
    assert format_tag_title("don't look down") == "Don't Look Down"
    assert format_tag_title("liars & thieves") == "Liars & Thieves"
    assert format_tag_title("march of the miscreants") == "March Of The Miscreants"

    # 4. Puntos legítimos, comas, ... y guiones internos preservados; '_' limpiado
    assert format_tag_title("fate (death is coming... again!)") == "Fate [Death Is Coming... Again!]"
    assert format_tag_title("no_kings - no_masters") == "No Kings - No Masters"
    assert format_tag_title("01.dream_stealer", from_raw_filename=True) == "01 Dream Stealer"

    # 5 y 6. Paréntesis () -> corchetes []
    assert format_tag_title("Presage (Instrumental)") == "Presage [Instrumental]"
    assert format_tag_title("Vivre Libre (Blaspheme Cover)") == "Vivre Libre [Blaspheme Cover]"
    assert format_tag_title("Track (Feat. Adrian Bellue)") == "Track [Feat. Adrian Bellue]"

    # 7. Unicode / Diacríticos / Cirílico / Japonés + Inglés sin transliterar
    assert format_tag_title("Förnyelse i tre akter") == "Förnyelse I Tre Akter"
    assert format_tag_title("1914 (The Siege of Przemyśl)") == "1914 [The Siege Of Przemyśl]"
    assert format_tag_title("1916 (The Südtirol Offensive)") == "1916 [The Südtirol Offensive]"
    assert format_tag_title("arătarea") == "Arătarea"
    assert format_tag_title("strânsura") == "Strânsura"
    assert format_tag_title("мещера") == "Мещера"
    assert format_tag_title("отголоски разума") == "Отголоски Разума"
    assert format_tag_title("хрен") == "Хрен"
    assert format_tag_title("イントロ (Intro)") == "イントロ [Intro]"
    assert format_tag_title("ムーンティアーズ (Moontears)") == "ムーンティアーズ [Moontears]"
    assert format_album_name("夜明けの空へ (To the Dawn Sky)") == "夜明けの空へ [To The Dawn Sky]"

    # 9. Divergencia Archivo vs Tag en Windows (? -> ¿ y : -> " - ")
    tag_q = format_tag_title("War Out (The End?)")
    assert tag_q == "War Out [The End?]"
    assert build_track_filename(10, tag_q) == "10 War Out [The End¿].mp3"

    tag_colon = format_tag_title("1918, Pt. 1: WIA (Wounded in Action)")
    assert tag_colon == "1918, Pt. 1: WIA [Wounded In Action]"
    assert build_track_filename(6, tag_colon) == "06 1918, Pt. 1 - WIA [Wounded In Action].mp3"


def test_case1_arch_enemy_blood_dynasty(tmp_path: Path) -> None:
    src_dir = tmp_path / "Descargas" / "Arch Enemy - Blood Dynasty"
    titles = [
        "Dream Stealer",
        "Illuminate The Path",
        "March Of The Miscreants",
        "A Million Suns",
        "Don't Look Down",
        "Presage (Instrumental)",
        "Blood Dynasty",
        "Paper Tiger",
        "Vivre Libre (Blaspheme Cover)",
        "The Pendulum",
        "Liars & Thieves",
    ]
    orig_hashes: dict[str, str] = {}
    for idx, t in enumerate(titles, start=1):
        mp3 = src_dir / f"{idx:02d} - {t}.mp3"
        _make_dummy_mp3(mp3)
        write_mp3_id3v23(
            mp3,
            title=t,
            artist="Arch Enemy",
            album_artist="Arch Enemy",
            album="Blood Dynasty",
            year="2025",
            genre="Melodic Death Metal",
            track_str=f"{idx}/11",
        )
        orig_hashes[mp3.name] = hashlib.sha256(mp3.read_bytes()).hexdigest()

    ws = WorkspaceManager()
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    jobs, _ = ws.ingest_paths([src_dir], settings)
    assert len(jobs) == 1
    alb = jobs[0]
    alb.root_genre = "Metal"
    alb.cover_bytes = _make_dummy_png_bytes()

    dest_root = tmp_path / "Música"
    res = ws.commit_album_to_destination(alb, dest_root, settings)
    album_dir = Path(res["album_dir"])
    assert album_dir == dest_root / "Metal" / "Arch Enemy" / "Blood Dynasty"
    assert (album_dir / "Blood Dynasty.png").exists()
    assert (album_dir / "01 Dream Stealer.mp3").exists()
    assert (album_dir / "05 Don't Look Down.mp3").exists()
    assert (album_dir / "06 Presage [Instrumental].mp3").exists()
    assert (album_dir / "09 Vivre Libre [Blaspheme Cover].mp3").exists()
    assert (album_dir / "11 Liars & Thieves.mp3").exists()

    # Verificar ID3v2.3, APIC PNG y TPOS vacío
    id3 = ID3(album_dir / "06 Presage [Instrumental].mp3")
    assert id3.version == (2, 3, 0)
    assert str(id3["TIT2"]) == "Presage [Instrumental]"
    assert str(id3["TRCK"]) == "6/11"
    assert "TPOS" not in id3
    assert id3.getall("APIC")[0].mime == "image/png"

    # Originales intactos en Descargas
    for name, h in orig_hashes.items():
        assert hashlib.sha256((src_dir / name).read_bytes()).hexdigest() == h
    ws.cleanup_session()


def test_case2_1914_viribus_unitis_tag_vs_file(tmp_path: Path) -> None:
    ws = WorkspaceManager()
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    src_dir = tmp_path / "Descargas" / "1914"
    raw_tracks = [
        (1, "War In (The Beginning Of The Fall) (Instrumental)"),
        (6, "1918, Pt. 1: WIA (Wounded In Action)"),
        (10, "War Out (The End?)"),
    ]
    for num, raw_t in raw_tracks:
        p = src_dir / f"{num:02d} track.mp3"
        _make_dummy_mp3(p)
        write_mp3_id3v23(
            p,
            title=raw_t,
            artist="1914",
            album_artist="1914",
            album="Viribus Unitis",
            year="2025",
            genre="Blackened Death/Doom Metal",
            track_str=str(num),
        )
    jobs, _ = ws.ingest_paths([src_dir], settings)
    alb = jobs[0]
    alb.root_genre = "Metal"
    alb.cover_bytes = _make_dummy_png_bytes()

    res = ws.commit_album_to_destination(alb, tmp_path / "Música", settings)
    album_dir = Path(res["album_dir"])
    assert (album_dir / "01 War In [The Beginning Of The Fall] [Instrumental].mp3").exists()
    f6 = album_dir / "06 1918, Pt. 1 - WIA [Wounded In Action].mp3"
    f10 = album_dir / "10 War Out [The End¿].mp3"
    assert f6.exists()
    assert f10.exists()
    assert str(ID3(f6)["TIT2"]) == "1918, Pt. 1: WIA [Wounded In Action]"
    assert str(ID3(f10)["TIT2"]) == "War Out [The End?]"
    assert str(ID3(f10)["TCON"]) == "Blackened Death/Doom Metal"
    ws.cleanup_session()


def test_case3_clekktor_2_0_multidisc_separated_and_merged(tmp_path: Path) -> None:
    ws = WorkspaceManager()
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    src_dir = tmp_path / "Descargas" / "C-Lekktor - 2.0"

    # CD 1: 9 pistas, CD 2: 10 pistas (total 19)
    for i in range(1, 10):
        p = src_dir / "CD 1" / f"{i:02d} Track {i}.mp3"
        _make_dummy_mp3(p)
        write_mp3_id3v23(p, title=f"Track {i}", artist="C-Lekktor", album_artist="C-Lekktor", album="2.0", year="2024", genre="Dark Electro/Aggrotech", track_str=f"{i}/9")

    cd2_titles = ["Always You", "Infected (2.0)"] + [f"Bonus {i}" for i in range(3, 11)]
    for i, t in enumerate(cd2_titles, start=1):
        p = src_dir / "CD 2" / f"{i:02d} {t}.mp3"
        _make_dummy_mp3(p)
        write_mp3_id3v23(p, title=t, artist="C-Lekktor", album_artist="C-Lekktor", album="2.0", year="2024", genre="Dark Electro/Aggrotech", track_str=f"{i}/10")

    jobs, _ = ws.ingest_paths([src_dir], settings)
    alb = jobs[0]
    assert alb.is_multidisc_detected is True
    assert alb.multidisc_mode == "separated"
    alb.root_genre = "Dark Electro"
    alb.cover_bytes = _make_dummy_png_bytes()

    # Separado por defecto
    res = ws.commit_album_to_destination(alb, tmp_path / "Música", settings)
    album_dir = Path(res["album_dir"])
    f_cd2_01 = album_dir / "CD 2" / "01 Always You.mp3"
    f_cd2_02 = album_dir / "CD 2" / "02 Infected [2.0].mp3"
    assert f_cd2_01.exists()
    assert f_cd2_02.exists()
    assert str(ID3(f_cd2_01)["TRCK"]) == "10/19"
    assert str(ID3(f_cd2_02)["TRCK"]) == "11/19"
    assert "TPOS" not in ID3(f_cd2_01)
    assert (album_dir / "2.0.png").exists()

    # Variante juntos
    alb.multidisc_mode = "merged"
    res_merged = ws.commit_album_to_destination(alb, tmp_path / "Música_Juntos", settings)
    merged_dir = Path(res_merged["album_dir"])
    assert (merged_dir / "10 Always You.mp3").exists()
    assert str(ID3(merged_dir / "10 Always You.mp3")["TRCK"]) == "10/19"
    assert "TPOS" not in ID3(merged_dir / "10 Always You.mp3")
    ws.cleanup_session()


def test_cases_4_5_6_editions_and_japanese(tmp_path: Path) -> None:
    assert build_cover_filename(format_album_name("Lost Alone (Remaster)")) == "Lost Alone [Remaster].png"
    assert build_cover_filename(format_album_name("Secrets Of The Mind (Remixed)")) == "Secrets Of The Mind [Remixed].png"
    assert format_artist_name("Mind.In.A.Box") == "Mind.In.A.Box"

    # Karévana bilingüe
    alb_name = format_album_name("夜明けの空へ [To The Dawn Sky]")
    assert alb_name == "夜明けの空へ [To The Dawn Sky]"
    assert build_cover_filename(alb_name) == "夜明けの空へ [To The Dawn Sky].png"
    assert build_track_filename(1, format_tag_title("イントロ [Intro]")) == "01 イントロ [Intro].mp3"
    assert build_track_filename(2, format_tag_title("ムーンティアーズ [Moontears]")) == "02 ムーンティアーズ [Moontears].mp3"


def test_zip_extraction_and_zip_slip_protection(tmp_path: Path) -> None:
    clean_zip = tmp_path / "album.zip"
    with zipfile.ZipFile(clean_zip, "w") as zf:
        zf.writestr("01 Song.mp3", b"\xff\xfb\x90\x00" + b"\x00" * 413)
        zf.writestr("cover.png", _make_dummy_png_bytes())
        zf.writestr("info.nfo", b"basura")
        zf.writestr("rip.cue", b"basura")
        zf.writestr("readme.txt", b"basura")

    out_dir = tmp_path / "out_clean"
    audio, imgs = extract_zip_archive(clean_zip, out_dir)
    assert len(audio) == 1
    assert len(imgs) == 1
    assert not list(out_dir.rglob("*.nfo"))
    assert not list(out_dir.rglob("*.txt"))

    bad_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../malicioso.mp3", b"bad")
    with pytest.raises(ArchiveExtractionError):
        extract_zip_archive(bad_zip, tmp_path / "out_evil")


def test_archive_kind_detects_compound_suffixes() -> None:
    """v1.1.8: archive_kind detecta .tar.gz/.tgz/.tar.bz2/.tar.xz y no confunde un .gz solo."""
    assert archive_kind("Disco.tar.gz") == ".tar.gz"
    assert archive_kind("Disco.tgz") == ".tgz"
    assert archive_kind("Disco.tar.bz2") == ".tar.bz2"
    assert archive_kind("Disco.tbz2") == ".tbz2"
    assert archive_kind("Disco.tar.xz") == ".tar.xz"
    assert archive_kind("Disco.txz") == ".txz"
    assert archive_kind("Disco.tar") == ".tar"
    assert archive_kind("Disco.zip") == ".zip"
    assert archive_kind("Disco.rar") == ".rar"
    assert archive_kind("Disco.7z") == ".7z"
    assert archive_kind("Disco.TAR.GZ") == ".tar.gz"
    assert archive_kind("Disco.gz") is None  # un .gz solo NO es un tar
    assert archive_kind("Disco.mp3") is None
    assert archive_kind("Disco") is None


def test_archive_stem_strips_compound_suffix() -> None:
    """v1.1.8: el nombre base de un .tar.gz no deja colgando el .tar."""
    from dkeytag.core.archive_extractor import archive_stem

    assert archive_stem("Grymheart - Wake Not The Beast.tar.gz") == "Grymheart - Wake Not The Beast"
    assert archive_stem("Disco.tgz") == "Disco"
    assert archive_stem("Disco.zip") == "Disco"
    assert archive_stem("Disco.7z") == "Disco"


def _make_tar_archive(path: Path, mode: str) -> None:
    """Crea un tar de prueba con 1 MP3, 1 portada y basura que debe ignorarse."""
    mp3_data = b"\xff\xfb\x90\x00" + b"\x00" * 413
    members = [
        ("01 Song.mp3", mp3_data),
        ("cover.png", _make_dummy_png_bytes()),
        ("info.nfo", b"basura"),
        ("rip.cue", b"basura"),
    ]
    with tarfile.open(path, mode) as tf:
        for arcname, data in members:
            info = tarfile.TarInfo(arcname)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))


def test_tar_gz_and_tgz_extraction_and_zip_slip(tmp_path: Path) -> None:
    """v1.1.8: .tar.gz y .tgz reales extraen solo audio+portada y bloquean Zip Slip."""
    for name, mode in (("album.tar.gz", "w:gz"), ("album.tgz", "w:gz")):
        archive = tmp_path / name
        _make_tar_archive(archive, mode)
        out_dir = tmp_path / f"out_{name}"
        audio, imgs = extract_archive(archive, out_dir)
        assert len(audio) == 1
        assert len(imgs) == 1
        assert not list(out_dir.rglob("*.nfo"))
        assert not list(out_dir.rglob("*.cue"))

    bad_tar = tmp_path / "evil.tar.gz"
    with tarfile.open(bad_tar, "w:gz") as tf:
        data = b"bad"
        info = tarfile.TarInfo("../../malicioso.mp3")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    with pytest.raises(ArchiveExtractionError):
        extract_tar_archive(bad_tar, tmp_path / "out_evil_tar")


def test_tar_bz2_and_xz_extraction(tmp_path: Path) -> None:
    """v1.1.8: .tar.bz2 y .tar.xz reales se extraen con el mismo filtro."""
    for name, mode in (("album.tar.bz2", "w:bz2"), ("album.tar.xz", "w:xz")):
        archive = tmp_path / name
        _make_tar_archive(archive, mode)
        audio, imgs = extract_archive(archive, tmp_path / f"out_{name}")
        assert len(audio) == 1
        assert len(imgs) == 1


def test_7z_dispatch_uses_7z_command(tmp_path: Path, monkeypatch) -> None:
    """v1.1.8: extract_archive(.7z) ya no rechaza el formato y usa el comando 7z.

    v1.1.10-fix: el descubrimiento ahora es find_all_archive_extractors (el
    refactor del fallback lo usa vía _candidate_extractors); simular la vieja
    find_archive_extractor quedó muerto — en Windows el buscador real corría
    y encontraba C:\\Program Files\\7-Zip\\7z.exe, fallando el assert. Por eso
    se simula find_all_archive_extractors, como ya hace el test vecino.
    """
    import subprocess as _subprocess

    import dkeytag.core.archive_extractor as ae

    archive = tmp_path / "disco.7z"
    archive.write_bytes(b"falso-7z")
    out_dir = tmp_path / "out_7z"
    seen_cmds: list[list[str]] = []

    class _FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def _fake_run(cmd, **_kwargs):
        seen_cmds.append(list(cmd))
        dest = next((Path(part[2:]) for part in cmd if part.startswith("-o")), None)
        assert dest is not None
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "01 Song.mp3").write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 413)
        (dest / "cover.png").write_bytes(_make_dummy_png_bytes())
        (dest / "info.nfo").write_bytes(b"basura")
        return _FakeProc()

    monkeypatch.setattr(ae, "find_all_archive_extractors", lambda: [("7z", Path("/usr/bin/7z"))])
    monkeypatch.setattr(_subprocess, "run", _fake_run)
    audio, imgs = ae.extract_archive(archive, out_dir)
    assert len(audio) == 1
    assert len(imgs) == 1
    assert seen_cmds and seen_cmds[0][0] == str(Path("/usr/bin/7z"))  # v1.1.8-fix: en Windows str(Path) usa "\"; comparar contra el mismo str() es independiente de la plataforma
    assert Path(seen_cmds[0][0]).name == "7z"
    assert "x" in seen_cmds[0]
    assert str(archive) in seen_cmds[0]


def test_7z_with_only_unrar_raises_clear_error(tmp_path: Path, monkeypatch) -> None:
    """v1.1.8: si solo hay UnRAR, el .7z falla con un mensaje claro (UnRAR no abre .7z).

    v1.1.10: el descubrimiento ahora es find_all_archive_extractors; UnRAR
    sigue sin intentarse jamás para .7z.
    """
    import dkeytag.core.archive_extractor as ae

    monkeypatch.setattr(ae, "find_all_archive_extractors", lambda: [("unrar", Path("UnRAR.exe"))])
    with pytest.raises(ArchiveExtractionError, match="UnRAR no abre"):
        ae.extract_archive(tmp_path / "disco.7z", tmp_path / "out")


def test_7z_fallback_to_winrar_when_7z_fails(tmp_path: Path, monkeypatch) -> None:
    """v1.1.10: si 7z falla al extraer un .7z, se prueba con el siguiente (WinRAR)."""
    import subprocess as _subprocess

    import dkeytag.core.archive_extractor as ae

    archive = tmp_path / "disco.7z"
    archive.write_bytes(b"falso-7z")
    out_dir = tmp_path / "out_7z"

    seven_zip = tmp_path / "bin" / "7z.exe"
    winrar = tmp_path / "WinRAR.exe"

    class _FakeProc:
        def __init__(self, returncode: int, stdout: str = "", stderr: str = "") -> None:
            self.returncode = returncode
            self.stdout = stdout
            self.stderr = stderr

    seen: list[str] = []

    def _fake_run(cmd, **_kwargs):
        seen.append(Path(cmd[0]).name)
        if Path(cmd[0]) == seven_zip:
            # El 7z falla (p. ej. sin su 7z.dll: Codec Load Error) y deja un parcial.
            dest = next((Path(part[2:]) for part in cmd if part.startswith("-o")), None)
            assert dest is not None
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "00 Parcial.mp3").write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 413)
            return _FakeProc(1, stderr="Cannot open the file as archive")
        # WinRAR sí extrae: su comando es [exe, x, -o+, -y, archivo, destino].
        dest = Path(cmd[-1])
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "01 Song.mp3").write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 413)
        (dest / "cover.png").write_bytes(_make_dummy_png_bytes())
        return _FakeProc(0)

    monkeypatch.setattr(
        ae,
        "find_all_archive_extractors",
        lambda: [("7z", seven_zip), ("winrar", winrar)],
    )
    monkeypatch.setattr(_subprocess, "run", _fake_run)
    audio, imgs = ae.extract_archive(archive, out_dir)
    assert seen == ["7z.exe", "WinRAR.exe"]
    # El parcial del intento fallido se limpió: solo quedan los archivos buenos.
    assert [p.name for p in audio] == ["01 Song.mp3"]
    assert [p.name for p in imgs] == ["cover.png"]


def test_7z_fallback_all_fail_lists_tried_extractors(tmp_path: Path, monkeypatch) -> None:
    """v1.1.10: si todos los extractores fallan, el error lista los intentados."""
    import subprocess as _subprocess

    import dkeytag.core.archive_extractor as ae

    archive = tmp_path / "disco.7z"
    archive.write_bytes(b"falso-7z")
    out_dir = tmp_path / "out_7z"

    class _FakeProc:
        returncode = 1
        stdout = ""
        stderr = "Cannot open the file as archive"

    def _fake_run(cmd, **_kwargs):
        return _FakeProc()

    monkeypatch.setattr(
        ae,
        "find_all_archive_extractors",
        lambda: [("7z", Path("/usr/bin/7z")), ("winrar", Path("WinRAR.exe"))],
    )
    monkeypatch.setattr(_subprocess, "run", _fake_run)
    with pytest.raises(
        ArchiveExtractionError, match="se intentaron 7z, WinRAR.exe y todos fallaron"
    ) as excinfo:
        ae.extract_archive(archive, out_dir)
    assert "Último error: Error al descomprimir disco.7z" in str(excinfo.value)


def test_ingest_accepts_tar_gz_archive(tmp_path: Path) -> None:
    """v1.1.8: la ingesta acepta un .tar.gz como un disco más (fin a fin)."""
    from dkeytag.core.workspace import WorkspaceManager

    mp3 = tmp_path / "01 Wake Not The Beast.mp3"
    _make_dummy_mp3(mp3)
    write_mp3_id3v23(
        mp3, title="Wake Not The Beast", artist="Grymheart", album_artist="Grymheart",
        album="Wake Not The Beast", year="2026", genre="Power Metal", track_str="1/1",
    )
    archive = tmp_path / "Grymheart - Wake Not The Beast.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(mp3, arcname=mp3.name)
    ws = WorkspaceManager()
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    jobs, _logs = ws.ingest_paths([archive], settings)
    assert len(jobs) == 1
    assert jobs[0].album == "Wake Not The Beast"
    assert len(jobs[0].tracks) == 1
    assert jobs[0].source_label == "Grymheart - Wake Not The Beast"
    ws.cleanup_session()


def test_ffmpeg_converter_real_and_block_mp3_to_flac(tmp_path: Path) -> None:
    assert find_ffmpeg() is not None
    wav_in = tmp_path / "01 Prueba.wav"
    _make_dummy_wav(wav_in)

    mp3_out = convert_to_mp3_320(wav_in, tmp_path / "conv", keep_original=True)
    assert mp3_out.exists()
    assert wav_in.exists()  # Original conservado por defecto

    info = MP3(mp3_out).info
    assert info.sample_rate == 44100
    assert info.bitrate >= 300000

    with pytest.raises(AudioConversionError):
        convert_to_mp3_320(mp3_out, tmp_path / "conv", target_format="flac")


def test_ui_main_window_clean_tabs(tmp_path: Path) -> None:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    _ = app
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    tabs = [b.text().strip() for b in win.nav_buttons]
    assert tabs == ["Etiquetas", "Archivos", "Colección", "Herramientas", "Ajustes"]
    assert "Trabajando sobre una copia" in win.copy_btn.text()
    win.close()


def test_album_save_blockers(tmp_path: Path) -> None:
    """Guardar lote: un disco no listo se omite con su motivo."""
    from dkeytag.core.workspace import album_save_blockers

    empty = AlbumJob(id="vacio", working_dir=tmp_path, source_label="Vacío")
    blockers = album_save_blockers(empty)
    assert any("Sin pistas" in b for b in blockers)
    assert any("raíz" in b for b in blockers)

    _make_dummy_mp3(tmp_path / "01 Prueba.mp3")
    ready = AlbumJob(
        id="listo",
        working_dir=tmp_path,
        source_label="Listo",
        artist="Egata",
        album="Nightwail",
        year="2026",
        genre="Black Metal",
        root_genre="Metal",
    )
    ready.tracks = [
        TrackItem(
            id="t1",
            working_path=tmp_path / "01 Prueba.mp3",
            original_path=tmp_path / "01 Prueba.mp3",
            original_filename="01 Prueba.mp3",
            ext=".mp3",
            size_bytes=1668,
            raw_title="Prueba",
            formatted_title="Prueba",
        )
    ]
    assert album_save_blockers(ready) == []

    ready.mb_match_confidence = "low"
    ready.mb_matched_tracks = 2
    ready.mb_total_tracks = 9
    assert any("MATCH ROJO" in b for b in album_save_blockers(ready))

    ready.mb_match_confidence = "none"
    ready.destination_saved_dir = str(tmp_path / "Música" / "Metal" / "Egata" / "Nightwail")
    assert any("Ya guardado" in b for b in album_save_blockers(ready))


def test_batch_commit_two_albums(tmp_path: Path) -> None:
    """El lote guarda disco por disco, cada uno en su propia carpeta."""
    from dkeytag.core.workspace import album_save_blockers

    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    ws = WorkspaceManager()
    for album_id, artist, album in (
        ("a1", "Egata", "Nightwail"),
        ("a2", "Pessymism", "El Gesto Del Olvido"),
    ):
        src = tmp_path / album_id
        _make_dummy_mp3(src / "01 Prueba.mp3")
        write_mp3_id3v23(
            src / "01 Prueba.mp3",
            title="Prueba",
            artist=artist,
            album_artist=artist,
            album=album,
            year="2026",
            genre="Black Metal",
            track_str="1/1",
        )
    jobs, _ = ws.ingest_paths([tmp_path / "a1", tmp_path / "a2"], settings)
    assert len(jobs) == 2
    saved = []
    failed = []
    for alb in jobs:
        alb.root_genre = "Metal"
        alb.cover_bytes = _make_dummy_png_bytes()
        if album_save_blockers(alb):
            continue
        try:
            saved.append(
                ws.commit_album_to_destination(alb, tmp_path / "Música", settings)
            )
        except Exception as exc:  # noqa: BLE001 - un disco no cancela el lote
            failed.append(str(exc))
    assert len(saved) == 2 and not failed
    assert (tmp_path / "Música" / "Metal" / "Egata" / "Nightwail" / "01 Prueba.mp3").exists()
    assert (tmp_path / "Música" / "Metal" / "Pessymism" / "El Gesto Del Olvido" / "01 Prueba.mp3").exists()
    assert (tmp_path / "Música" / "Metal" / "Egata" / "Nightwail" / "Nightwail.png").exists()
    ws.cleanup_session()


def test_cd_ripper_missing_freaccmd_raises(tmp_path: Path) -> None:
    """Sin freaccmd no se finge nada: rip_disc falla con CDRipError."""
    from dkeytag.core.cd_ripper import CDRipError, rip_disc

    with pytest.raises(CDRipError):
        rip_disc(Path(r"C:\no-existe\freaccmd.exe"), 0, tmp_path)


def test_list_cd_drives_empty_off_windows() -> None:
    """Fuera de Windows no hay unidades que listar."""
    import os

    from dkeytag.core.cd_ripper import list_cd_drives

    if os.name == "nt":
        pytest.skip("Solo fuera de Windows")
    assert list_cd_drives() == []


def test_album_name_strips_ep_lp() -> None:
    """v1.1.1: el nombre del álbum queda solo con su nombre, sin [EP] ni [LP]."""
    assert format_album_name("Desolate Soul [EP]") == "Desolate Soul"
    assert format_album_name("Album (LP)") == "Album"
    assert format_album_name("Name [EP] [Remaster]") == "Name [Remaster]"
    assert format_album_name("Lost Alone [Remaster]") == "Lost Alone [Remaster]"
    assert format_album_name("EPIC [EP]") == "EPIC"


def test_cover_auto_prefers_higher_resolution() -> None:
    """v1.1.1: la portada en línea solo gana si es más grande Y coincide el disco."""
    from dkeytag.models import CoverCandidate
    from dkeytag.services.cover_auto import cover_title_matches, pick_better_cover

    online = CoverCandidate(
        provider="Bandcamp",
        title="Runes Of Darkness And Blood (Black Flame Altar)",
        url="https://example.invalid/x.png",
        width=1200,
        height=1200,
        image_bytes=b"x",
    )
    # La de línea gana: más resolución y coincide banda + disco.
    assert (
        pick_better_cover(600, 600, [online], "Black Flame Altar", "Runes Of Darkness And Blood")
        is online
    )
    # La local gana: más resolución.
    assert (
        pick_better_cover(1400, 1400, [online], "Black Flame Altar", "Runes Of Darkness And Blood")
        is None
    )
    # Sin local, la segura gana.
    assert (
        pick_better_cover(0, 0, [online], "Black Flame Altar", "Runes Of Darkness And Blood")
        is online
    )
    # Sin coincidencia, la local se queda aunque la de línea sea más grande.
    wrong = CoverCandidate(
        provider="Bandcamp",
        title="Other Album (Other Band)",
        url="https://example.invalid/y.png",
        width=2000,
        height=2000,
        image_bytes=b"y",
    )
    assert (
        pick_better_cover(600, 600, [wrong], "Black Flame Altar", "Runes Of Darkness And Blood")
        is None
    )
    assert cover_title_matches(
        "Black Flame Altar",
        "Runes Of Darkness And Blood",
        "Runes Of Darkness And Blood (Black Flame Altar)",
    )
    assert cover_title_matches(
        "Black Flame Altar",
        "Runes Of Darkness And Blood",
        "Black Flame Altar - Runes Of Darkness And Blood",
    )
    assert not cover_title_matches(
        "Black Flame Altar", "Runes Of Darkness And Blood", "Other Album (Other Band)"
    )


def test_generate_assets_logo_has_no_text() -> None:
    """Regresión v1.1.0: el generador embebía un SVG con <text> y horneaba cuadros."""
    root = Path(__file__).resolve().parent.parent
    logo_svg = (root / "assets" / "logo-dkeytag.svg").read_text(encoding="utf-8")
    assert "<text" not in logo_svg
    gen = (root / "tools" / "generate_assets.py").read_text(encoding="utf-8")
    assert "<text x=" not in gen
    assert "LOGO_SVG" not in gen


def test_auto_cover_search_default_on() -> None:
    """v1.1.1: la búsqueda automática de portada viene activada por default."""
    assert AppSettings().auto_cover_search is True


def test_batch_limit_enforced_at_ingest(tmp_path: Path) -> None:
    """v1.1.1: el lote admite máximo 20 discos; el 21.º se rechaza sin copiar."""
    from dkeytag.core.workspace import MAX_ALBUMS_PER_BATCH, WorkspaceManager

    assert MAX_ALBUMS_PER_BATCH == 20
    parent = tmp_path / "lote"
    for i in range(1, 22):
        _make_dummy_mp3(parent / f"Álbum {i:02d}" / "01 Pista.mp3")
    ws = WorkspaceManager()
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    jobs, logs = ws.ingest_paths([parent], settings)
    assert len(jobs) == 20
    assert any("Límite de lote" in log for log in logs)
    # Sin copias huérfanas del disco rechazado en trabajo/.
    assert len(list(ws.session_dir.iterdir())) == 20
    # Con 19 ya cargados, solo entra 1 más.
    jobs2, logs2 = ws.ingest_paths([parent], settings, existing_count=19)
    assert len(jobs2) == 1
    assert any("Límite de lote" in log for log in logs2)
    ws.cleanup_session()


def test_cover_search_max_concurrent() -> None:
    """v1.1.1: como mucho 4 búsquedas de portada en línea a la vez."""
    from dkeytag.ui.cover_search_worker import CoverAutoSearchWorker

    assert CoverAutoSearchWorker.MAX_CONCURRENT_SEARCHES == 4


def test_app_version_is_1_1_10() -> None:
    """v1.1.10: la versión de la app sube a 1.1.10 (el instalador empaqueta 7z.dll)."""
    from dkeytag import APP_VERSION

    assert APP_VERSION == "1.1.10"


def test_installer_packages_7z_exe() -> None:
    """Regresión v1.1.9: el instalador empaqueta 7z.exe y 7zr.exe en bin/.

    En v1.1.8 el portable sí copiaba 7z.exe a bin/, pero installer/dkeytag.iss
    [Files] solo incluía DKeyTag.exe, bin/ffmpeg.exe y el LEEME: el setup
    nunca instalaba 7z.exe y en Windows solo quedaba UnRAR, que no abre .7z.
    """
    root = Path(__file__).resolve().parent.parent
    iss = (root / "installer" / "dkeytag.iss").read_text(encoding="utf-8")
    files_section = iss.split("[Files]", 1)[1].split("[", 1)[0]
    for exe_name in ("7z.exe", "7zr.exe"):
        line = next(
            (ln for ln in files_section.splitlines() if exe_name in ln),
            None,
        )
        assert line is not None, f"falta {exe_name} en [Files] de dkeytag.iss"
        assert "{app}\\bin" in line, f"{exe_name} debe ir a {{app}}\\bin"
        assert "skipifsourcedoesntexist" in line, (
            f"{exe_name} debe llevar skipifsourcedoesntexist para que el "
            "build del instalador no falle si no se copió el 7z"
        )


def test_installer_packages_7z_dll() -> None:
    """Regresión v1.1.10: el instalador empaqueta 7z.dll en bin/.

    7z.exe necesita 7z.dll a su lado (los codecs viven en la DLL). En v1.1.9
    el build copiaba solo 7z.exe y el .iss tampoco incluía la DLL: en Windows
    el exe buscó la DLL en el registro, encontró un resto roto de 7-Zip 32 bits
    ("Codec Load Error: %1 no es una aplicación Win32 válida") y el .7z de
    Grymheart falló con "Cannot open the file as archive".
    """
    root = Path(__file__).resolve().parent.parent
    iss = (root / "installer" / "dkeytag.iss").read_text(encoding="utf-8")
    files_section = iss.split("[Files]", 1)[1].split("[", 1)[0]
    line = next(
        (ln for ln in files_section.splitlines() if "7z.dll" in ln),
        None,
    )
    assert line is not None, "falta 7z.dll en [Files] de dkeytag.iss"
    assert "{app}\\bin" in line, "7z.dll debe ir a {app}\\bin"
    assert "skipifsourcedoesntexist" in line, (
        "7z.dll debe llevar skipifsourcedoesntexist para que el "
        "build del instalador no falle si no se copió la DLL"
    )



def test_strip_feat_from_artist() -> None:
    """v1.1.3: el feat. se corta del artista; el título no se toca."""
    from dkeytag.core.formatting import format_artist_name, strip_feat_from_artist

    assert strip_feat_from_artist("Broken Veins feat. Guest") == "Broken Veins"
    assert strip_feat_from_artist("Broken Veins (feat. Guest)") == "Broken Veins"
    assert strip_feat_from_artist("Broken Veins [Feat. Guest]") == "Broken Veins"
    assert strip_feat_from_artist("Broken Veins ft. Guest") == "Broken Veins"
    assert strip_feat_from_artist("Broken Veins featuring Guest") == "Broken Veins"
    assert strip_feat_from_artist("Broken Veins") == "Broken Veins"
    assert format_artist_name("Broken Veins feat. Guest") == "Broken Veins"
    # El título conserva el feat. entre corchetes (regla aparte, sin tocar).
    assert format_tag_title("the last day (feat. guest)") == "The Last Day [Feat. Guest]"


def test_write_mp3_strips_extra_frames_and_feat(tmp_path: Path) -> None:
    """v1.1.3: al guardar solo quedan TIT2/TPE1/TPE2/TALB/TDRC/TRCK/TCON/APIC.
    El año se escribe como TYER y Mutagen lo guarda como TDRC en v2.3."""
    from mutagen.id3 import COMM, TCOM, TCOP, TENC, TEXT, TKEY, TPE3, TPE4, TPUB, TXXX, USLT
    from mutagen.id3 import TBPM, TCMP, TMED

    from dkeytag.core.tagger_engine import read_audio_metadata

    src = tmp_path / "03 The Last Day.mp3"
    _make_dummy_mp3(src)
    dirty = ID3()
    dirty.add(TCOM(encoding=3, text="Alguien"))
    dirty.add(TPE3(encoding=3, text="Director"))
    dirty.add(TPE4(encoding=3, text="Remezclador"))
    dirty.add(TPUB(encoding=3, text="Editorial"))
    dirty.add(TCOP(encoding=3, text="2026 Alguien"))
    dirty.add(TBPM(encoding=3, text="140"))
    dirty.add(TENC(encoding=3, text="Lame"))
    dirty.add(TEXT(encoding=3, text="Letrista"))
    dirty.add(TKEY(encoding=3, text="Am"))
    dirty.add(TCMP(encoding=3, text="1"))
    dirty.add(TMED(encoding=3, text="CD"))
    dirty.add(TXXX(encoding=3, desc="discnumber", text="1"))
    dirty.add(COMM(encoding=3, lang="eng", desc="", text="comentario"))
    dirty.add(USLT(encoding=3, lang="eng", desc="", text="letra"))
    dirty.save(src, v2_version=3, v1=0)

    write_mp3_id3v23(
        src,
        title="The Last Day [Feat. Guest]",
        artist="Broken Veins feat. Guest",
        album_artist="Broken Veins feat. Guest",
        album="Desolate Soul",
        year="2026",
        genre="Black Metal",
        track_str="3/11",
        cover_png_bytes=_make_dummy_png_bytes(),
        embed_cover=True,
    )
    tags = ID3(src)
    kept = {k.split(":", 1)[0] for k in tags.keys()}
    assert kept == {"TIT2", "TPE1", "TPE2", "TALB", "TDRC", "TRCK", "TCON", "APIC"}
    assert tags["TPE1"].text == ["Broken Veins"]
    assert tags["TPE2"].text == ["Broken Veins"]
    assert tags["TIT2"].text == ["The Last Day [Feat. Guest]"]
    assert tags["TRCK"].text == ["3/11"]
    # Al releer, el artista ya viene limpio.
    meta = read_audio_metadata(src)
    assert meta["artist"] == "Broken Veins"
    assert meta["album_artist"] == "Broken Veins"


def test_write_mp3_without_cover_removes_old_apic(tmp_path: Path) -> None:
    """v1.1.3: sin portada a incrustar, una APIC vieja tampoco sobrevive."""
    from mutagen.id3 import APIC

    src = tmp_path / "01 Prueba.mp3"
    _make_dummy_mp3(src)
    dirty = ID3()
    dirty.add(APIC(encoding=0, mime="image/png", type=3, desc="Cover", data=_make_dummy_png_bytes()))
    dirty.save(src, v2_version=3, v1=0)
    write_mp3_id3v23(
        src,
        title="Prueba",
        artist="Egata",
        album_artist="Egata",
        album="Nightwail",
        year="2026",
        genre="Black Metal",
        track_str="1/1",
        cover_png_bytes=b"",
        embed_cover=False,
    )
    tags = ID3(src)
    assert "APIC" not in {k.split(":", 1)[0] for k in tags.keys()}



def test_cover_search_starts_after_limit_dialog(tmp_path: Path, monkeypatch) -> None:
    """v1.1.4: con >20 discos la búsqueda de portada arranca DESPUÉS del diálogo de límite."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    order: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "warning",
        staticmethod(lambda *a, **k: order.append("limit_dialog") or 0),
    )
    monkeypatch.setattr(
        MainWindow, "_start_auto_cover_search",
        lambda self, jobs: order.append("cover_search"),
    )
    parent = tmp_path / "lote"
    for i in range(1, 22):
        _make_dummy_mp3(parent / f"Álbum {i:02d}" / "01 Pista.mp3")
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    win.ingest_paths([parent])
    assert len(win.albums) == 20
    assert "no cargado(s)" in win.status_pill.text()
    assert order == ["limit_dialog", "cover_search"]
    win.close()


def test_auto_cover_found_skips_sync_while_modal(tmp_path: Path, monkeypatch) -> None:
    """v1.1.4: una portada que llega con un modal abierto guarda el dato pero no reconstruye las vistas."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from dkeytag.models import CoverCandidate
    from dkeytag.ui.cover_search_worker import CoverAutoSearchWorker
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        QMessageBox, "warning",
        staticmethod(lambda *a, **k: 0),
    )
    parent = tmp_path / "lote"
    _make_dummy_mp3(parent / "Álbum 01" / "01 Pista.mp3")
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    win.settings.auto_cover_search = False
    win.ingest_paths([parent])
    alb = win.albums[0]
    alb.cover_bytes = _make_dummy_png_bytes()
    sync_calls: list[str] = []
    monkeypatch.setattr(win, "_sync_views", lambda: sync_calls.append("sync"))
    # Con un modal abierto: se guarda la portada, no se reconstruye.
    monkeypatch.setattr(
        QApplication, "activeModalWidget", staticmethod(lambda: object())
    )
    expected = CoverAutoSearchWorker.signature_for(alb.cover_bytes)
    cand = CoverCandidate(
        provider="Bandcamp", title="x", url="http://x",
        width=1200, height=1200, image_bytes=_make_dummy_png_bytes((10, 20, 30)),
    )
    win._on_auto_cover_found(alb.id, cand, expected)
    assert alb.cover_bytes == cand.image_bytes
    assert sync_calls == []
    # Sin modal: sí se reconstruye.
    monkeypatch.setattr(
        QApplication, "activeModalWidget", staticmethod(lambda: None)
    )
    expected2 = CoverAutoSearchWorker.signature_for(alb.cover_bytes)
    cand2 = CoverCandidate(
        provider="Discogs", title="x", url="http://x",
        width=1400, height=1400, image_bytes=_make_dummy_png_bytes((40, 50, 60)),
    )
    win._on_auto_cover_found(alb.id, cand2, expected2)
    assert sync_calls == ["sync"]
    win.close()


def test_auto_cover_finished_uses_delete_later(tmp_path: Path, monkeypatch) -> None:
    """v1.1.4: al terminar, el hilo de portada se borra con deleteLater(), no al instante."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from dkeytag.ui.cover_search_worker import CoverAutoSearchWorker
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    worker = CoverAutoSearchWorker(
        album_id="a1", artist="X", album="Y",
        local_width=0, local_height=0, local_signature="",
    )
    win._cover_workers["a1"] = worker
    deleted: list[str] = []
    monkeypatch.setattr(worker, "deleteLater", lambda: deleted.append("later"))
    win._on_auto_cover_finished("a1")
    assert "a1" not in win._cover_workers
    assert deleted == ["later"]
    win.close()


def test_crash_logging_installs_error_log(tmp_path: Path, monkeypatch) -> None:
    """v1.1.4: al arrancar, el registro de errores deja dkeytag-error.log en DKeyTag-Data."""
    from dkeytag.main import _install_crash_logging

    monkeypatch.setattr("dkeytag.main.get_data_dir", lambda: tmp_path / "DKeyTag-Data")
    (tmp_path / "DKeyTag-Data").mkdir(parents=True, exist_ok=True)
    log_path = _install_crash_logging()
    assert log_path is not None
    assert log_path.name == "dkeytag-error.log"
    assert log_path.exists()



def test_infer_root_genre_folk_pagan_to_metal() -> None:
    """v1.1.5: Neofolk, Folk, Pagan y parientes van a la carpeta Metal directo."""
    from dkeytag.core.formatting import infer_root_genre

    cases = {
        "Neofolk": "Metal",
        "Neofolk/Dark Folk": "Metal",
        "Pagan": "Metal",
        "Folk": "Metal",
        "Dark Folk": "Metal",
        "Apocalyptic Folk": "Metal",
        "Pagan Folk": "Metal",
        "Folk Metal": "Metal",
        "Pagan Metal": "Metal",
        "Death Metal": "Metal",
        "Black Metal": "Metal",
        "EBM": "Dark Electro",
        "Dark Electro": "Dark Electro",
        "Darkwave": "Dark Electro",
        "": None,
    }
    for genre, expected in cases.items():
        assert infer_root_genre(genre) == expected, genre
    # "Folktronica" NO es folk: la coincidencia es por palabra completa.
    assert infer_root_genre("Folktronica") is None
    assert infer_root_genre("Neofolk/Folktronica") == "Metal"


def test_scanner_returns_track_files(tmp_path: Path) -> None:
    """v1.1.5: el escáner de Colección devuelve las rutas de las pistas, ordenadas."""
    from dkeytag.core.collection_scanner import scan_music_collection

    album_dir = tmp_path / "Música" / "Metal" / "Ataraxia" / "Centaurea"
    p1 = album_dir / "01 The Source.mp3"
    p2 = album_dir / "02 Aetas Aurea.mp3"
    _make_dummy_mp3(p1)
    _make_dummy_mp3(p2)
    stats = scan_music_collection(tmp_path / "Música", ["Metal", "Dark Electro"])
    assert stats.total_albums == 1
    assert stats.total_tracks == 2
    entry = stats.entries[0]
    assert entry.track_files == [p1, p2]
    assert entry.track_count == 2


def test_clear_batch_asks_and_resets(tmp_path: Path, monkeypatch) -> None:
    """v1.1.5: 'Limpiar / Nuevo lote' pregunta, descarta el lote y deja sesión nueva sin tocar originales."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    src = tmp_path / "origen" / "Álbum 01" / "01 Pista.mp3"
    _make_dummy_mp3(src)
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    win.settings.auto_cover_search = False
    win.ingest_paths([tmp_path / "origen"])
    assert len(win.albums) == 1
    old_session = win.workspace.session_dir
    assert old_session.exists()
    monkeypatch.setattr(
        "dkeytag.ui.main_window._ask_yes_no", lambda *a, **k: True
    )
    win._clear_batch()
    assert win.albums == []
    assert win.active_album is None
    assert win.status_pill.text() == "Listo (lote limpio)"
    assert win.save_batch_btn.text() == "Guardar lote completo (0 discos)"
    assert not win.save_batch_btn.isEnabled()
    # La sesión vieja se borró y hay una nueva; FilesView/ToolsView apuntan a ella.
    assert not old_session.exists()
    assert win.workspace.session_dir != old_session
    assert win.files_view.workspace is win.workspace
    assert win.tools_view.workspace is win.workspace
    # El original sigue intacto y en Música no se creó nada.
    assert src.exists()
    assert not (tmp_path / "Música").exists()
    win.close()


def test_clear_batch_cancel_keeps_batch(tmp_path: Path, monkeypatch) -> None:
    """v1.1.5: si se dice que no en 'Limpiar lote', el lote cargado se queda."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    _make_dummy_mp3(tmp_path / "origen" / "Álbum 01" / "01 Pista.mp3")
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    win.settings.auto_cover_search = False
    win.ingest_paths([tmp_path / "origen"])
    assert len(win.albums) == 1
    monkeypatch.setattr(
        "dkeytag.ui.main_window._ask_yes_no", lambda *a, **k: False
    )
    win._clear_batch()
    assert len(win.albums) == 1
    assert win.active_album is not None
    win.close()


def test_clear_batch_empty_only_resets_views(tmp_path: Path) -> None:
    """v1.1.5: con el lote vacío, 'Limpiar' solo resetea vistas (ni sesión nueva ni tocar el reproductor)."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from dkeytag.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    assert win.albums == []
    old_session = win.workspace.session_dir
    win._clear_batch()
    assert win.albums == []
    assert win.active_album is None
    assert win.status_pill.text() == "Listo (lote limpio)"
    assert win.workspace.session_dir == old_session
    assert old_session.exists()
    win.close()


def test_collection_player_loads_queue_and_stops(tmp_path: Path) -> None:
    """v1.1.5: la cola del reproductor se carga desde un disco y stop no rompe nada."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from dkeytag.core.collection_scanner import CollectionAlbumEntry
    from dkeytag.ui.views.collection_view import CollectionView

    app = QApplication.instance() or QApplication([])
    p1 = tmp_path / "01 The Source.mp3"
    p2 = tmp_path / "02 Aetas Aurea.mp3"
    _make_dummy_mp3(p1)
    _make_dummy_mp3(p2)
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    view = CollectionView(settings)
    entry = CollectionAlbumEntry(
        root_genre="Metal", artist="Ataraxia", album="Centaurea", year="2024",
        genre="Neofolk", track_count=2, album_dir=tmp_path,
        cover_path=None, track_titles=["01 The Source", "02 Aetas Aurea"],
        track_files=[p1, p2],
    )
    view._load_queue(entry)
    assert view._queue == [p1, p2]
    assert view.track_list.count() == 2
    # v1.1.6 (Luna): los títulos llegan YA numerados, como del escáner;
    # sin el arreglo, la pista 2 se vería "02 02 Aetas Aurea".
    assert view.track_list.item(0).text() == "01 The Source"
    assert view.track_list.item(1).text() == "02 Aetas Aurea"
    assert CollectionView._clean_display_title("02 Aetas Aurea") == "Aetas Aurea"
    assert CollectionView._clean_display_title("The Source") == "The Source"
    assert "Centaurea" in view.now_playing_lbl.text()
    if view._player is not None:
        from PyQt6.QtMultimedia import QMediaPlayer
        assert view._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState
    view.stop_player()  # no debe fallar con o sin QtMultimedia
    view._load_queue(entry, autoplay=False)
    assert view._queue == [p1, p2]



def test_ask_yes_no_buttons_spanish(tmp_path: Path, monkeypatch) -> None:
    """v1.1.6: el diálogo Sí/No tiene botones en español y respeta la elección."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget
    from dkeytag.ui.main_window import _ask_yes_no

    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    captured: dict = {}

    def _fake_exec_yes(self) -> int:
        captured["box"] = self
        for btn in self.buttons():
            if btn.text() == "Sí":
                btn.click()
        return 1

    monkeypatch.setattr(QMessageBox, "exec", _fake_exec_yes)
    assert _ask_yes_no(parent, "Limpiar lote", "¿Limpiar lote?") is True
    box = captured["box"]
    assert [b.text() for b in box.buttons()] == ["Sí", "No"]
    assert box.defaultButton() is not None
    assert box.defaultButton().text() == "No"

    def _fake_exec_no(self) -> int:
        for btn in self.buttons():
            if btn.text() == "No":
                btn.click()
        return 1

    monkeypatch.setattr(QMessageBox, "exec", _fake_exec_no)
    assert _ask_yes_no(parent, "Limpiar lote", "¿Limpiar lote?") is False
    parent.close()


def test_card_buttons_stacked_vertically(tmp_path: Path) -> None:
    """v1.1.6: en las tarjetas, «▶ Reproducir» y «Editar copia» van apilados en vertical."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication, QVBoxLayout
    from dkeytag.config import AppSettings
    from dkeytag.core.collection_scanner import CollectionAlbumEntry
    from dkeytag.ui.views.collection_view import CollectionView

    app = QApplication.instance() or QApplication([])
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    view = CollectionView(settings)
    entry = CollectionAlbumEntry(
        root_genre="Metal", artist="Ataraxia", album="Centaurea", year="2024",
        genre="Neofolk", track_count=2, album_dir=tmp_path,
        cover_path=None, track_titles=["The Source", "Aetas Aurea"],
        track_files=[],
    )
    view._entries = [entry]
    view._filtered = [entry]
    view._render_cards()
    card = view.cards_grid.itemAt(0).widget()
    assert card is not None
    found: list[list[str]] = []
    for i in range(card.layout().count()):
        lay = card.layout().itemAt(i).layout()
        if isinstance(lay, QVBoxLayout):
            texts = [
                lay.itemAt(j).widget().text()
                for j in range(lay.count())
                if lay.itemAt(j).widget() is not None
            ]
            if "▶ Reproducir" in texts:
                found.append(texts)
    assert found == [["▶ Reproducir", "Editar copia"]]


def test_yes_no_dialogs_use_spanish_buttons() -> None:
    """v1.1.6: ningún diálogo Sí/No de la ventana principal usa botones estándar en inglés."""
    import inspect
    from pathlib import Path as _Path

    import dkeytag.ui.main_window as mw

    src = _Path(mw.__file__).read_text(encoding="utf-8")
    assert "QMessageBox.question(" not in src  # el docstring lo nombra, la llamada no existe
    assert "StandardButton.Yes" not in src
    assert "StandardButton.No" not in src
    assert 'addButton("Sí"' in src
    assert 'addButton("No"' in src
    assert "_ask_yes_no" in inspect.getsource(mw.MainWindow._clear_batch)
    assert "_ask_yes_no" in inspect.getsource(mw.MainWindow._open_confirm_save_batch)



def test_strip_live_album_bracket() -> None:
    """v1.1.7: en discos en vivo, del título sale solo el corchete con el nombre del álbum."""
    from dkeytag.core.formatting import format_tag_title, strip_live_album_bracket

    album = "Live At The Symphonic Synergy"
    assert (
        strip_live_album_bracket("The Essence Of Silence [Live At The Symphonic Synergy]", album)
        == "The Essence Of Silence"
    )
    assert (
        strip_live_album_bracket(
            "The Fifth Guardian [Live At The Symphonic Synergy] [Instrumental]", album
        )
        == "The Fifth Guardian [Instrumental]"
    )
    # El corchete [Live] genérico se conserva: en un disco normal, el vivo sí aporta.
    assert strip_live_album_bracket("Song [Live]", album) == "Song [Live]"
    assert strip_live_album_bracket("Song [Live At Wembley]", album) == "Song [Live At Wembley]"
    # Con otro álbum, el corchete no se toca.
    assert (
        strip_live_album_bracket("The Essence Of Silence [Live At The Symphonic Synergy]", "Other Album")
        == "The Essence Of Silence [Live At The Symphonic Synergy]"
    )
    # Sin álbum no se quita nada; comparación sin mayúsculas y tolerando puntuación.
    assert (
        strip_live_album_bracket("Song [Live At The Symphonic Synergy]", "")
        == "Song [Live At The Symphonic Synergy]"
    )
    assert strip_live_album_bracket("Song [live at the symphonic synergy]", album) == "Song"
    assert strip_live_album_bracket("Song [Live At The Symphonic Synergy!]", album) == "Song"
    # Un álbum que no es en vivo no pierde su corchete aunque coincida con el nombre.
    assert strip_live_album_bracket("Infected [2.0]", "2.0") == "Infected [2.0]"
    assert strip_live_album_bracket("Song [Alive]", "Alive") == "Song [Alive]"
    # format_tag_title aplica la regla cuando recibe el álbum; sin álbum, queda como antes.
    assert (
        format_tag_title("The Essence Of Silence [Live At The Symphonic Synergy]", album=album)
        == "The Essence Of Silence"
    )
    assert (
        format_tag_title("The Essence Of Silence [Live At The Symphonic Synergy]")
        == "The Essence Of Silence [Live At The Symphonic Synergy]"
    )


def test_clear_batch_does_not_stop_player(tmp_path: Path, monkeypatch) -> None:
    """v1.1.7: limpiar el lote ya no para el reproductor (suena Música guardada)."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from dkeytag.ui.main_window import MainWindow
    from dkeytag.ui.views import collection_view as cv

    app = QApplication.instance() or QApplication([])
    _make_dummy_mp3(tmp_path / "origen" / "Álbum 01" / "01 Pista.mp3")
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    win = MainWindow(settings=settings)
    win.settings.auto_cover_search = False
    win.ingest_paths([tmp_path / "origen"])
    assert len(win.albums) == 1
    calls: list = []
    monkeypatch.setattr(cv.CollectionView, "stop_player", lambda self: calls.append(True))
    monkeypatch.setattr("dkeytag.ui.main_window._ask_yes_no", lambda *a, **k: True)
    win._clear_batch()
    assert win.albums == []
    assert win.status_pill.text() == "Listo (lote limpio)"
    assert calls == []
    win.close()


def test_player_stop_button_resets_position(tmp_path: Path) -> None:
    """v1.1.8: la botonera tiene Stop (4 botones compactos, iconos SVG) y Stop vuelve al inicio sin borrar la cola."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from dkeytag.config import AppSettings
    from dkeytag.core.collection_scanner import CollectionAlbumEntry
    from dkeytag.ui.views.collection_view import CollectionView

    app = QApplication.instance() or QApplication([])
    p1 = tmp_path / "01 The Source.mp3"
    p2 = tmp_path / "02 Aetas Aurea.mp3"
    _make_dummy_mp3(p1)
    _make_dummy_mp3(p2)
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    view = CollectionView(settings)
    entry = CollectionAlbumEntry(
        root_genre="Metal", artist="Ataraxia", album="Centaurea", year="2024",
        genre="Neofolk", track_count=2, album_dir=tmp_path,
        cover_path=None, track_titles=["01 The Source", "02 Aetas Aurea"],
        track_files=[p1, p2],
    )
    assert view.btn_stop is not None
    assert view.btn_stop.text() == ""
    assert not view.btn_stop.icon().isNull()
    assert view.btn_stop.property("icon_name") == "stop_filled"
    assert view.btn_stop.toolTip() == "Detener"
    assert view.btn_play.objectName() == "PrimaryButton"
    # Los 4 botones son compactos y del mismo alto.
    for btn in (view.btn_prev, view.btn_play, view.btn_stop, view.btn_next):
        assert (btn.minimumWidth(), btn.minimumHeight()) == (34, 30)
        assert (btn.maximumWidth(), btn.maximumHeight()) == (34, 30)
    view._load_queue(entry)
    assert view._queue == [p1, p2]
    view._stop_playback()
    assert view._queue == [p1, p2]  # la cola se conserva
    assert view._queue_index == 0
    assert view.btn_play.text() == ""
    assert view.btn_play.property("icon_name") == "play_filled"
    assert view.seek_slider.value() == 0
    assert view.time_lbl.text().startswith("0:00")


def test_player_buttons_use_svg_icons_and_toggle(tmp_path: Path) -> None:
    """v1.1.8: la botonera usa iconos SVG (sin texto emoji) y play/pausa cambia el icono."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtMultimedia import QMediaPlayer
    from PyQt6.QtWidgets import QApplication

    from dkeytag.config import AppSettings
    from dkeytag.ui.views.collection_view import CollectionView

    app = QApplication.instance() or QApplication([])
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    view = CollectionView(settings)
    expected = {
        view.btn_prev: "prev_filled",
        view.btn_play: "play_filled",
        view.btn_stop: "stop_filled",
        view.btn_next: "next_filled",
    }
    for btn, icon_name in expected.items():
        assert btn.text() == ""
        assert not btn.icon().isNull()
        assert btn.property("icon_name") == icon_name
        assert (btn.minimumWidth(), btn.minimumHeight()) == (34, 30)
    view._on_playback_state_changed(QMediaPlayer.PlaybackState.PlayingState)
    assert view.btn_play.property("icon_name") == "pause_filled"
    assert view.btn_play.text() == ""
    view._on_playback_state_changed(QMediaPlayer.PlaybackState.PausedState)
    assert view.btn_play.property("icon_name") == "play_filled"
    view._on_player_error(QMediaPlayer.Error.NoError, "prueba")
    assert view.btn_play.property("icon_name") == "play_filled"
    assert view.btn_play.text() == ""


def test_svg_filled_player_icons_render() -> None:
    """v1.1.8: los 5 iconos rellenos del reproductor se renderizan (no nulos)."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication

    from dkeytag.ui.icons import svg_icon_filled

    app = QApplication.instance() or QApplication([])
    for name in ("play_filled", "pause_filled", "stop_filled", "prev_filled", "next_filled"):
        icon = svg_icon_filled(name)
        assert not icon.isNull()
        assert not icon.pixmap(18, 18).isNull()


def test_live_album_bracket_stripped_on_ingest(tmp_path: Path) -> None:
    """v1.1.7: al cargar un disco en vivo, los títulos ya llegan sin el corchete del álbum."""
    from dkeytag.core.workspace import WorkspaceManager

    ws = WorkspaceManager()
    settings = AppSettings(destination_root=str(tmp_path / "Música"))
    src_dir = tmp_path / "Descargas" / "Epica - Live At The Symphonic Synergy"
    src_dir.mkdir(parents=True)
    live_tracks = [
        ("01 The Essence Of Silence [Live At The Symphonic Synergy].mp3",
         "The Essence Of Silence [Live At The Symphonic Synergy]"),
        ("02 The Fifth Guardian [Live At The Symphonic Synergy] [Instrumental].mp3",
         "The Fifth Guardian [Live At The Symphonic Synergy] [Instrumental]"),
    ]
    for fname, title in live_tracks:
        p = src_dir / fname
        _make_dummy_mp3(p)
        write_mp3_id3v23(
            p, title=title, artist="Epica", album_artist="Epica",
            album="Live At The Symphonic Synergy", year="2026",
            genre="Symphonic Metal", track_str="1/2",
        )
    jobs, _ = ws.ingest_paths([src_dir], settings)
    assert len(jobs) == 1
    assert jobs[0].album == "Live At The Symphonic Synergy"
    assert jobs[0].tracks[0].formatted_title == "The Essence Of Silence"
    assert jobs[0].tracks[1].formatted_title == "The Fifth Guardian [Instrumental]"
    ws.cleanup_session()


def test_qss_labels_transparent_and_section_card() -> None:
    """v1.1.7: el QSS global deja los QLabel sin fondo (adiós cajas negras) y define SectionCard."""
    from dkeytag.ui.theme import DKEYTAG_QSS

    assert "QLabel {\n    background-color: transparent;\n}" in DKEYTAG_QSS
    # Las reglas con nombre (badges, títulos) siguen con su fondo propio.
    assert "QLabel#BadgeViolet" in DKEYTAG_QSS
    assert "QLabel#SectionTitle" in DKEYTAG_QSS
    assert "QFrame#SectionCard" in DKEYTAG_QSS
    assert "border-left-color: #807397" in DKEYTAG_QSS
    # Las demás tarjetas siguen con #Card.
    assert "QFrame#Card" in DKEYTAG_QSS


def test_section_cards_use_violet_accent() -> None:
    """v1.1.7: las tarjetas de sección de Ajustes y Herramientas llevan acento violeta."""
    from pathlib import Path as _Path

    import dkeytag.ui.views.settings_view as sv
    import dkeytag.ui.views.tools_view as tv

    settings_src = _Path(sv.__file__).read_text(encoding="utf-8")
    tools_src = _Path(tv.__file__).read_text(encoding="utf-8")
    assert 'card.setObjectName("SectionCard")' in settings_src
    assert 'card.setObjectName("SectionCard")' in tools_src
    assert 'svg_icon(icon_name, "#807397", 20)' in settings_src
    assert 'svg_icon(icon_name, "#807397", 22)' in tools_src
