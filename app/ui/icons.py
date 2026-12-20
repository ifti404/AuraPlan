"""Crisp vector glyphs drawn with QPainter, so no image assets are needed."""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

import theme



def asset_dir() -> Path:
    """Where the icon pack lives, in a source checkout and in a frozen build."""
    candidates = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "app" / "assets" / "icons")
        candidates.append(Path(sys.executable).resolve().parent / "_internal"
                          / "app" / "assets" / "icons")
    candidates.append(Path(__file__).resolve().parents[1] / "assets" / "icons")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[-1]


ASSET_DIR = asset_dir()

# Use supplied artwork when available. ``asset_pixmap`` applies the current
# semantic theme color, so monochrome icon art stays legible after theme swaps.
_ASSET_NAMES = {
    "calendar": "calendar.png", "clock": "clock.png", "edit": "edit.png",
    "minus": "minus.png", "moon": "moon.png", "mute": "mute.png",
    "pause": "pause.png", "play": "play.png", "plus": "plus.png",
    "search": "search.png", "sun": "sun.png", "trash": "trash.png",
    "x": "x.png", "mic": "voice record.png", "warning": "warning.png",
    "spark": "ai voice bubble.png", "chevron_left": "left-arrow.png",
    "chevron_right": "right-arrow.png",
}

# Tinted copies written for Qt style sheets, which cannot tint an image.
_QSS_FILES: dict[tuple[str, str], str] = {}


def _pen(painter: QPainter, color: str, width: float) -> None:
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def _lines(painter: QPainter, points, close=False) -> None:
    path = QPainterPath(QPointF(*points[0]))
    for x, y in points[1:]:
        path.lineTo(x, y)
    if close:
        path.closeSubpath()
    painter.drawPath(path)


def paint(painter: QPainter, name: str, size: float, color: str) -> None:
    """Draw ``name`` centred in a ``size`` square with its origin at (0, 0)."""
    s = float(size)
    c = s / 2
    w = max(1.4, s / 11)
    _pen(painter, color, w)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    def p(x, y):
        return c + x * s, c + y * s

    if name == "plus":
        _lines(painter, [p(-.34, 0), p(.34, 0)])
        _lines(painter, [p(0, -.34), p(0, .34)])
    elif name == "minus":
        _lines(painter, [p(-.34, 0), p(.34, 0)])
    elif name == "check":
        _lines(painter, [p(-.34, .02), p(-.08, .27), p(.36, -.28)])
    elif name == "x":
        _lines(painter, [p(-.28, -.28), p(.28, .28)])
        _lines(painter, [p(.28, -.28), p(-.28, .28)])
    elif name == "play":
        painter.setBrush(QColor(color))
        _lines(painter, [p(-.24, -.34), p(.34, 0), p(-.24, .34)], close=True)
    elif name == "pause":
        painter.setBrush(QColor(color))
        for cx in (-.17, .17):
            painter.drawRoundedRect(QRectF(*p(cx - .09, -.31), *p(cx + .09, .31)),
                                    s * .05, s * .05)
    elif name in ("chevron_left", "chevron_right", "chevron_down"):
        if name == "chevron_left":
            _lines(painter, [p(.13, -.28), p(-.13, 0), p(.13, .28)])
        elif name == "chevron_right":
            _lines(painter, [p(-.13, -.28), p(.13, 0), p(-.13, .28)])
        else:
            _lines(painter, [p(-.28, -.11), p(0, .16), p(.28, -.11)])
    elif name == "arrow_right":
        _lines(painter, [p(-.36, 0), p(.32, 0)])
        _lines(painter, [p(.08, -.22), p(.32, 0), p(.08, .22)])
    elif name == "search":
        painter.drawEllipse(QRectF(*p(-.38, -.38), *p(.08, .08)))
        _lines(painter, [p(.06, .06), p(.34, .34)])
    elif name == "list":
        for dy in (-.26, 0, .26):
            painter.setBrush(QColor(color))
            painter.drawEllipse(QRectF(*p(-.38, dy - .05), *p(-.28, dy + .05)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            _lines(painter, [p(-.16, dy), p(.36, dy)])
    elif name == "today":
        painter.drawRoundedRect(QRectF(*p(-.34, -.32), *p(.34, .34)), s * .11, s * .11)
        _lines(painter, [p(-.34, -.08), p(.34, -.08)])
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(*p(-.08, .04), *p(.08, .2)))
    elif name == "calendar":
        painter.drawRoundedRect(QRectF(*p(-.35, -.28), *p(.35, .36)), s * .09, s * .09)
        _lines(painter, [p(-.35, -.02), p(.35, -.02)])
        _lines(painter, [p(-.18, -.4), p(-.18, -.2)])
        _lines(painter, [p(.18, -.4), p(.18, -.2)])
    elif name == "spark":
        painter.setBrush(QColor(color))
        _lines(painter, [p(0, -.44), p(.11, -.11), p(.44, 0), p(.11, .11),
                         p(0, .44), p(-.11, .11), p(-.44, 0), p(-.11, -.11)], close=True)
    elif name == "clock":
        painter.drawEllipse(QRectF(*p(-.38, -.38), *p(.38, .38)))
        _lines(painter, [p(0, -.2), p(0, 0), p(.16, .1)])
    elif name == "target":
        for radius in (.36, .19):
            painter.drawEllipse(QRectF(c - s * radius, c - s * radius,
                                       s * radius * 2, s * radius * 2))
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(*p(-.045, -.045), *p(.045, .045)))
    elif name == "bolt":
        painter.setBrush(QColor(color))
        _lines(painter, [p(.05, -.42), p(-.27, .06), p(-.02, .06), p(-.08, .42),
                         p(.27, -.06), p(.02, -.06)], close=True)
    elif name == "mic":
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(QRectF(*p(-.15, -.42), *p(.15, .06)), s * .15, s * .15)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(*p(-.31, -.16), *p(.31, .28)), 180 * 16, 180 * 16)
        _lines(painter, [p(0, .28), p(0, .4)])
        _lines(painter, [p(-.16, .4), p(.16, .4)])
    elif name == "moon":
        path = QPainterPath(QPointF(*p(-.1, -.42)))
        path.arcTo(QRectF(*p(-.42, -.42), *p(.42, .42)), 70, 200)
        path.arcTo(QRectF(*p(-.05, -.3), *p(.5, .34)), 250, -150)
        path.closeSubpath()
        painter.setBrush(QColor(color))
        painter.drawPath(path)
    elif name == "sun":
        painter.drawEllipse(QRectF(*p(-.18, -.18), *p(.18, .18)))
        for step in range(8):
            angle = step * math.pi / 4
            _lines(painter, [p(math.cos(angle) * .28, math.sin(angle) * .28),
                             p(math.cos(angle) * .42, math.sin(angle) * .42)])
    elif name in ("volume", "mute"):
        painter.setBrush(QColor(color))
        _lines(painter, [p(-.36, -.14), p(-.18, -.14), p(.02, -.34), p(.02, .34),
                         p(-.18, .14), p(-.36, .14)], close=True)
        if name == "volume":
            painter.drawArc(QRectF(*p(-.12, -.26), *p(.28, .26)), -55 * 16, 110 * 16)
            painter.drawArc(QRectF(*p(-.12, -.4), *p(.46, .4)), -50 * 16, 100 * 16)
        else:
            _lines(painter, [p(.16, -.14), p(.4, .16)])
            _lines(painter, [p(.4, -.14), p(.16, .16)])
    elif name == "more":
        painter.setBrush(QColor(color))
        for dx in (-.24, 0, .24):
            painter.drawEllipse(QRectF(*p(dx - .06, -.06), *p(dx + .06, .06)))
    elif name == "edit":
        _lines(painter, [p(-.3, .3), p(-.2, .07), p(.2, -.33), p(.33, -.2),
                         p(-.07, .2), p(-.3, .3)])
    elif name == "trash":
        _lines(painter, [p(-.32, -.24), p(.32, -.24)])
        _lines(painter, [p(-.13, -.36), p(.13, -.36)])
        _lines(painter, [p(-.24, -.24), p(-.18, .36), p(.18, .36), p(.24, -.24)])
    elif name == "pin":
        painter.drawEllipse(QRectF(*p(-.24, -.38), *p(.24, .1)))
        _lines(painter, [p(0, .1), p(0, .42)])
    elif name == "flame":
        painter.setBrush(QColor(color))
        _lines(painter, [p(0, -.44), p(.2, -.1), p(.28, .12), p(.1, .4),
                         p(-.14, .4), p(-.28, .1), p(-.1, -.14), p(-.04, .06)],
               close=True)
    elif name == "sort":
        _lines(painter, [p(-.28, -.22), p(.28, -.22)])
        _lines(painter, [p(-.18, 0), p(.18, 0)])
        _lines(painter, [p(-.08, .22), p(.08, .22)])
    elif name == "folder":
        _lines(painter, [p(-.36, -.26), p(-.08, -.26), p(.02, -.14), p(.36, -.14),
                         p(.36, .3), p(-.36, .3)], close=True)
    else:                                   # a small dot keeps unknown names visible
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(*p(-.1, -.1), *p(.1, .1)))


def glyph_pixmap(name: str, size: int, color: str) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    paint(painter, name, size, color)
    painter.end()
    return pixmap


def pixmap(name: str, color: str = "text", size: int = 18) -> QPixmap:
    """The pack's PNG for ``name`` when installed, otherwise the painted glyph."""
    asset_name = _ASSET_NAMES.get(name)
    if asset_name and (ASSET_DIR / asset_name).is_file():
        result = asset_pixmap(asset_name, color, size)
        if not result.isNull():
            return result
    return glyph_pixmap(name, max(8, theme.px(size)), theme.t(color))


def icon(name: str, color: str = "text", size: int = 18) -> QIcon:
    asset_name = _ASSET_NAMES.get(name)
    if asset_name and (ASSET_DIR / asset_name).is_file():
        return QIcon(asset_pixmap(asset_name, color, size))
    return QIcon(glyph_pixmap(name, max(8, theme.px(size)), theme.t(color)))


def asset_pixmap(filename: str, color: str = "text", size: int = 18) -> QPixmap:
    """Load and tint a transparent PNG from the installed AuraPlan icon pack."""
    source = QPixmap(str(ASSET_DIR / filename))
    target_size = max(8, theme.px(size))
    if source.isNull():
        return QPixmap()
    source = source.scaled(target_size, target_size, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    tinted = QPixmap(target_size, target_size)
    tinted.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tinted)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.drawPixmap((target_size - source.width()) // 2,
                       (target_size - source.height()) // 2, source)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QColor(theme.t(color)))
    painter.end()
    return tinted


def asset_icon(filename: str, color: str = "text", size: int = 18) -> QIcon:
    """Create a Qt icon from an image in the installed AuraPlan icon pack."""
    return QIcon(asset_pixmap(filename, color, size))


def app_icon() -> QIcon:
    """The application and window icon.

    The .ico carries every size Windows asks for (title bar, taskbar, Alt+Tab,
    large icons); the master PNG keeps the window icon sharp in a source run
    where the pack's .ico is absent. If the pack cannot be read at all, the
    brand plate is drawn instead so the window is never left unbranded.
    """
    result = QIcon()
    for name in ("main icon.ico", "main icon.png"):
        path = ASSET_DIR / name
        if path.is_file():
            result.addFile(str(path))
    if not result.isNull():
        return result
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#A5D6A7"))
        radius = max(2.0, size * 0.19)
        painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
        painter.setBrush(QColor("#173A1B"))
        painter.translate(size * 0.2, size * 0.2)
        paint(painter, "spark", size * 0.6, "#173A1B")
        painter.end()
        result.addPixmap(pixmap)
    return result


def qss_asset(filename: str, color: str = "text") -> str:
    """Return a path to a tinted asset for use inside a style sheet.

    Qt style sheets draw images as they are on disk, so a black arrow stays
    black in the dark theme. The small coloured copies are cached in the
    temporary folder, never in the project, and reused until the next colour.
    """
    key = (filename, color)
    cached = _QSS_FILES.get(key)
    if cached:
        return cached
    pixmap = asset_pixmap(filename, color, 64)
    if pixmap.isNull():
        return ""
    folder = Path(tempfile.gettempdir()) / "auraplan-icons"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        stem = Path(filename).stem.replace(" ", "-")
        target = folder / f"{stem}-{color.lstrip('#')}.png"
        if not pixmap.save(str(target), "PNG"):
            return ""
    except OSError:
        return ""
    _QSS_FILES[key] = target.as_posix()
    return _QSS_FILES[key]
