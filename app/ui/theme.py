"""Palettes, fonts and the Qt stylesheet for AuraPlan.

Every colour and type size lives here so a theme switch or an interface-scale
change is a re-apply of one stylesheet, not a rebuild of hand-drawn canvases.
Qt already handles the operating system's DPI scaling; the Interface scale
setting applies an extra zoom on top of it for demonstration and testing.
"""
from __future__ import annotations

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

import preferences

KEY = "interface_scale"
CHOICES = ("Auto", "100%", "125%", "150%", "200%")

PALETTES = {
    "dark": {
        # Neutral charcoal surfaces with a restrained mint accent keep long
        # study sessions comfortable while retaining the product's green cue.
        "bg": "#151719", "rail": "#191C1F", "surface": "#202427",
        "surface_alt": "#292E32", "line": "#353B40", "line_strong": "#505960",
        "text": "#F1F3F4", "muted": "#C0C7CC", "faint": "#929CA3",
        "accent": "#9BCDB0", "accent_mid": "#82B99A",
        "accent_soft": "#2D4036", "accent_ink": "#17221B",
        "danger": "#F29A91", "danger_soft": "#452B2B", "warn": "#F29A91",
        "warn_soft": "#452B2B", "track": "#3B4247", "hover": "#30373A",
    },
    "light": {
        "bg": "#E8F5E9", "rail": "#F1F8F1", "surface": "#F7FBF7",
        "surface_alt": "#A5D6A7", "line": "#C1E0C2", "line_strong": "#8FC992",
        "text": "#173A1B", "muted": "#456B49", "faint": "#6F8C72",
        "accent": "#1B5E20", "accent_mid": "#66BB6A",
        "accent_soft": "#A5D6A7", "accent_ink": "#E8F5E9",
        "danger": "#A33E32", "danger_soft": "#F4E0D6", "warn": "#A33E32",
        "warn_soft": "#F4E0D6", "track": "#DCEBDC", "hover": "#D5EED6",
    },
}

SIZES = {"micro": 8.5, "small": 9.5, "body": 10.5, "emph": 11.5,
         "lead": 15.0, "title": 20.0, "display": 27.0}
_WEIGHTS = {"normal": QFont.Weight.Normal, "bold": QFont.Weight.DemiBold,
            "black": QFont.Weight.Bold}

_mode = "dark"
_ui_scale = 1.0


# --------------------------------------------------------------------------
# colours
# --------------------------------------------------------------------------

def t(key: str) -> str:
    """Colour for a palette key (``bg``, ``text``, ``accent`` …)."""
    palette = PALETTES.get(_mode, PALETTES["dark"])
    return palette.get(key, palette["text"])


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(channel)))) for channel in rgb)


def mix(first: str, second: str, amount: float) -> str:
    amount = max(0.0, min(1.0, amount))
    a, b = _rgb(first), _rgb(second)
    return _hex(a[i] + (b[i] - a[i]) * amount for i in range(3))


# --------------------------------------------------------------------------
# mode and scale
# --------------------------------------------------------------------------

def mode() -> str:
    return _mode


def set_mode(value: str) -> str:
    global _mode
    _mode = value if value in PALETTES else "dark"
    return _mode


def scale() -> float:
    return _ui_scale


def set_ui_scale(value: float) -> float:
    global _ui_scale
    _ui_scale = max(0.8, min(2.5, float(value)))
    return _ui_scale


def choice() -> str:
    saved = preferences.get(KEY, "Auto")
    return saved if saved in CHOICES else "Auto"


def resolve_choice(value: str) -> float:
    if value in CHOICES and value != "Auto":
        return int(value.rstrip("%")) / 100
    return 1.0


def set_choice(value: str) -> str:
    """Store the user's choice, apply it and return the stored label."""
    stored = value if value in CHOICES else "Auto"
    preferences.set_value(KEY, stored)
    set_ui_scale(resolve_choice(stored))
    return stored


def px(value: float) -> int:
    """A design measurement in interface pixels."""
    return int(round(float(value) * _ui_scale))


# --------------------------------------------------------------------------
# fonts and stylesheet
# --------------------------------------------------------------------------

def font(size: str = "body", weight: str = "normal") -> QFont:
    result = QFont("DM Sans", max(7, int(round(SIZES.get(size, 10.5) * _ui_scale))))
    result.setFamilies(["DM Sans", "Geist Sans", "Segoe UI", "sans-serif"])
    result.setWeight(_WEIGHTS.get(weight, QFont.Weight.Normal))
    result.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return result


def apply(app=None) -> None:
    target = app or QApplication.instance()
    if target is not None:
        target.setFont(font("body"))
        target.setStyleSheet(stylesheet())


def _spin_arrows(p, px) -> str:
    """Style sheet for spin-box arrows, drawn from the icon pack.

    Qt's default up/down buttons render as two narrow bars that do not match
    the rest of the interface. They are replaced with the pack's chevrons:
    left steps down and right steps up, on both the custom timer and the
    calendar's year field.
    """
    import icons

    left_arrow = icons.qss_asset("left-arrow.png", "muted")
    right_arrow = icons.qss_asset("right-arrow.png", "muted")
    if not left_arrow or not right_arrow:
        return ""
    side = max(16, px(24))
    glyph = max(9, px(12))
    return f"""
    QSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: center right;
                           width: {side}px; height: {side}px; border: none;
                           background: transparent; margin: 0 {px(3)}px 0 0; }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
        background: {p['hover']}; border-radius: {px(11)}px; }}
    QSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: center left;
                             width: {side}px; height: {side}px; border: none;
                             background: transparent; margin: 0 0 0 {px(3)}px; }}
    QSpinBox::up-arrow {{ image: url("{right_arrow}");
                          width: {glyph}px; height: {glyph}px; }}
    QSpinBox::down-arrow {{ image: url("{left_arrow}");
                            width: {glyph}px; height: {glyph}px; }}
    """


def stylesheet() -> str:
    """The whole look of the app in one Qt style sheet."""
    p = {key: t(key) for key in PALETTES[_mode]}
    radius = px(14)
    small_radius = px(13)
    spin_arrows = _spin_arrows(p, px)
    return f"""
    QWidget {{ color: {p['text']}; font-family: "DM Sans", "Geist Sans", "Segoe UI", sans-serif;
               font-size: {SIZES['body'] * _ui_scale:.1f}pt; }}
    QMainWindow, QWidget#root, QWidget#pagebody, QScrollArea, QScrollArea > QWidget > QWidget,
    QStackedWidget {{ background: {p['bg']}; }}
    QFrame#rail {{ background: {p['rail']}; border: none; }}
    QFrame#imageslot {{ background: {p['surface_alt']}; border-radius: {small_radius}px; }}
    QLabel {{ background: transparent; }}
    QWidget {{ border-radius: {radius}px; }}
    QPushButton {{ border-radius: {px(18)}px; }}
    QPushButton:hover {{ border-color: {p['line_strong']}; }}
    QPushButton:pressed {{ padding-top: {px(1)}px; }}
    QPushButton:disabled {{ background: {p['surface_alt']}; }}
    QLineEdit, QTextEdit, QPlainTextEdit {{ border-radius: {px(14)}px; }}
    QFrame {{ border-radius: {radius}px; }}
    QDialog, QMessageBox {{ border-radius: {px(20)}px; }}
    QScrollArea {{ border-radius: {px(16)}px; }}
    QCalendarWidget {{ border-radius: {px(16)}px; }}
    QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover {{ border-color: {p['line_strong']}; }}
    QLabel#muted {{ color: {p['muted']}; }}
    QLabel#faint {{ color: {p['faint']}; }}
    QLabel#accent {{ color: {p['accent']}; }}
    QLabel#warn {{ color: {p['warn']}; }}
    QLabel#danger {{ color: {p['danger']}; }}
    QToolTip {{ background: {p['surface_alt']}; color: {p['text']}; border: 1px solid {p['line']};
                padding: {px(6)}px {px(8)}px; }}

    QFrame#card {{ background: {p['surface']}; border: 1px solid {p['line']};
                   border-radius: {radius}px; }}
    QFrame#card[cardFill="alt"] {{ background: {p['surface_alt']}; border: none; }}
    QFrame#card[cardFill="accent"] {{ background: {p['accent_soft']}; border: none; }}
    QFrame#card[cardFill="warn"] {{ background: {p['warn_soft']}; border: none; }}
    QFrame#card[cardFill="ghost"] {{ background: transparent; border: 1px solid {p['line']}; }}
    QFrame#card[cardFill="plain"] {{ background: {p['surface']}; border: none; }}

    QFrame#taskrow {{ background: {p['surface']}; border: 1px solid {p['line']};
                      border-radius: {px(16)}px; }}
    QFrame#taskrow:hover {{ border-color: {p['line_strong']}; background: {p['hover']}; }}
    QFrame#taskrow:focus {{ border-color: {p['accent']}; }}

    QFrame#tasktile {{ background: {p['surface']}; border: 1px solid {p['line']};
                       border-radius: {px(18)}px; }}
    QFrame#tasktile:hover {{ border-color: {p['line_strong']}; background: {p['hover']}; }}
    QFrame#tasktile:focus {{ border-color: {p['accent']}; }}
    QFrame#quicktools {{ background: {p['surface']}; border: 1px solid {p['line']};
                         border-radius: {px(18)}px; }}
    QSpinBox#timerMinutes {{ background: {p['surface_alt']}; color: {p['text']};
                             border: 1px solid {p['line_strong']};
                             border-radius: {px(14)}px; padding: 0 {px(28)}px; }}

    QPushButton#pill_primary {{ background: {p['accent']}; color: {p['accent_ink']};
                                border: none; border-radius: {px(19)}px;
                                padding: 0 {px(18)}px; }}
    QPushButton#pill_primary:hover {{ background: {mix(p['accent'], '#ffffff', 0.15)}; }}
    QPushButton#pill_primary:pressed {{ background: {mix(p['accent'], '#000000', 0.12)}; }}
    QPushButton#pill_soft {{ background: {p['surface_alt']}; color: {p['text']};
                             border: none; border-radius: {px(19)}px; padding: 0 {px(14)}px; }}
    QPushButton#pill_soft:hover {{ background: {mix(p['surface_alt'], p['text'], 0.08)}; }}
    QPushButton#pill_ghost {{ background: transparent; color: {p['muted']};
                              border: 1px solid {p['line']}; border-radius: {px(19)}px;
                              padding: 0 {px(14)}px; }}
    QPushButton#pill_ghost:hover {{ background: {p['surface_alt']}; color: {p['text']}; }}
    QPushButton#pill_accent {{ background: {p['accent_soft']}; color: {p['accent']};
                               border: none; border-radius: {px(19)}px; padding: 0 {px(14)}px; }}
    QPushButton#pill_accent:hover {{ background: {mix(p['accent_soft'], p['accent'], 0.16)}; }}
    QPushButton#pill_danger {{ background: {p['danger_soft']}; color: {p['danger']};
                               border: none; border-radius: {px(19)}px; padding: 0 {px(14)}px; }}
    QPushButton#pill_danger:hover {{ background: {mix(p['danger_soft'], p['danger'], 0.13)}; }}
    QPushButton#pill_danger:pressed {{ background: {mix(p['danger_soft'], p['danger'], 0.23)}; }}
    QPushButton#pill_warn {{ background: {mix(p['warn_soft'], p['warn'], 0.22)};
                             color: {p['warn']};
                             border: none; border-radius: {px(19)}px; padding: 0 {px(12)}px; }}
    QPushButton#pill_warn:hover {{ background: {mix(p['warn_soft'], p['warn'], 0.32)}; }}
    QPushButton#pill_warn:pressed {{ background: {mix(p['warn_soft'], p['warn'], 0.42)}; }}
    QPushButton#pill_icon {{ background: transparent; border: none; border-radius: 999px; }}
    QPushButton#pill_icon:hover {{ background: {p['surface_alt']}; }}
    QPushButton#pill_circle_primary {{ background: {p['accent']}; color: {p['accent_ink']};
        border: none; border-radius: 999px; }}
    QPushButton#pill_circle_primary:hover {{ background: {mix(p['accent'], '#ffffff', 0.12)}; }}
    QPushButton#pill_circle_primary:pressed {{ background: {mix(p['accent'], '#000000', 0.14)}; }}
    QPushButton#pill_circle_soft {{ background: {p['surface_alt']}; color: {p['text']};
        border: none; border-radius: 999px; }}
    QPushButton#pill_circle_soft:hover {{ background: {mix(p['surface_alt'], p['text'], 0.1)}; }}
    QPushButton#pill_circle_soft:pressed {{ background: {mix(p['surface_alt'], p['text'], 0.17)}; }}
    QPushButton#pill_circle_ghost {{ background: transparent; color: {p['muted']};
        border: 1px solid {p['line']}; border-radius: 999px; }}
    QPushButton#pill_circle_ghost:hover {{ background: {p['surface_alt']}; color: {p['text']}; }}
    QPushButton#pill_circle_ghost:pressed {{ background: {p['hover']}; }}
    QPushButton:disabled {{ color: {p['faint']}; }}
    QPushButton#pill_primary:focus, QPushButton#pill_soft:focus,
    QPushButton#pill_ghost:focus, QPushButton#pill_accent:focus,
    QPushButton#pill_danger:focus, QPushButton#pill_warn:focus,
    QPushButton#pill_icon:focus, QPushButton#pill_circle_primary:focus,
    QPushButton#pill_circle_soft:focus, QPushButton#pill_circle_ghost:focus,
    QPushButton#chip:focus,
    QPushButton#nav:focus, QPushButton#segment:focus {{
        border: 2px solid {p['accent_mid']};
    }}

    QPushButton#nav {{ background: transparent; color: {p['muted']}; border: none;
                       border-radius: {px(16)}px; padding: 0 {px(12)}px; text-align: left; }}
    QPushButton#nav:hover {{ background: {p['hover']}; color: {p['text']}; }}
    QPushButton#nav:pressed {{ background: {mix(p['hover'], p['accent'], 0.2)}; }}
    QPushButton#nav:checked {{ background: {p['accent_soft']}; color: {p['accent']}; }}

    QPushButton#chip {{ background: transparent; color: {p['muted']}; border: 1px solid {p['line']};
                        border-radius: {px(16)}px; padding: {px(6)}px {px(10)}px; }}
    QPushButton#chip:hover {{ color: {p['text']}; border-color: {p['line_strong']};
                              background: {p['hover']}; }}
    QPushButton#chip:pressed {{ background: {mix(p['hover'], p['accent'], 0.18)}; }}
    QPushButton#chip:checked {{ background: {p['accent_soft']}; color: {p['accent']};
                                border-color: {p['accent']}; }}
    QPushButton#chip[dense="true"] {{ border-radius: {px(13)}px; }}

    QPushButton#segment {{ background: transparent; color: {p['muted']}; border: none;
                           border-radius: {px(15)}px; padding: 0 {px(10)}px; }}
    QPushButton#segment:hover {{ color: {p['text']}; background: {p['hover']}; }}
    QPushButton#segment:pressed {{ background: {mix(p['hover'], p['accent'], 0.2)}; }}
    QPushButton#segment:checked {{ background: {mix(p['surface_alt'], p['accent'], 0.22)};
                                   color: {p['accent']}; }}

    QFrame#segmented {{ background: {p['surface_alt']}; border: none;
                        border-radius: {px(14)}px; }}

    QLineEdit#textinput, QLineEdit#plain {{ background: {p['surface_alt']}; color: {p['text']};
                        border: 1px solid {p['line_strong']}; border-radius: {px(15)}px;
                        padding: 0 {px(12)}px; selection-background-color: {p['accent']}; }}
    QLineEdit#textinput:focus, QLineEdit#plain:focus {{ border-color: {p['accent']}; }}
    QTextEdit#notes {{ background: {p['surface']}; color: {p['text']}; border: none;
                       padding: {px(6)}px; selection-background-color: {p['accent']}; }}

    QScrollArea {{ border: none; }}
    QScrollBar:vertical {{ background: transparent; width: {px(10)}px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {p['line_strong']}; border-radius: {px(8)}px;
                                   min-height: {px(30)}px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['muted']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

    QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {p['surface']}; }}
    QCalendarWidget QToolButton {{ color: {p['text']}; background: transparent;
                                   border: none; border-radius: {px(14)}px;
                                   padding: {px(4)}px {px(8)}px; }}
    QCalendarWidget QToolButton:hover {{ background: {p['surface_alt']}; }}
    QCalendarWidget QAbstractItemView {{ background: {p['surface']}; color: {p['text']};
                        selection-background-color: {p['accent']};
                        selection-color: {p['accent_ink']}; border: none; outline: 0;
                        font-size: {SIZES['small'] * _ui_scale:.1f}pt; }}
    QCalendarWidget QAbstractItemView::item {{ border-radius: {px(12)}px; padding: {px(3)}px; }}
    QCalendarWidget QAbstractItemView::item:hover {{ background: {p['hover']}; color: {p['text']}; }}
    QCalendarWidget QAbstractItemView::item:selected {{ background: {p['accent']};
                                                       color: {p['accent_ink']}; }}
    QCalendarWidget QTableView#qt_calendar_calendarview::item:hover {{
        background: {p['hover']}; color: {p['text']}; }}
    QCalendarWidget QTableView#qt_calendar_calendarview::item:selected {{
        background: {p['accent']}; color: {p['accent_ink']}; }}
    QCalendarWidget QSpinBox {{ background: {p['surface_alt']}; color: {p['text']};
                                border: 1px solid {p['line']}; border-radius: {px(10)}px;
                                padding: 0 {px(20)}px; }}
    {spin_arrows}

    QMenu {{ background: {p['surface']}; color: {p['text']};
             border: 1px solid {p['line']}; border-radius: {px(12)}px;
             padding: {px(4)}px; }}
    QMenu::item {{ padding: {px(6)}px {px(20)}px {px(6)}px {px(12)}px;
                   border-radius: {px(8)}px; }}
    QMenu::item:selected {{ background: {p['accent_soft']}; color: {p['accent']}; }}
    QMenu::item:disabled {{ color: {p['faint']}; }}
    QMenu::separator {{ height: 1px; background: {p['line']};
                        margin: {px(4)}px {px(8)}px; }}

    QDialog {{ background: {p['bg']}; }}
    QMessageBox {{ background: {p['surface']}; }}
    QMessageBox QLabel {{ color: {p['text']}; }}
    QLabel#toast {{ background: {p['surface']}; border: 1px solid {p['line']};
                    border-radius: {px(12)}px; padding: {px(10)}px {px(16)}px;
                    color: {p['text']}; }}
    QLabel#toast[kind="warn"] {{ border-color: {p['warn']}; }}
    QLabel#toast[kind="error"] {{ border-color: {p['danger']}; color: {p['danger']}; }}
    QLabel#toast[kind="success"] {{ border-color: {p['accent']}; }}
    """
