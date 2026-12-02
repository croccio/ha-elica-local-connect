#!/usr/bin/env python3
"""Extract the Elica logo from the APK and generate the Marketplace brand images.

Requires `assets/brand/elica-wordmark.png` (wordmark mask, white on
transparent) already extracted with `--extract` from the decompiled APK.

    python3 tools/make_icons.py --extract   # one-off, from the APK in decompiled/
    python3 tools/make_icons.py             # regenerate the icons from the sources
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "custom_components" / "elica_connect" / "brand"
ASSET = ROOT / "assets" / "brand" / "elica-wordmark.png"
APP_LOGO = ROOT / "decompiled/resources/res/mipmap-xxxhdpi/ic_launcher_foreground.webp"

COLOR_TOP = (27, 36, 48)
COLOR_BOTTOM = (58, 74, 92)
INK = (27, 36, 48)


# --------------------------------------------------------------------- PNG io
def read_png(path: Path) -> tuple[int, int, bytes]:
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    width = height = 0
    idat = b""
    while pos < len(raw):
        (length,) = struct.unpack("!I", raw[pos : pos + 4])
        tag = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, depth, color = struct.unpack("!IIBB", data[:10])
            assert depth == 8 and color in (6, 2), "RGBA or RGB PNG required"
            channels = 4 if color == 6 else 3
        elif tag == b"IDAT":
            idat += data
        elif tag == b"IEND":
            break
    data = zlib.decompress(idat)
    stride = width * channels
    out = bytearray(width * height * 4)
    prev = bytearray(stride)
    offset = 0
    for y in range(height):
        filter_type = data[offset]
        offset += 1
        line = bytearray(data[offset : offset + stride])
        offset += stride
        if filter_type == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        prev = line
        for x in range(width):
            src = x * channels
            dst = (y * width + x) * 4
            out[dst : dst + 3] = line[src : src + 3]
            out[dst + 3] = line[src + 3] if channels == 4 else 255
    return width, height, bytes(out)


def write_png(path: Path, width: int, height: int, rgba: bytes) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack(
            "!I", zlib.crc32(tag + data) & 0xFFFFFFFF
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


# ------------------------------------------------------------------ wordmark
def extract_wordmark() -> None:
    """Derive the transparent wordmark from the app icon foreground."""
    width, height, rgba = read_png(APP_LOGO.with_suffix(".png"))
    mask = bytearray(width * height * 4)
    for index in range(width * height):
        r, g, b, a = rgba[index * 4 : index * 4 + 4]
        lum = (r * 299 + g * 587 + b * 114) // 1000
        alpha = (lum * a) // 255
        mask[index * 4 : index * 4 + 4] = bytes((255, 255, 255, alpha))
    # crop to the content
    min_x, min_y, max_x, max_y = width, height, 0, 0
    for y in range(height):
        for x in range(width):
            if mask[(y * width + x) * 4 + 3] > 8:
                min_x, max_x = min(min_x, x), max(max_x, x)
                min_y, max_y = min(min_y, y), max(max_y, y)
    if max_x <= min_x or max_y <= min_y:
        raise SystemExit("wordmark not found in the app foreground")
    cw, ch = max_x - min_x + 1, max_y - min_y + 1
    cropped = bytearray(cw * ch * 4)
    for y in range(ch):
        src = ((y + min_y) * width + min_x) * 4
        cropped[y * cw * 4 : (y + 1) * cw * 4] = mask[src : src + cw * 4]
    ASSET.parent.mkdir(parents=True, exist_ok=True)
    write_png(ASSET, cw, ch, bytes(cropped))
    print(f"wordmark extracted: {ASSET} ({cw}x{ch})")


def load_wordmark() -> tuple[int, int, bytes]:
    if not ASSET.exists():
        raise SystemExit(
            "missing assets/brand/elica-wordmark.png: first run "
            "'python3 tools/make_icons.py --extract' with the APK decompiled"
        )
    return read_png(ASSET)


# --------------------------------------------------------------- compositing
def sample(word_w, word_h, pixels, x, y):
    """Bilinear sampling of the mask (alpha in [0,1])."""
    fx = max(0.0, min(word_w - 1.0, x))
    fy = max(0.0, min(word_h - 1.0, y))
    x0, y0 = int(fx), int(fy)
    x1, y1 = min(word_w - 1, x0 + 1), min(word_h - 1, y0 + 1)
    tx, ty = fx - x0, fy - y0
    def alpha(px, py):
        return pixels[(py * word_w + px) * 4 + 3] / 255.0
    a00, a10 = alpha(x0, y0), alpha(x1, y0)
    a01, a11 = alpha(x0, y1), alpha(x1, y1)
    top = a00 * (1 - tx) + a10 * tx
    bottom = a01 * (1 - tx) + a11 * tx
    return top * (1 - ty) + bottom * ty


def blend(dst, index, color, alpha):
    r, g, b, a = dst[index * 4 : index * 4 + 4]
    na = alpha + (a / 255.0) * (1 - alpha)
    if na <= 0:
        dst[index * 4 : index * 4 + 4] = b"\x00\x00\x00\x00"
        return
    dst[index * 4] = int((color[0] * alpha + r * (a / 255.0) * (1 - alpha)) / na)
    dst[index * 4 + 1] = int((color[1] * alpha + g * (a / 255.0) * (1 - alpha)) / na)
    dst[index * 4 + 2] = int((color[2] * alpha + b * (a / 255.0) * (1 - alpha)) / na)
    dst[index * 4 + 3] = int(na * 255)


def rounded_alpha(x, y, size, radius):
    h = size / 2
    dx = max(0.0, abs(x - h) - (h - radius))
    dy = max(0.0, abs(y - h) - (h - radius))
    return 1.0 if dx * dx + dy * dy <= radius * radius else 0.0


def make_icon(size: int, word_w: int, word_h: int, word: bytes) -> bytes:
    canvas = bytearray(size * size * 4)
    radius = size * 0.22
    for y in range(size):
        for x in range(size):
            if rounded_alpha(x + 0.5, y + 0.5, size, radius) <= 0:
                continue
            t = y / size
            index = y * size + x
            canvas[index * 4] = int(COLOR_TOP[0] + (COLOR_BOTTOM[0] - COLOR_TOP[0]) * t)
            canvas[index * 4 + 1] = int(COLOR_TOP[1] + (COLOR_BOTTOM[1] - COLOR_TOP[1]) * t)
            canvas[index * 4 + 2] = int(COLOR_TOP[2] + (COLOR_BOTTOM[2] - COLOR_TOP[2]) * t)
            canvas[index * 4 + 3] = 255

    target_w = size * 0.72
    scale = target_w / word_w
    target_h = word_h * scale
    left = (size - target_w) / 2
    top = (size - target_h) / 2
    for y in range(int(top), int(top + target_h) + 1):
        for x in range(int(left), int(left + target_w) + 1):
            if not (0 <= x < size and 0 <= y < size):
                continue
            sx = (x + 0.5 - left) / scale
            sy = (y + 0.5 - top) / scale
            alpha = sample(word_w, word_h, word, sx, sy)
            if alpha > 0.004:
                blend(canvas, y * size + x, (255, 255, 255), alpha)
    return bytes(canvas)


def make_logo(width: int, height: int, word_w: int, word_h: int, word: bytes) -> bytes:
    canvas = bytearray(width * height * 4)
    target_w = width * 0.66
    scale = target_w / word_w
    target_h = word_h * scale
    left = (width - target_w) / 2
    top = (height - target_h) / 2
    for y in range(int(top), int(top + target_h) + 1):
        for x in range(int(left), int(left + target_w) + 1):
            if not (0 <= x < width and 0 <= y < height):
                continue
            sx = (x + 0.5 - left) / scale
            sy = (y + 0.5 - top) / scale
            alpha = sample(word_w, word_h, word, sx, sy)
            if alpha > 0.004:
                blend(canvas, y * width + x, INK, alpha)
    return bytes(canvas)


def main() -> int:
    if "--extract" in sys.argv:
        # the foreground webp must be converted first with: sips -s format png
        extract_wordmark()
    OUT.mkdir(parents=True, exist_ok=True)
    word_w, word_h, word = load_wordmark()
    for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
        write_png(OUT / name, size, size, make_icon(size, word_w, word_h, word))
        print(f"wrote {name} ({size}x{size})")
    for (w, h, name) in ((512, 256, "logo.png"), (1024, 512, "logo@2x.png")):
        write_png(OUT / name, w, h, make_logo(w, h, word_w, word_h, word))
        print(f"wrote {name} ({w}x{h})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
