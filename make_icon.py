"""Rebuild ``app/assets/icons/main icon.ico`` from the master PNG.

Windows stores icon images as bottom-up 32-bit DIBs with a 1-bit AND mask
(both the __main window and the executable resource use this file). Writing
the rows top-down still produces a loadable file, but every size comes out
mirrored, so this script is the single source of truth for the icon.

Run it after changing ``main icon.png``:

    python make_icon.py
"""
from __future__ import annotations

import os
import struct
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRectF, Qt  # noqa: E402
from PyQt6.QtGui import (QColor, QGuiApplication, QImage, QPainter,  # noqa: E402
                         QPainterPath)

ROOT = Path(__file__).resolve().parent
ICONS = ROOT / "app" / "assets" / "icons"
SOURCE = ICONS / "main icon.png"
TARGET = ICONS / "main icon.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)
SMALL_LIMIT = 48

# Brand colours taken from the light theme: the master artwork is black line
# art on a transparent background, which disappears on a dark taskbar. A light
# plate keeps the mark visible on every background Windows draws it over.
PLATE = "#A5D6A7"
INK = "#173A1B"


def _strokes(image: QImage, target: int) -> QImage:
    """Thicken thin line art so small sizes stay readable in the taskbar."""
    if target > SMALL_LIMIT:
        return image
    grown = image.copy()
    offset = max(1, round(image.width() / 256))
    for dx, dy in ((offset, 0), (-offset, 0), (0, offset), (0, -offset)):
        painter = QPainter(grown)
        painter.drawImage(dx, dy, image)
        painter.end()
    return grown


def _recolour(image: QImage, colour: str) -> QImage:
    tinted = QImage(image.size(), QImage.Format.Format_ARGB32)
    tinted.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tinted)
    painter.drawImage(0, 0, image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QColor(colour))
    painter.end()
    return tinted


def _plate(master: QImage, size: int) -> QImage:
    """Rounded plate plus the mark, centred, for one icon size."""
    canvas = QImage(size, size, QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    path = QPainterPath()
    radius = max(2.0, size * 0.19)
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.fillPath(path, QColor(PLATE))
    inner = max(6, round(size * 0.84))
    mark = master.scaled(inner, inner, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    mark = _recolour(_strokes(mark, size), INK)
    painter.drawImage((size - mark.width()) // 2, (size - mark.height()) // 2, mark)
    painter.end()
    return canvas


def _bgra_rows(image: QImage) -> bytes:
    """Return BGRA pixels, bottom-up as the ICO/DIB format expects."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    width, height = image.width(), image.height()
    rows = []
    for y in range(height - 1, -1, -1):
        line = bytearray()
        for x in range(width):
            pixel = image.pixel(x, y)
            alpha = (pixel >> 24) & 0xFF
            red = (pixel >> 16) & 0xFF
            green = (pixel >> 8) & 0xFF
            blue = pixel & 0xFF
            line += bytes((blue, green, red, alpha))
        rows.append(bytes(line))
    return b"".join(rows)


def _and_mask(target: int) -> bytes:
    """1-bit mask, bottom-up, rows padded to 4 bytes; zero means opaque."""
    stride = ((target + 31) // 32) * 4
    return bytes(stride * target)


def _entry(image: QImage) -> bytes:
    size = image.width()
    pixels = _bgra_rows(image)
    mask = _and_mask(size)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                         len(pixels), 0, 0, 0, 0)
    return header + pixels + mask


def build() -> Path:
    QGuiApplication.instance() or QGuiApplication([])
    master = QImage(str(SOURCE))
    if master.isNull():
        raise SystemExit(f"cannot read {SOURCE}")
    transparent = sum(1 for y in range(0, master.height(), 8)
                      for x in range(0, master.width(), 8)
                      if (master.pixel(x, y) >> 24) < 8)
    samples = len(range(0, master.height(), 8)) * len(range(0, master.width(), 8))
    print(f"master {master.width()}x{master.height()}, "
          f"transparent samples {transparent}/{samples}")

    blobs = [(size, _entry(_plate(master, size))) for size in SIZES]

    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = len(header) + 16 * len(blobs)
    table = bytearray()
    payload = bytearray()
    for size, blob in blobs:
        table += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
                             len(blob), offset)
        payload += blob
        offset += len(blob)
    TARGET.write_bytes(header + bytes(table) + bytes(payload))
    print(f"wrote {TARGET.relative_to(ROOT)} ({len(header) + len(table) + len(payload)} bytes, "
          f"sizes {', '.join(str(item[0]) for item in blobs)})")
    return TARGET


if __name__ == "__main__":
    build()
