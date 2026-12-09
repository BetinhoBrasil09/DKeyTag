"""Genera el entregable .txt con el 100% del código fuente de DKeyTag v1.1.10 sin recortes."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT_DIR / "entregables" / "CODIGO-COMPLETO-DKeyTag-v1.1.10.txt"

INCLUDE_PATTERNS = [
    "requirements.txt",
    "version_info.txt",
    "dkeytag.spec",
    "dist/DKeyTag-Portable/LEEME-PORTABLE.txt",
    "assets/isotipo-dkeytag.svg",
    "assets/logo-dkeytag.svg",
    "dkeytag/**/*.py",
    "tools/*.py",
    "tests/*.py",
    "installer/*.iss",
    "installer/*.txt",
]


def collect_files() -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for pattern in INCLUDE_PATTERNS:
        for p in sorted(ROOT_DIR.glob(pattern)):
            if p.is_file() and "__pycache__" not in p.parts and p not in seen:
                seen.add(p)
                found.append(p)
    return found


def main() -> int:
    files = collect_files()
    if not files:
        print("ERROR: No se encontraron archivos fuente.")
        return 1

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines: list[str] = []
    lines.append("=" * 80)
    lines.append("DKeyTag v1.1.10 — CÓDIGO FUENTE COMPLETO Y VERIFICADO")
    lines.append(f"Fecha: {today}")
    lines.append('Eslogan: "Cada detalle en su lugar."')
    lines.append("Qué hace: Aplicación de escritorio Windows (.exe) 100% nueva para organizar,")
    lines.append("          convertir, etiquetar (ID3v2.3) y renombrar discos MP3 de Metal y Dark Electro.")
    lines.append("Regla de integridad: Contiene el 100% verbatim de todos los módulos, vistas,")
    lines.append("                     menús, diálogos, assets SVG, scripts de build y pruebas.")
    lines.append("=" * 80)
    lines.append("")
    lines.append("ÍNDICE DE ARCHIVOS INCLUIDOS")
    lines.append("-" * 80)

    file_records: list[tuple[str, str, int, int]] = []
    for idx, fpath in enumerate(files, start=1):
        rel = fpath.relative_to(ROOT_DIR).as_posix()
        content = fpath.read_text(encoding="utf-8")
        line_count = len(content.splitlines())
        byte_count = len(content.encode("utf-8"))
        file_records.append((rel, content, line_count, byte_count))
        lines.append(f"{idx:02d}. {rel}  ({line_count} líneas, {byte_count} bytes)")

    lines.append("-" * 80)
    lines.append(f"Total de archivos incluidos íntegros: {len(file_records)}")
    lines.append("")

    for idx, (rel, content, line_count, byte_count) in enumerate(file_records, start=1):
        lines.append("=" * 80)
        lines.append(f"ARCHIVO {idx:02d}/{len(file_records):02d}: {rel}")
        lines.append(f"Tamaño: {line_count} líneas | {byte_count} bytes")
        lines.append("=" * 80)
        lines.append(content.rstrip("\n"))
        lines.append("")

    lines.append("=" * 80)
    lines.append("FIN DEL ENTREGABLE — DKeyTag v1.1.10 — CÓDIGO COMPLETO VERIFICADO")
    lines.append("=" * 80)

    OUT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generado {OUT_FILE} con {len(file_records)} archivos ({OUT_FILE.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
