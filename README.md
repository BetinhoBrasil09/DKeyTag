# DKeyTag — «Cada detalle en su lugar.»

Aplicación de escritorio para Windows que organiza, convierte, etiqueta
(ID3v2.3) y renombra discos MP3 de Metal y Dark Electro, con las reglas
exactas de Betinho Brasil.

**Versión:** 1.1.4 — PyQt6 + Mutagen, motor propio (sin Picard).

## Reglas (cerradas)

- Estructura: `Música / Metal o Dark Electro / Banda / Álbum / 01 Título.mp3`
  + portada `<Álbum>.png` (siempre .PNG).
- Title Case, pista a 2 dígitos, sin guion entre número y título,
  paréntesis `()` → corchetes `[]`.
- En el archivo `?` → `¿` y `:` → ` - `; en el tag van los signos reales.
- Discos dobles: discnumber (TPOS) vacío, tag de pista consecutivo,
  carpetas separadas `CD 1` / `CD 2` por defecto.
- Siempre se trabaja sobre una copia; nunca se guarda sin confirmación.
- Convertidor FFmpeg a MP3 320 kbps 44.1 kHz ID3v2.3; .zip nativo y .rar
  con 7-Zip/WinRAR/UnRAR; portadas con Bandcamp primero.
- Rippear CD con fre:ac (FLAC master → MP3 320 o FLAC).

## Compilar en Windows

```bat
python tools/build_installer.py
```

Genera el portable en `dist\DKeyTag-Portable\` y el instalador en
`dist\DKeyTag-Setup-1.1.4.exe` (necesita Inno Setup 6 instalado).
También se compila solo en GitHub Actions al hacer push a `main`.

## Autoría

Betinho Brasil — DKeyTag v1.1.4.
