"""Generador de identidad visual Propuesta A para DKeyTag v1.1.0.

Genera todos los archivos vectoriales (SVG), PNG maestros e icono Windows (.ico)
en assets/:
- assets/isotipo-dkeytag.svg
- assets/logo-dkeytag.svg
- assets/isotipo-dkeytag.png (256x256)
- assets/logo-dkeytag.png (960x191)
- assets/app-icon-dkeytag-512.png (512x512 squircle oscuro)
- assets/dkeytag.ico (multi-resolución: 16, 24, 32, 48, 64, 128, 256)
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

ISOTIPO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">
  <defs>
    <linearGradient id="metalGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#F1F2F3"/>
      <stop offset="48%" stop-color="#C7CBD1"/>
      <stop offset="100%" stop-color="#8A909B"/>
    </linearGradient>
    <linearGradient id="grooveDark" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1E2128"/>
      <stop offset="100%" stop-color="#111216"/>
    </linearGradient>
    <mask id="keyMask">
      <rect width="256" height="256" fill="black"/>
      <!-- Cabeza de disco de vinilo -->
      <circle cx="88" cy="128" r="68" fill="white"/>
      <!-- Agujero central del vinilo -->
      <circle cx="88" cy="128" r="10" fill="black"/>
      <!-- Anillo etiqueta central -->
      <circle cx="88" cy="128" r="21" fill="none" stroke="black" stroke-width="3.2"/>
      <!-- 3 ondas/surcos superiores izquierdos -->
      <path d="M 46.9 96.4 A 52 52 0 0 1 119.6 86.9" fill="none" stroke="black" stroke-width="3.6" stroke-linecap="round"/>
      <path d="M 53.2 101.2 A 44 44 0 0 1 114.8 93.2" fill="none" stroke="black" stroke-width="3.2" stroke-linecap="round"/>
      <path d="M 59.5 106.1 A 36 36 0 0 1 109.9 99.5" fill="none" stroke="black" stroke-width="2.8" stroke-linecap="round"/>
      <!-- 3 ondas/surcos inferiores derechos -->
      <path d="M 129.1 159.6 A 52 52 0 0 1 56.4 169.1" fill="none" stroke="black" stroke-width="3.6" stroke-linecap="round"/>
      <path d="M 122.8 154.8 A 44 44 0 0 1 61.2 162.8" fill="none" stroke="black" stroke-width="3.2" stroke-linecap="round"/>
      <path d="M 116.5 149.9 A 36 36 0 0 1 66.1 156.5" fill="none" stroke="black" stroke-width="2.8" stroke-linecap="round"/>
      <!-- Vástago horizontal de la llave -->
      <rect x="148" y="114" width="88" height="22" rx="10" fill="white"/>
      <!-- Dientes de la llave -->
      <rect x="184" y="132" width="17" height="28" rx="4" fill="white"/>
      <rect x="211" y="132" width="17" height="22" rx="4" fill="white"/>
    </mask>
  </defs>
  <!-- Sombra sutil para funcionar sobre fondos claros y oscuros -->
  <g mask="url(#keyMask)">
    <rect x="0" y="0" width="256" height="256" fill="url(#metalGrad)"/>
  </g>
  <!-- Contorno fino para legibilidad en fondo claro -->
  <circle cx="88" cy="128" r="67.5" fill="none" stroke="#202329" stroke-opacity="0.22" stroke-width="1.5"/>
</svg>
"""

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 220" width="760" height="220">
  <defs>
    <linearGradient id="metalGradLogo" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#F1F2F3"/>
      <stop offset="50%" stop-color="#C7CBD1"/>
      <stop offset="100%" stop-color="#8A909B"/>
    </linearGradient>
    <mask id="keyMaskLogo">
      <rect width="220" height="220" fill="black"/>
      <circle cx="76" cy="110" r="58" fill="white"/>
      <circle cx="76" cy="110" r="8.5" fill="black"/>
      <circle cx="76" cy="110" r="18" fill="none" stroke="black" stroke-width="2.8"/>
      <path d="M 41.0 83.0 A 44 44 0 0 1 103.0 75.0" fill="none" stroke="black" stroke-width="3.2" stroke-linecap="round"/>
      <path d="M 46.5 87.2 A 37 37 0 0 1 98.8 80.5" fill="none" stroke="black" stroke-width="2.8" stroke-linecap="round"/>
      <path d="M 52.0 91.5 A 30 30 0 0 1 94.5 86.0" fill="none" stroke="black" stroke-width="2.5" stroke-linecap="round"/>
      <path d="M 111.0 137.0 A 44 44 0 0 1 49.0 145.0" fill="none" stroke="black" stroke-width="3.2" stroke-linecap="round"/>
      <path d="M 105.5 132.8 A 37 37 0 0 1 53.2 139.5" fill="none" stroke="black" stroke-width="2.8" stroke-linecap="round"/>
      <path d="M 100.0 128.5 A 30 30 0 0 1 57.5 134.0" fill="none" stroke="black" stroke-width="2.5" stroke-linecap="round"/>
      <rect x="128" y="98" width="76" height="19" rx="8.5" fill="white"/>
      <rect x="159" y="114" width="14.5" height="24" rx="3.5" fill="white"/>
      <rect x="182" y="114" width="14.5" height="19" rx="3.5" fill="white"/>
    </mask>
  </defs>
  <g mask="url(#keyMaskLogo)">
    <rect x="0" y="0" width="220" height="220" fill="url(#metalGradLogo)"/>
  </g>
  <text x="234" y="122" font-family="Segoe UI, Inter, Arial, sans-serif" font-size="88" font-weight="700" fill="url(#metalGradLogo)" letter-spacing="-1">DKeyTag</text>
  <text x="238" y="164" font-family="Segoe UI, Inter, Arial, sans-serif" font-size="25" font-weight="400" fill="#C7CBD1" letter-spacing="1.2">Cada detalle en su lugar.</text>
</svg>
"""


def render_svg_to_pil(svg_text: str, width: int, height: int) -> Image.Image:
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    img = QImage(width, height, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()

    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    return Image.frombuffer("RGBA", (width, height), bytes(ptr), "raw", "RGBA", 0, 1).copy()


def make_app_icon_512(isotipo_img: Image.Image) -> Image.Image:
    size = 512
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Squircle Obsidiana #111216 con borde sutil Grafito/Violeta Nocturno
    margin = 20
    radius = 104
    draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=radius,
        fill=(17, 18, 22, 255),
        outline=(128, 115, 151, 145),
        width=5,
    )
    draw.rounded_rectangle(
        [margin + 6, margin + 6, size - margin - 6, size - margin - 6],
        radius=radius - 6,
        outline=(32, 35, 41, 255),
        width=3,
    )

    icon_side = 368
    resized = isotipo_img.resize((icon_side, icon_side), Image.Resampling.LANCZOS)
    offset = (size - icon_side) // 2
    canvas.alpha_composite(resized, (offset, offset))
    return canvas


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    _ = app

    isotipo_svg_path = ASSETS_DIR / "isotipo-dkeytag.svg"
    logo_svg_path = ASSETS_DIR / "logo-dkeytag.svg"
    isotipo_svg_path.write_text(ISOTIPO_SVG, encoding="utf-8")
    logo_svg_path.write_text(LOGO_SVG, encoding="utf-8")

    isotipo_256 = render_svg_to_pil(ISOTIPO_SVG, 256, 256)
    isotipo_256.save(ASSETS_DIR / "isotipo-dkeytag.png", format="PNG")

    logo_png = render_svg_to_pil(LOGO_SVG, 960, 191)
    logo_png.save(ASSETS_DIR / "logo-dkeytag.png", format="PNG")

    isotipo_512 = render_svg_to_pil(ISOTIPO_SVG, 512, 512)
    app_icon_512 = make_app_icon_512(isotipo_512)
    app_icon_512.save(ASSETS_DIR / "app-icon-dkeytag-512.png", format="PNG")

    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    app_icon_512.save(ASSETS_DIR / "dkeytag.ico", format="ICO", sizes=ico_sizes)
    print("Assets DKeyTag generados correctamente en:", ASSETS_DIR)


if __name__ == "__main__":
    main()
