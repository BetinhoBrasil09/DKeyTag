# -*- mode: python ; coding: utf-8 -*-
"""Especificación PyInstaller limpia para DKeyTag.exe v1.1.10."""

from pathlib import Path

ROOT = Path(SPECPATH)

a = Analysis(
    [str(ROOT / "dkeytag" / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "assets" / "dkeytag.ico"), "assets"),
        (str(ROOT / "assets" / "isotipo-dkeytag.png"), "assets"),
        (str(ROOT / "assets" / "logo-dkeytag.png"), "assets"),
        (str(ROOT / "assets" / "app-icon-dkeytag-512.png"), "assets"),
        (str(ROOT / "assets" / "isotipo-dkeytag.svg"), "assets"),
        (str(ROOT / "assets" / "logo-dkeytag.svg"), "assets"),
    ],
    hiddenimports=[
        "PyQt6.QtSvg",
        # v1.1.5: QtMultimedia para el reproductor de Colección. En Windows
        # hay que verificar que las DLLs Qt6Multimedia viajen en el build;
        # si faltan, el reproductor se deshabilita con aviso y la app sigue.
        "PyQt6.QtMultimedia",
        "mutagen.id3",
        "mutagen.mp3",
        "mutagen.flac",
        "mutagen.mp4",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DKeyTag",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "dkeytag.ico"),
    version=str(ROOT / "version_info.txt"),
)
