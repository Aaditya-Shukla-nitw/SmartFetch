r"""Generate Windows .ico and Microsoft Store PNG tiles from a single SVG icon.

To change the app icon later:
  1. Replace `packaging/assets/app_icon.svg`
  2. Run `.\dev.ps1 icons`
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
SVG_PATH = ROOT / "packaging" / "assets" / "app_icon.svg"
ICO_PATH = ROOT / "packaging" / "assets" / "app_icon.ico"
MSIX_ASSETS_DIR = ROOT / "packaging" / "assets" / "msix"

ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]

# Required Microsoft Store / MSIX visual assets (width, height)
MSIX_PNGS: dict[str, tuple[int, int]] = {
    "StoreLogo.png": (50, 50),
    "Square44x44Logo.png": (44, 44),
    "Square44x44Logo.targetsize-24_altform-unplated.png": (24, 24),
    "Square44x44Logo.targetsize-48_altform-unplated.png": (48, 48),
    "Square150x150Logo.png": (150, 150),
    "Wide310x150Logo.png": (310, 150),
    "SplashScreen.png": (620, 300),
}


def render_svg_to_pil(renderer: QSvgRenderer, width: int, height: int) -> Image.Image:
    """Render SVG centered inside a (width x height) transparent RGBA PIL image."""
    image = QImage(width, height, QImage.Format.Format_RGBA8888)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    side = min(width, height)
    if width != height:
        # Center square icon inside wide Store tiles with balanced padding
        side = int(side * 0.72)
    x = (width - side) / 2.0
    y = (height - side) / 2.0
    renderer.render(painter, QRectF(x, y, side, side))
    painter.end()

    raw = image.constBits().tobytes()
    return Image.frombytes("RGBA", (width, height), raw)


def generate_all_icons(svg_path: Path = SVG_PATH) -> None:
    if not svg_path.exists():
        raise FileNotFoundError(f"Icon SVG not found: {svg_path}")

    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    _ = app  # keep Qt alive during rendering

    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise ValueError(f"Invalid SVG icon: {svg_path}")

    # 1. Multi-resolution Windows .ico
    ICO_PATH.parent.mkdir(parents=True, exist_ok=True)
    base_256 = render_svg_to_pil(renderer, 256, 256)
    base_256.save(
        ICO_PATH,
        format="ICO",
        sizes=[(s, s) for s in ICO_SIZES],
    )

    # 2. MSIX / Microsoft Store PNG tiles
    MSIX_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, (w, h) in MSIX_PNGS.items():
        img = render_svg_to_pil(renderer, w, h)
        img.save(MSIX_ASSETS_DIR / filename, format="PNG")

    print(f"Generated {ICO_PATH.relative_to(ROOT)} and {len(MSIX_PNGS)} MSIX assets in {MSIX_ASSETS_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    generate_all_icons()
