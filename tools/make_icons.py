#!/usr/bin/env python3
"""Genera le icone del brand per HACS (nessuna dipendenza esterna).

Uso: python3 tools/make_icons.py
Scrive in custom_components/elica_connect/brand/:
  icon.png (256x256), icon@2x.png (512x512), logo.png (512x256), logo@2x.png (1024x512)
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "custom_components" / "elica_connect" / "brand"

SUPERSAMPLE = 2
COLOR_TOP = (27, 36, 48)
COLOR_BOTTOM = (58, 74, 92)
WHITE = (255, 255, 255)
AMBER = (255, 182, 77)

HOOD_BODY = (0.20, 0.30, 0.80, 0.41)
CHIMNEY = (0.435, 0.14, 0.565, 0.31)
TAPER = [(0.20, 0.41), (0.80, 0.41), (0.645, 0.60), (0.355, 0.60)]
LAMP = (0.50, 0.655, 0.055)


def rounded_rect_alpha(x, y, x0, y0, x1, y1, radius):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return 0.0
    cx = min(max(x, x0 + radius), x1 - radius)
    cy = min(max(y, y0 + radius), y1 - radius)
    dx, dy = x - cx, y - cy
    return 1.0 if dx * dx + dy * dy <= radius * radius else 0.0


def in_polygon(x, y, points):
    inside = False
    j = len(points) - 1
    for i in range(len(points)):
        xi, yi = points[i]
        xj, yj = points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def render_icon(size: int) -> bytes:
    """Icona quadrata RGBA con sfondo arrotondato e cappa stilizzata."""
    ss = SUPERSAMPLE
    big = size * ss
    acc = [[0.0, 0.0, 0.0, 0.0] for _ in range(big * big)]

    for py in range(big):
        y = (py + 0.5) / big
        for px in range(big):
            x = (px + 0.5) / big
            r = g = b = a = 0.0

            bg = rounded_rect_alpha(x, y, 0.02, 0.02, 0.98, 0.98, 0.22)
            if bg > 0:
                r = COLOR_TOP[0] + (COLOR_BOTTOM[0] - COLOR_TOP[0]) * y
                g = COLOR_TOP[1] + (COLOR_BOTTOM[1] - COLOR_TOP[1]) * y
                b = COLOR_TOP[2] + (COLOR_BOTTOM[2] - COLOR_TOP[2]) * y
                a = bg

            if (
                rounded_rect_alpha(x, y, *HOOD_BODY, 0.015) > 0
                or rounded_rect_alpha(x, y, *CHIMNEY, 0.015) > 0
                or in_polygon(x, y, TAPER)
            ):
                r, g, b = WHITE
                a = 1.0

            dx, dy = x - LAMP[0], y - LAMP[1]
            d = (dx * dx + dy * dy) ** 0.5
            if d < LAMP[2]:
                r, g, b = AMBER
                a = 1.0
            elif d < LAMP[2] * 2.2:
                k = (1 - (d - LAMP[2]) / (LAMP[2] * 1.2)) * 0.35
                if k > 0:
                    r = r * (1 - k) + AMBER[0] * k
                    g = g * (1 - k) + AMBER[1] * k
                    b = b * (1 - k) + AMBER[2] * k
                    a = min(1.0, a + k)

            acc[py * big + px] = [r, g, b, a]

    block = big // size
    rows = bytearray()
    for oy in range(size):
        for ox in range(size):
            r = g = b = a = 0.0
            for dy in range(block):
                base = (oy * block + dy) * big + ox * block
                for dx in range(block):
                    pr, pg, pb, pa = acc[base + dx]
                    r += pr * pa
                    g += pg * pa
                    b += pb * pa
                    a += pa
            n = block * block
            if a > 0:
                rows += bytes((
                    int(max(0, min(255, r / a))),
                    int(max(0, min(255, g / a))),
                    int(max(0, min(255, b / a))),
                    int(max(0, min(255, a / n * 255))),
                ))
            else:
                rows += b"\x00\x00\x00\x00"
    return bytes(rows)


def write_png(path: Path, width: int, height: int, rgba: bytes) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = b"".join(
        b"\x00" + rgba[y * width * 4 : (y + 1) * width * 4] for y in range(height)
    )
    header = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def make_logo(path: Path, width: int, height: int) -> None:
    """Logo orizzontale: icona a sinistra su fondo trasparente."""
    side = height
    icon = render_icon(side)
    canvas = bytearray(width * height * 4)
    for y in range(side):
        start = (y * width) * 4
        canvas[start : start + side * 4] = icon[y * side * 4 : (y + 1) * side * 4]
    write_png(path, width, height, bytes(canvas))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
        write_png(OUT / name, size, size, render_icon(size))
        print(f"scritto {name} ({size}x{size})")
    make_logo(OUT / "logo.png", 512, 256)
    print("scritto logo.png (512x256)")
    make_logo(OUT / "logo@2x.png", 1024, 512)
    print("scritto logo@2x.png (1024x512)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
