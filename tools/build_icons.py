#!/usr/bin/env python3
"""Erzeugt die PWA-Icons für PreisWacht (Pillow)."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

BG = (20, 61, 43, 255)
BG_DARK = (14, 43, 30, 255)
GOLD = (242, 193, 78, 255)
GREEN = (123, 216, 160, 255)
GRID = (255, 255, 255, 26)

# Relatives Koordinatensystem (0..64) wie im favicon.svg
POINTS = [(12, 46), (24, 36), (33, 40), (50, 20)]


def draw_icon(size: int, *, rounded: bool, motif_scale: float = 1.0, out: Path) -> None:
    ss = 3
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if rounded:
        radius = int(s * 0.22)
        d.rounded_rectangle([0, 0, s, s], radius=radius, fill=BG)
        # dezenter Verlauf oben
        top = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        td = ImageDraw.Draw(top)
        for y in range(int(s * 0.5)):
            alpha = int(28 * (1 - y / (s * 0.5)))
            td.line([(0, y), (s, y)], fill=(255, 255, 255, alpha))
        img = Image.alpha_composite(img, top)
        d = ImageDraw.Draw(img)
    else:
        d.rectangle([0, 0, s, s], fill=BG_DARK)

    # dezentes Raster
    grid = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    step = s / 8
    for i in range(1, 8):
        x = int(i * step)
        gd.line([(x, 0), (x, s)], fill=GRID, width=max(1, ss))
        gd.line([(0, x), (s, x)], fill=GRID, width=max(1, ss))
    img = Image.alpha_composite(img, grid)
    d = ImageDraw.Draw(img)

    scale = (s / 64.0) * motif_scale
    offset = (s - 64 * scale) / 2.0

    def tx(x, y):
        return (offset + x * scale, offset + y * scale)

    pts = [tx(x, y) for x, y in POINTS]
    width = max(int(4.6 * scale), 2)
    d.line(pts, fill=GOLD, width=width, joint="curve")
    for i, (x, y) in enumerate(pts):
        r = 3.4 * scale if i < len(pts) - 1 else 4.2 * scale
        cx, cy = tx(x, y)
        color = GREEN if i == len(pts) - 1 else GOLD
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)

    # untere Baseline als kleines Feld
    if rounded:
        pass
    img = img.resize((size, size), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)


def main() -> int:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "app/frontend/public/icons")
    draw_icon(192, rounded=True, out=out_dir / "icon-192.png")
    draw_icon(512, rounded=True, out=out_dir / "icon-512.png")
    draw_icon(512, rounded=False, motif_scale=0.72, out=out_dir / "icon-maskable-512.png")
    draw_icon(180, rounded=False, motif_scale=0.78, out=out_dir / "apple-touch-icon-180.png")
    print("Icons geschrieben nach", out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
