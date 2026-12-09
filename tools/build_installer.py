"""Compilador del instalador DKeyTag-Setup-v1.1.10.exe para Windows x64.

Pasos: 1) compila el portable con tools/build_exe.py.
       2) compila installer/dkeytag.iss con Inno Setup 6 (ISCC.exe).
Si Inno Setup no está instalado, dice cómo instalarlo y se detiene
SIN fingir que el instalador existe.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
PORTABLE_DIR = DIST_DIR / "DKeyTag-Portable"
ISS_FILE = ROOT_DIR / "installer" / "dkeytag.iss"
SETUP_EXE = DIST_DIR / "DKeyTag-Setup-1.1.10.exe"


def find_iscc() -> Path | None:
    """Busca el compilador de Inno Setup 6 (ISCC.exe)."""
    which_iscc = shutil.which("ISCC")
    if which_iscc:
        return Path(which_iscc)
    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            cand = Path(base) / "Inno Setup 6" / "ISCC.exe"
            if cand.exists():
                return cand
    return None


def main() -> int:
    print("Paso 1/2: compilando el portable...")
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "tools" / "build_exe.py")],
        cwd=str(ROOT_DIR),
    )
    if proc.returncode != 0:
        print("ERROR: falló el portable, no se compila el instalador.")
        return proc.returncode

    if not (PORTABLE_DIR / "DKeyTag.exe").exists():
        print("ERROR: no se generó dist/DKeyTag-Portable/DKeyTag.exe")
        return 1
    if not ISS_FILE.exists():
        print(f"ERROR: falta {ISS_FILE}")
        return 1

    print("Paso 2/2: compilando el instalador con Inno Setup 6...")
    iscc = find_iscc()
    if iscc is None:
        print("ERROR: Inno Setup 6 (ISCC.exe) no está instalado.")
        print("Instálalo desde https://jrsoftware.org/isdl.php")
        print("y vuelve a correr: python tools/build_installer.py")
        return 2

    proc = subprocess.run([str(iscc), str(ISS_FILE)], cwd=str(ROOT_DIR))
    if proc.returncode != 0:
        return proc.returncode
    if not SETUP_EXE.exists():
        print("ERROR: ISCC terminó sin generar el instalador.")
        return 1
    print("Instalador listo en:", SETUP_EXE)
    print("Portable intacto en:", PORTABLE_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
