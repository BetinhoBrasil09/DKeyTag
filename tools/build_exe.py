"""Compilador portable de DKeyTag.exe v1.1.10 para Windows x64."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
PORTABLE_DIR = DIST_DIR / "DKeyTag-Portable"

LEEME_PORTABLE = """================================================================================
DKeyTag v1.1.10 — Edición Portable para Windows x64
"Cada detalle en su lugar."
================================================================================

1. QUÉ INCLUYE ESTA CARPETA
   - DKeyTag.exe         : Aplicación principal de escritorio (arranque limpio).
   - bin/ffmpeg.exe      : Motor FFmpeg incluido para convertir FLAC/WAV/M4A/OGG
                           a MP3 320 kbps 44.1 kHz ID3v2.3 sin salir de DKeyTag.
   - bin/7z.exe o 7zr.exe : Descompresor 7-Zip incluido (si estaba disponible al
                           compilar) para abrir .7z y .rar sin instalar nada.
   - bin/7z.dll          : Codecs de 7-Zip: 7z.exe la necesita a su lado;
                           sin ella no abre .7z en Windows.
   - DKeyTag-Data/       : Se crea automáticamente junto a DKeyTag.exe al abrir
                           para guardar tus ajustes y las copias de trabajo.
                           Mueve siempre la carpeta completa si cambias de PC.

2. SEGURIDAD SIEMPRE ACTIVA
   - Trabajando sobre una copia: al arrastrar archivos, carpetas o comprimidos
     (.zip, .rar, .7z, .tar…),
     DKeyTag copia tus pistas a DKeyTag-Data/trabajo/ y jamás modifica tus
     archivos originales en Descargas.
   - Nunca guarda sin tu confirmación explícita en "Revisar antes de guardar".

3. ESTRUCTURA DE COLECCIÓN Y REGLAS
   - Destino: Música / <Metal | Dark Electro> / <Banda> / <Álbum> /
   - Pistas: 01 <Título>.mp3 (2 dígitos, sin guion, Title Case, [] en lugar de ()).
   - Archivo vs Tag: '?' y ':' se conservan en el tag ID3v2.3; en Windows el
     archivo usa '¿' y ' - '.
   - Portada: incrustada en cada MP3 + archivo <Álbum>.png (siempre .PNG).
   - Portada por default: al cargar se busca en línea (Bandcamp primero);
     si la del .rar tiene mejor resolución, se queda esa. La fuente y la
     resolución se ven en Etiquetas.
   - Lote: máximo 20 discos a la vez; si cargas más, DKeyTag te avisa y los
     demás van en otro lote.
   - Discos múltiples: discnumber (TPOS) vacío; tag de pista consecutivo en todo
     el álbum; por defecto carpetas separadas CD 1 / CD 2.

4. SOPORTE DE ARCHIVOS COMPRIMIDOS
   - Archivos .zip y .tar (.tar.gz, .tgz, .tar.bz2, .tar.xz) funcionan de forma
     nativa sin dependencias externas.
   - Archivos .rar y .7z utilizan 7-Zip (7z.exe/7zr.exe en bin/ si se incluyó),
     WinRAR/UnRAR o el tar.exe de Windows. UnRAR solo abre .rar, no .7z.

5. INSTALADOR
   También existe DKeyTag-Setup-1.1.10.exe: instala DKeyTag en tu
   carpeta de usuario sin permisos de administrador y crea el
   acceso directo en el menú Inicio (y en el escritorio si lo
   eliges). El portable de esta carpeta sigue funcionando igual.
================================================================================
"""


def main() -> int:
    pyinstaller_exe = Path(sys.executable).parent / "pyinstaller.exe"
    if not pyinstaller_exe.exists():
        cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(ROOT_DIR / "dkeytag.spec")]
    else:
        cmd = [str(pyinstaller_exe), "--noconfirm", "--clean", str(ROOT_DIR / "dkeytag.spec")]

    print("Ejecutando PyInstaller:", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if proc.returncode != 0:
        return proc.returncode

    built_exe = DIST_DIR / "DKeyTag.exe"
    if not built_exe.exists():
        print("ERROR: No se generó dist/DKeyTag.exe")
        return 1

    if PORTABLE_DIR.exists():
        shutil.rmtree(PORTABLE_DIR)
    PORTABLE_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built_exe, PORTABLE_DIR / "DKeyTag.exe")

    # Copiar ffmpeg.exe si está disponible para hacer el portable autosuficiente
    sys.path.insert(0, str(ROOT_DIR))
    from dkeytag.core.audio_converter import find_ffmpeg
    from dkeytag.core.archive_extractor import find_archive_extractor

    ffmpeg_src = find_ffmpeg()
    if ffmpeg_src and ffmpeg_src.exists():
        bin_dir = PORTABLE_DIR / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ffmpeg_src, bin_dir / "ffmpeg.exe")
        print("FFmpeg copiado a:", bin_dir / "ffmpeg.exe")

    # Copiar 7z.exe/7zr.exe si está disponible: con él en bin/, el portable
    # abre .7z y .rar sin instalar 7-Zip en Windows (UnRAR no se copia: solo
    # abre .rar y su licencia no es la de 7-Zip).
    archive_info = find_archive_extractor()
    if archive_info and archive_info[0] in ("7z", "7zr"):
        seven_zip_src = archive_info[1]
        if seven_zip_src.exists():
            bin_dir = PORTABLE_DIR / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(seven_zip_src, bin_dir / seven_zip_src.name)
            print("Descompresor copiado a:", bin_dir / seven_zip_src.name)
            # v1.1.10: 7z.exe necesita 7z.dll a su lado (los codecs viven en
            # la DLL, según el manual: "7z.exe uses 7z.dll from the 7-Zip
            # package"). Sin ella, en Windows el exe busca la DLL en el
            # registro y puede encontrar un 7-Zip roto ("Codec Load Error").
            seven_zip_dll = seven_zip_src.parent / "7z.dll"
            if seven_zip_dll.exists():
                shutil.copy2(seven_zip_dll, bin_dir / "7z.dll")
                print("7z.dll copiada a:", bin_dir / "7z.dll")
            else:
                print("ADVERTENCIA: no se encontró 7z.dll junto a",
                      seven_zip_src, "(el .7z puede fallar en Windows)")

    (PORTABLE_DIR / "LEEME-PORTABLE.txt").write_text(LEEME_PORTABLE, encoding="utf-8")
    print("Portable listo en:", PORTABLE_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
