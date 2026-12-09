"""Motor de reglas exactas de formateo y renombrado de pistas de DKeyTag.

Reglas implementadas:
1. Número de pista a 2 dígitos con cero inicial: 01, 02, ... 11.
2. Sin guion entre número y título: "01 Dream Stealer", NO "01 - Dream Stealer".
3. Title Case: primera letra de cada palabra en mayúscula, respetando
   contracciones con apóstrofe (Don't Look Down), '&' (Liars & Thieves) y
   siglas/casos especiales ya en mayúscula (WIA, TV2, Re-MASTERED, V2.0).
4. Sin '_' ni '.' como separadores artificiales, conservando puntos legítimos
   ('Pt. 1', 'Feat.', '...', '2.0', 'Mind.In.A.Box'), comas, apóstrofes y
   guiones internos ('No Kings - No Masters').
5. Paréntesis () -> corchetes [].
6. Todas las aclaraciones entre corchetes []: [Instrumental], [Feat. X], etc.
7. Idioma original intacto con diacríticos, cirílico y japonés/CJK, sin
   transliterar; formato bilingüe 'Original [Inglés]'.
8. Género compuesto con '/' en el tag ('Technical/Progressive Death Metal',
   'Dark Electro/EBM'), nunca en carpetas raíz.
9. Divergencia Archivo vs Tag en Windows:
   - '?' en Tag -> '¿' en Archivo.
   - ':' en Tag -> ' - ' en Archivo.
"""

from __future__ import annotations

import re
import unicodedata

WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

# Abreviaturas con punto legítimo que jamás deben romperse al limpiar separadores
DOT_ABBREVIATIONS = (
    "Pt.",
    "Feat.",
    "Ft.",
    "St.",
    "Dr.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "Vs.",
    "No.",
    "Vol.",
    "Op.",
    "Ch.",
)

METAL_KEYWORDS = (
    "metal",
    "death",
    "black",
    "doom",
    "thrash",
    "power",
    "heavy",
    "grind",
    "sludge",
    "stoner",
    "djent",
    "metalcore",
    "deathcore",
    "folk metal",
    "viking",
    "symphonic",
    "gothic metal",
    "melodeath",
)

DARK_ELECTRO_KEYWORDS = (
    "dark electro",
    "ebm",
    "futurepop",
    "synthpop",
    "aggrotech",
    "hellektro",
    "industrial",
    "darkwave",
    "coldwave",
    "synthwave",
    "electro",
    "electronica",
    "ambient",
    "cyber",
    "gothic",
    "ritual",
    "witch house",
)

# v1.1.5: géneros folk/pagan van a la carpeta Metal por decisión de Betinho
# (2026-12-08). Antes "Neofolk/Dark Folk" quedaba "Sin confirmar" por diseño
# (caso Xasthur); ahora la raíz se infiere como Metal. El TAG no se toca:
# solo cambia la carpeta raíz inferida. "Folktronica" NO entra: la
# coincidencia es por palabra completa dentro de cada parte separada por "/".
FOLK_PAGAN_TO_METAL_KEYWORDS = (
    "neofolk",
    "dark folk",
    "apocalyptic folk",
    "folk",
    "pagan",
    "pagan folk",
    "heathen folk",
    "medieval folk",
)


def _matches_folk_pagan(genre_text: str) -> bool:
    """True si alguna parte del género (separadas por '/') es folk/pagan.

    Coincidencia por palabra completa con límites de palabra: "Folk" y
    "Folk Rock" sí; "Folktronica" no (ahí "folk" es solo el prefijo de
    otra palabra).
    """
    low = genre_text.lower()
    for part in low.split("/"):
        part = part.strip()
        if not part:
            continue
        for kw in FOLK_PAGAN_TO_METAL_KEYWORDS:
            if re.search(r"\b" + re.escape(kw) + r"\b", part):
                return True
    return False

_LEADING_TRACK_RE = re.compile(
    r"^\s*(?:(?:CD|Disc)\s*\d+\s*[-_.]?\s*)?(\d{1,3})\s*(?:[-._]+\s*|\s+)(.+?)\s*$",
    re.IGNORECASE,
)


def strip_leading_track_prefix(stem: str) -> tuple[int | None, str]:
    """Extrae el número de pista inicial de un nombre de archivo crudo si existe."""
    clean = stem.strip()
    match = _LEADING_TRACK_RE.match(clean)
    if not match:
        return None, clean
    num = int(match.group(1))
    rest = match.group(2).strip()
    if not rest:
        return None, clean
    return num, rest


def normalize_brackets(text: str) -> str:
    """Convierte paréntesis () a corchetes [] y normaliza espacios alrededor."""
    if not text:
        return ""
    res = text.replace("(", "[").replace(")", "]")
    # Asegurar espacio antes de '[' si sigue a un carácter alfanumérico o signo de cierre
    res = re.sub(r"([^\s\[\(\-])\[", r"\1 [", res)
    # Limpiar espacios inmediatamente dentro de los corchetes
    res = re.sub(r"\[\s+", "[", res)
    res = re.sub(r"\s+\]", "]", res)
    # Asegurar espacio entre '][' -> '] ['
    res = re.sub(r"\]\[", "] [", res)
    return re.sub(r"\s{2,}", " ", res).strip()


def clean_separators(text: str, from_raw_filename: bool = False) -> str:
    """Limpia '_' y puntos separadores artificiales conservando puntuación real."""
    if not text:
        return ""
    res = unicodedata.normalize("NFC", text)
    had_spaces = " " in res.strip()
    res = res.replace("_", " ")

    if from_raw_filename and "." in res and not had_spaces:
        # Proteger puntos suspensivos, abreviaturas y decimales (2.0, V2.0)
        sentinel_dots = "\uE000"
        res = res.replace("...", sentinel_dots * 3)
        for abbr in DOT_ABBREVIATIONS:
            res = re.sub(
                re.escape(abbr),
                abbr.replace(".", sentinel_dots),
                res,
                flags=re.IGNORECASE,
            )
        res = re.sub(r"(\d)\.(\d)", rf"\1{sentinel_dots}\2", res)
        # Reemplazar puntos restantes usados como separadores entre palabras
        res = res.replace(".", " ")
        res = res.replace(sentinel_dots, ".")

    res = re.sub(r"\s{2,}", " ", res).strip()
    return res


def _is_alpha_char(ch: str) -> bool:
    return ch.isalpha()


def _capitalize_word_token(token: str) -> str:
    """Aplica Title Case inteligente a una unidad de palabra respetando apóstrofes y siglas."""
    if not token:
        return token

    # Preservar siglas completamente en mayúsculas de >=2 letras (WIA, TV2, EBM, II, III)
    # o tokens mixtos con mayúsculas intencionales como 'V2.0', 'Re-MASTERED'
    alpha_chars = [c for c in token if c.isalpha()]
    if len(alpha_chars) >= 2 and all(c.isupper() for c in alpha_chars):
        return token
    if any(c.isupper() for c in token[1:]) and any(c.islower() for c in token):
        # Mantener camelCase / marcas / 'Re-MASTERED' / 'iPhone' si ya vienen capitalizados
        first_alpha_idx = next((i for i, c in enumerate(token) if c.isalpha()), None)
        if first_alpha_idx is not None and token[first_alpha_idx].islower():
            return (
                token[:first_alpha_idx]
                + token[first_alpha_idx].upper()
                + token[first_alpha_idx + 1 :]
            )
        return token

    # Si tiene guion interno (ej. C-Lekktor, Avant-Garde, No-Name), capitalizar cada segmento
    if "-" in token and len(token) > 1:
        parts = token.split("-")
        return "-".join(_capitalize_word_token(p) for p in parts)

    # Si tiene puntos internos tipo Mind.In.A.Box (sin espacios), capitalizar cada segmento no vacío
    if "." in token and not token.endswith(".") and "..." not in token:
        # No alterar números decimales como 2.0 o V2.0
        if not re.match(r"^[A-Za-z]?\d+\.\d+$", token):
            parts = token.split(".")
            return ".".join(_capitalize_word_token(p) if p else "" for p in parts)

    # Capitalizar únicamente la primera letra alfabética y dejar el resto en minúsculas
    # Esto garantiza que "DON'T" o "don't" -> "Don't", nunca "Don'T"
    chars = list(token)
    found_first = False
    for i, ch in enumerate(chars):
        if _is_alpha_char(ch):
            if not found_first:
                chars[i] = ch.upper()
                found_first = True
            else:
                chars[i] = ch.lower()
    return "".join(chars)


def dkeytag_title_case(text: str) -> str:
    """Aplica Title Case exacto de DKeyTag preservando Unicode, cirílico, CJK, '&' y apóstrofes."""
    if not text:
        return ""
    nfc = unicodedata.normalize("NFC", text)
    # Separar preservando espacios y corchetes/signos delimitadores iniciales
    words = nfc.split(" ")
    out_words: list[str] = []
    for word in words:
        if not word:
            continue
        if word == "&":
            out_words.append("&")
            continue
        out_words.append(_capitalize_word_token(word))
    return " ".join(out_words)


def _normalize_for_live_bracket(text: str) -> str:
    """Normaliza para comparar nombres: minúsculas, sin acentos ni puntuación."""
    nfd = unicodedata.normalize("NFD", text or "")
    no_accents = "".join(ch for ch in nfd if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", no_accents.lower()).strip()


_LIVE_BRACKET_RE = re.compile(r"\[([^\[\]]+)\]")
_LIVE_WORD_RE = re.compile(r"\blive\b", re.IGNORECASE)


def strip_live_album_bracket(title: str, album: str) -> str:
    """v1.1.7: en discos en vivo, quita del título solo el corchete con el nombre del álbum.

    "The Essence Of Silence [Live At The Symphonic Synergy]" con álbum
    "Live At The Symphonic Synergy" -> "The Essence Of Silence".
    "The Fifth Guardian [Live At The Symphonic Synergy] [Instrumental]" ->
    "The Fifth Guardian [Instrumental]". Los corchetes [Live...] genéricos
    se CONSERVAN: en un disco normal con 1-3 canciones en vivo como bonus,
    el vivo sí aporta información. Solo se aplica si el álbum es en vivo
    (su nombre trae la palabra "live"): sin esa guarda, un disco llamado
    "2.0" perdería el corchete de "Infected [2.0]", que es parte del
    título. Comparación sin distinguir mayúsculas ni minúsculas y
    tolerando espacios y puntuación. Solo el corchete que trae el nombre
    del álbum del propio disco; el álbum, el artista y el resto de reglas
    no se tocan.
    """
    if not title or not album:
        return title
    album_key = _normalize_for_live_bracket(album)
    if not album_key:
        return title
    if not _LIVE_WORD_RE.search(album):
        return title

    def _keep_or_drop(match: re.Match[str]) -> str:
        if _normalize_for_live_bracket(match.group(1)) == album_key:
            return ""
        return match.group(0)

    res = _LIVE_BRACKET_RE.sub(_keep_or_drop, title)
    return re.sub(r"\s{2,}", " ", res).strip()


def format_tag_title(raw_title: str, from_raw_filename: bool = False, album: str = "") -> str:
    """Formatea un título de pista para el Tag ID3v2.3 (conserva '?' y ':').

    Con `album`, en discos en vivo quita además el corchete que trae el
    nombre del álbum (v1.1.7); sin álbum, el título queda como antes.
    """
    if not raw_title:
        return ""
    step1 = clean_separators(raw_title, from_raw_filename=from_raw_filename)
    step2 = normalize_brackets(step1)
    step3 = dkeytag_title_case(step2)
    if album:
        return strip_live_album_bracket(step3, album)
    return step3


def format_album_name(raw_album: str) -> str:
    """Formatea el nombre del álbum conservando ediciones entre [] y Unicode."""
    if not raw_album:
        return ""
    step1 = clean_separators(raw_album, from_raw_filename=False)
    step2 = normalize_brackets(step1)
    # Quitar marcadores de formato [EP] / [LP]: el álbum queda solo con su nombre.
    # Las ediciones reales ([Remaster], [Deluxe]...) se conservan.
    step3 = re.sub(r"\s*\[(?:EP|LP)\]", "", step2, flags=re.IGNORECASE)
    step3 = re.sub(r"\s{2,}", " ", step3).strip()
    # Respetar nombres con puntos como 2.0 o Lost Alone [Remaster]
    return dkeytag_title_case(step3)


_FEAT_RE = re.compile(
    r"\s*(?:\(|\[)?\s*(?:feat\.?|ft\.?|featuring)\b.*$",
    re.IGNORECASE,
)


def strip_feat_from_artist(raw_artist: str) -> str:
    """Deja solo el nombre de la banda: corta en feat./ft./featuring.

    "Broken Veins feat. X" -> "Broken Veins"
    "Broken Veins (feat. X)" -> "Broken Veins"
    "Broken Veins [Feat. X]" -> "Broken Veins"
    El [Feat. X] vive SOLO en el título de la canción, nunca aquí.
    """
    if not raw_artist:
        return ""
    res = unicodedata.normalize("NFC", raw_artist).strip()
    res = _FEAT_RE.sub("", res)
    res = re.sub(r"[\s\(\[\-/,;]+$", "", res).strip()
    return re.sub(r"\s{2,}", " ", res).strip()


def format_artist_name(raw_artist: str) -> str:
    """Normaliza el nombre de banda: solo la banda, sin feat., con espacios limpios."""
    if not raw_artist:
        return ""
    cleaned = strip_feat_from_artist(raw_artist)
    return re.sub(r"\s{2,}", " ", unicodedata.normalize("NFC", cleaned)).strip()


def sanitize_windows_name(name: str, is_folder: bool = False) -> str:
    """Aplica la divergencia Tag -> Archivo Windows (Regla #9).

    - '?' -> '¿'
    - ':' -> ' - '
    - Resto de caracteres prohibidos en NTFS sanitizados limpiamente.
    """
    if not name:
        return "Sin Nombre"

    res = unicodedata.normalize("NFC", name)
    res = res.replace("?", "¿")
    res = re.sub(r"\s*:\s*", " - ", res)

    # Otros caracteres prohibidos de Windows NTFS
    res = res.replace("/", "-")
    res = res.replace("\\", "-")
    res = res.replace('"', "'")
    res = res.replace("*", "×")
    res = res.replace("<", "[")
    res = res.replace(">", "]")
    res = res.replace("|", "-")

    # Eliminar caracteres de control ASCII
    res = "".join(ch for ch in res if ord(ch) >= 32)
    res = re.sub(r"\s{2,}", " ", res).strip()

    if is_folder:
        # Windows no permite puntos ni espacios al final de un nombre de carpeta
        res = res.rstrip(" .")
    else:
        res = res.rstrip(" ")

    if not res:
        res = "Sin Nombre"

    upper_base = res.split(".")[0].upper()
    if upper_base in WINDOWS_RESERVED_NAMES:
        res = f"_{res}"

    return res


def build_track_filename(
    file_track_number: int,
    tag_title: str,
    ext: str = ".mp3",
    digits: int = 2,
) -> str:
    """Construye el nombre de archivo exacto: '01 Título.mp3' (sin guion)."""
    clean_ext = ext if ext.startswith(".") else f".{ext}"
    safe_title = sanitize_windows_name(tag_title, is_folder=False)
    num_str = f"{max(0, int(file_track_number)):0{digits}d}"
    return f"{num_str} {safe_title}{clean_ext.lower()}"


def build_cover_filename(album_name: str) -> str:
    """Construye el nombre exacto de portada: '<Álbum>.png' (siempre .png)."""
    safe_album = sanitize_windows_name(album_name, is_folder=True)
    return f"{safe_album}.png"


def infer_root_genre(genre_text: str) -> str | None:
    """Infiere 'Metal' o 'Dark Electro' a partir del género del disco, o None si es ambiguo.

    v1.1.5: Neofolk, Folk, Pagan y parientes van a Metal directo (decisión
    2026-12-08); antes quedaban "Sin confirmar" por diseño.
    """
    if not genre_text:
        return None
    # v1.1.5: folk/pagan -> Metal antes que cualquier otra regla.
    if _matches_folk_pagan(genre_text):
        return "Metal"
    low = genre_text.lower()
    is_metal = any(kw in low for kw in METAL_KEYWORDS)
    is_dark = any(kw in low for kw in DARK_ELECTRO_KEYWORDS)
    if is_metal and not is_dark:
        return "Metal"
    if is_dark and not is_metal:
        return "Dark Electro"
    if "metal" in low:
        return "Metal"
    if "ebm" in low or "electro" in low or "futurepop" in low:
        return "Dark Electro"
    return None
