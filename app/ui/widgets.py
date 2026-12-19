"""Qt widget kit: cards, pills, segmented controls, rows, ring and toasts."""
from __future__ import annotations

import html

from PyQt6.QtCore import (QAbstractAnimation, QDate, QEasingCurve, QPropertyAnimation,
                          QRectF, QSize, Qt, QTimer, QVariantAnimation, pyqtSignal)
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QTextCharFormat
from PyQt6.QtWidgets import (QAbstractButton, QButtonGroup, QCalendarWidget, QDialog,
                             QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QSizePolicy, QTableView,
                             QVBoxLayout, QWidget)

import icons
import theme
from theme import px


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def label(text_value="", size="body", weight="normal", tone="text", *,
          wrap=False, parent=None) -> QLabel:
    widget = QLabel(text_value, parent)
    widget.setFont(theme.font(size, weight))
    widget.setProperty("tone", tone)
    widget.setObjectName(tone if tone in {"muted", "faint", "accent", "warn",
                                         "danger"} else "textlabel")
    if wrap:
        widget.setWordWrap(True)
    return widget


def hr(color="line") -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.t(color)};")
    return line


def set_card_fill(widget: QWidget, fill: str) -> None:
    widget.setProperty("cardFill", fill)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


# --------------------------------------------------------------------------
# surfaces
# --------------------------------------------------------------------------

class Card(QFrame):
    """A rounded surface; add children with ``Card.layout()``."""

    def __init__(self, parent=None, *, fill="surface", padding=18, spacing=8):
        super().__init__(parent)
        self.setObjectName("card")
        if fill != "surface":
            self.setProperty("cardFill", fill)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(px(padding), px(padding), px(padding), px(padding))
        self.body.setSpacing(px(spacing))


class ImageSlot(QFrame):
    """A flat placeholder block for illustrations (soft surface, fixed height)."""

    def __init__(self, parent=None, height=72, radius=10):
        super().__init__(parent)
        self.setObjectName("imageslot")
        self.setFixedHeight(px(height))
        self.setStyleSheet(f"background: {theme.t('surface_alt')};"
                           f"border-radius: {px(radius)}px;")


# --------------------------------------------------------------------------
# buttons
# --------------------------------------------------------------------------

_KIND_NAMES = {"primary": "pill_primary", "soft": "pill_soft", "ghost": "pill_ghost",
               "accent": "pill_accent", "danger": "pill_danger", "warn": "pill_warn"}
_INK = {"primary": "accent_ink", "soft": "text", "ghost": "muted",
        "accent": "accent", "danger": "danger", "warn": "warn"}


class PillButton(QPushButton):
    """Rounded button. ``kind`` selects the colour role."""

    def __init__(self, text_value="", *, kind="primary", icon_name=None, height=38,
                 size="emph", parent=None):
        super().__init__(text_value, parent)
        self.kind = kind
        self.setObjectName(_KIND_NAMES.get(kind, "pill_soft"))
        self.setFont(theme.font(size, "bold"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(px(height))
        # Qt can fall back to a square native button frame for borderless
        # QPushButtons. A local radius keeps the shared pill shape reliable;
        # palette colors and hover/pressed states remain in the global sheet.
        self.setStyleSheet(f"border-radius: {max(1, min(px(19), px(height) // 2))}px;")
        self.setMinimumWidth(px(36))
        if icon_name:
            self.setIcon(icons.icon(icon_name, _INK.get(kind, "text"), px(15)))
            self.setIconSize(QSize(px(15), px(15)))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)


class IconButton(PillButton):
    """Circular button holding only a glyph."""

    def __init__(self, glyph, *, kind="ghost", size=36, parent=None):
        super().__init__("", kind=kind, height=size, parent=parent)
        self.setFixedWidth(px(size))
        circle_kind = kind if kind in {"primary", "soft", "ghost"} else "soft"
        self.setObjectName(f"pill_circle_{circle_kind}")
        self.setStyleSheet(f"border-radius: {max(1, px(size) // 2)}px;")
        self.glyph = glyph
        self.setIcon(icons.icon(glyph, _INK.get(kind, "muted"), px(16)))
        self.setIconSize(QSize(px(16), px(16)))

    def set_glyph(self, glyph: str, tone: str | None = None) -> None:
        self.glyph = glyph
        self.setIcon(icons.icon(glyph, tone or _INK.get(self.kind, "muted"), px(16)))

    def set_asset(self, filename: str, tone: str | None = None) -> None:
        self.setIcon(icons.asset_icon(filename, tone or _INK.get(self.kind, "muted"), 18))


# --------------------------------------------------------------------------
# controls
# --------------------------------------------------------------------------

class Segmented(QFrame):
    """A row of mutually exclusive choices."""

    changed = pyqtSignal(str)

    def __init__(self, options, value=None, *, on_change=None, width=None,
                 height=34, parent=None):
        super().__init__(parent)
        self.setObjectName("segmented")
        self.options = list(options)
        self.value = value if value in self.options else self.options[0]
        self.on_change = on_change
        row = QHBoxLayout(self)
        row.setContentsMargins(px(3), px(3), px(3), px(3))
        row.setSpacing(px(2))
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons = []
        for option in self.options:
            button = QPushButton(option)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFont(theme.font("small", "bold"))
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setSizePolicy(QSizePolicy.Policy.Expanding,
                                 QSizePolicy.Policy.Preferred)
            button.setChecked(option == self.value)
            button.clicked.connect(lambda _checked, name=option: self._choose(name))
            self._group.addButton(button)
            row.addWidget(button, 1)
            self._buttons.append(button)
        self.setFixedHeight(px(height))
        if width is not None:
            self.setFixedWidth(px(width))
        else:
            self.setSizePolicy(QSizePolicy.Policy.Maximum,
                               QSizePolicy.Policy.Fixed)

    def _choose(self, value):
        try:
            from PyQt6 import sip
            if sip.isdeleted(self):
                return
        except Exception:
            pass
        if value == self.value:
            return
        self.value = value
        if self.on_change is not None:
            try:
                self.on_change(value)
            except RuntimeError:
                pass
        try:
            self.changed.emit(value)
        except RuntimeError:
            pass

    def set_value(self, value):
        if value in self.options and value != self.value:
            self.value = value
            self._buttons[self.options.index(value)].setChecked(True)


class Stepper(QFrame):
    """− value + numeric control."""

    changed = pyqtSignal(int)

    def __init__(self, value, *, step=15, minimum=15, maximum=720, on_change=None,
                 formatter=None, parent=None):
        super().__init__(parent)
        self.value = int(value)
        self.step = step
        self.minimum = minimum
        self.maximum = maximum
        self.on_change = on_change
        self.formatter = formatter or (lambda minutes: f"{minutes // 60}h {minutes % 60:02d}m"
                                       if minutes >= 60 else f"{minutes}m")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(2))
        self.minus = IconButton("minus", kind="soft", size=28)
        self.minus.clicked.connect(lambda: self.set(self.value - self.step))
        self.value_label = QLabel(self.formatter(self.value))
        self.value_label.setFont(theme.font("body", "bold"))
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value_label.setMinimumWidth(px(62))
        self.plus = IconButton("plus", kind="soft", size=28)
        self.plus.clicked.connect(lambda: self.set(self.value + self.step))
        row.addWidget(self.minus)
        row.addWidget(self.value_label)
        row.addWidget(self.plus)

    def restore(self, value):
        """Show ``value`` again without calling ``on_change`` or ``changed``.

        Used when the owner declined the change (for example the long-study-day
        confirmation was answered "No") and the control must go back.
        """
        value = max(self.minimum, min(self.maximum, int(value)))
        self.value = value
        try:
            from PyQt6 import sip
            deleted = sip.isdeleted(self.value_label)
        except Exception:
            deleted = False
        if not deleted:
            self.value_label.setText(self.formatter(value))

    def set(self, value):
        try:
            from PyQt6 import sip
            if sip.isdeleted(self):
                return
        except Exception:
            pass
        value = max(self.minimum, min(self.maximum, int(value)))
        if value == self.value:
            return
        self.value = value
        try:
            from PyQt6 import sip
            deleted = sip.isdeleted(self.value_label)
        except Exception:
            deleted = False
        if not deleted:
            self.value_label.setText(self.formatter(value))
        if self.on_change is not None:
            try:
                self.on_change(value)
            except RuntimeError:
                pass
        try:
            self.changed.emit(value)
        except RuntimeError:
            pass


class TextInput(QLineEdit):
    """Styled single-line field with an optional leading glyph."""

    def __init__(self, placeholder="", *, glyph=None, width=None, height=42,
                 size="body", parent=None):
        super().__init__(parent)
        self.setObjectName("textinput")
        self.setPlaceholderText(placeholder)
        self.setFont(theme.font(size))
        self.setFixedHeight(px(height))
        if width is not None:
            self.setFixedWidth(px(width))
        if glyph:
            self.addAction(icons.icon(glyph, "muted", px(15)),
                           QLineEdit.ActionPosition.LeadingPosition)
            self.setTextMargins(px(6), 0, 0, 0)
        else:
            self.setTextMargins(px(2), 0, 0, 0)

    def submit(self, callback):
        self.returnPressed.connect(callback)


class CheckButton(QAbstractButton):
    """Round completion toggle drawn with QPainter."""

    def __init__(self, done=False, *, size=22, parent=None):
        super().__init__(parent)
        self.done = bool(done)
        self._size = px(size)
        self.setFixedSize(self._size, self._size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_done(self, value):
        self.done = bool(value)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(1.5, 1.5, self._size - 3, self._size - 3)
        if self.done:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.t("accent")))
            painter.drawEllipse(rect)
            painter.translate(self._size / 2 - self._size * 0.31,
                              self._size / 2 - self._size * 0.31)
            icons.paint(painter, "check", self._size * 0.62, theme.t("accent_ink"))
        else:
            pen = QPen(QColor(theme.t("accent_mid" if self.underMouse()
                                  else "line_strong")))
            pen.setWidthF(1.6)
            painter.setPen(pen)
            painter.setBrush(QColor(theme.t("accent_soft"))
                             if self.underMouse() else Qt.BrushStyle.NoBrush)
            painter.drawEllipse(rect)
        if self.hasFocus():
            focus_pen = QPen(QColor(theme.t("accent_mid")))
            focus_pen.setWidthF(2)
            painter.setPen(focus_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(0.5, 0.5, self._size - 1, self._size - 1))
        painter.end()


class ConfirmDialog(QDialog):
    """A small decision sheet drawn with the app's own widgets.

    ``QMessageBox`` brought a platform icon and native buttons that did not
    match AuraPlan, so a destructive-yet-reversible decision (like a very long
    study day) is asked with the same pills and type as the rest of the app.
    """

    def __init__(self, parent, title, message, *, detail=None, confirm="Continue",
                 cancel="Cancel", icon_name="warning.png", tone="warn"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(px(380))
        self.setMaximumWidth(px(460))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(px(22), px(22), px(22), px(18))
        outer.setSpacing(px(14))
        head = QHBoxLayout()
        head.setSpacing(px(12))
        mark = QLabel()
        pixmap = icons.asset_pixmap(icon_name, tone, 22)
        if not pixmap.isNull():
            mark.setPixmap(pixmap)
            mark.setFixedSize(px(22), px(22))
        head.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(px(4))
        # Ignored width policy lets each label take the dialog's width and wrap
        # instead of forcing the dialog to the single-line text width.
        for widget in [label(title, "lead", "bold", wrap=True),
                       label(message, "body", tone="muted", wrap=True)]:
            widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            copy.addWidget(widget)
        if detail:
            extra = label(detail, "small", tone="faint", wrap=True)
            extra.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            copy.addWidget(extra)
        head.addLayout(copy, 1)
        outer.addLayout(head)
        actions = QHBoxLayout()
        actions.setSpacing(px(8))
        actions.addStretch(1)
        cancel_button = PillButton(cancel, kind="ghost", height=38)
        cancel_button.clicked.connect(self.reject)
        actions.addWidget(cancel_button)
        self.confirm_button = PillButton(confirm, kind="primary", height=38)
        self.confirm_button.setDefault(True)
        self.confirm_button.clicked.connect(self.accept)
        actions.addWidget(self.confirm_button)
        outer.addLayout(actions)
        cancel_button.setFocus()


class MiniCalendar(QFrame):
    """A month grid with its own navigation row.

    Qt's built-in navigation bar keeps the arrows at the far edges and paints
    them with the palette, which made them invisible until hovered in both
    themes. Owning the header also lets the pack's arrow artwork sit next to
    the month name instead of at the window corners.
    """

    selectionChanged = pyqtSignal()

    def __init__(self, selected, *, width=300, height=252, parent=None):
        super().__init__(parent)
        self.setObjectName("minicalendar")
        column = QVBoxLayout(self)
        column.setContentsMargins(px(8), px(6), px(8), px(4))
        column.setSpacing(px(2))

        header = QHBoxLayout()
        header.setSpacing(px(2))
        header.addStretch(1)
        self.previous = IconButton("chevron_left", kind="ghost", size=28)
        self.previous.setToolTip("Previous month")
        self.next = IconButton("chevron_right", kind="ghost", size=28)
        self.next.setToolTip("Next month")
        self.month = label("", "small", "bold", "muted")
        self.month.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.month.setMinimumWidth(px(104))
        header.addWidget(self.previous)
        header.addWidget(self.month)
        header.addWidget(self.next)
        header.addStretch(1)
        column.addLayout(header)

        self.view = QCalendarWidget()
        self.view.setObjectName("minicalendargrid")
        self.view.setGridVisible(False)
        self.view.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.view.setHorizontalHeaderFormat(
            QCalendarWidget.HorizontalHeaderFormat.SingleLetterDayNames)
        self.view.setNavigationBarVisible(False)
        self.view.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        # Qt colours weekends with a fixed dark red, which is unreadable on the
        # dark theme. Use the palette's danger tone so both themes stay legible.
        weekend = QTextCharFormat()
        weekend.setForeground(QColor(theme.t("danger")))
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.view.setWeekdayTextFormat(day, weekend)
        self.view.setSelectedDate(selected)
        self.view.setFont(theme.font("small"))
        column.addWidget(self.view, 1)

        self.setFixedSize(px(width), px(height))
        table = self.view.findChild(QTableView, "qt_calendar_calendarview")
        if table is not None:
            table.setMouseTracking(True)
            table.viewport().setMouseTracking(True)
            table.setCursor(Qt.CursorShape.PointingHandCursor)
            table.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.previous.clicked.connect(self.view.showPreviousMonth)
        self.next.clicked.connect(self.view.showNextMonth)
        self.view.currentPageChanged.connect(self._sync_month)
        self.view.selectionChanged.connect(self.selectionChanged.emit)
        self._sync_month()

    def _sync_month(self, *_args):
        # PyQt6 does not expose QCalendarWidget.currentPage(); the shown month
        # and year are the supported accessors.
        page = QDate(self.view.yearShown(), self.view.monthShown(), 1)
        self.month.setText(page.toString("MMMM yyyy"))

    def selected(self):
        return self.view.selectedDate().toPyDate()

    def selectedDate(self):
        return self.view.selectedDate()

    def setSelectedDate(self, value):
        self.view.setSelectedDate(value)

    def setDateRange(self, minimum, maximum):
        self.view.setDateRange(minimum, maximum)


# --------------------------------------------------------------------------
# task row
# --------------------------------------------------------------------------

class TaskRow(QFrame):
    """One task line: completion toggle, title, meta, open-on-click."""

    opened = pyqtSignal(object)
    toggled = pyqtSignal(object)

    def __init__(self, task, *, meta="", when="", parent=None):
        super().__init__(parent)
        self.task = task
        self._full_title = str(task.title or "")
        self.setObjectName("taskrow")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"Open task {task.title}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(px(66))
        row = QHBoxLayout(self)
        row.setContentsMargins(px(16), px(8), px(16), px(8))
        row.setSpacing(px(12))
        done = str(task.status).casefold() in {"completed", "cancelled"}
        self.check = CheckButton(done)
        self.check.setAccessibleName(
            f"Mark {task.title} as {'incomplete' if done else 'complete'}")
        self.check.clicked.connect(lambda: self.toggled.emit(self.task))
        row.addWidget(self.check, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(px(2))
        self.title = QLabel()
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.title.setFont(theme.font("emph", "bold"))
        ink = QColor(theme.t("muted") if done else theme.t("text"))
        self.title.setStyleSheet(f"color: {ink.name()}; background: transparent;")
        if done:
            font = self.title.font()
            font.setStrikeOut(True)
            self.title.setFont(font)
        self.title.setText(self._elide(self._full_title, px(420)))
        self.title.setToolTip(self._full_title)
        copy.addWidget(self.title)
        self.meta = label(meta, "small", tone="faint")
        self.meta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        copy.addWidget(self.meta)
        row.addLayout(copy, 1)
        if when:
            self.when = label(when, "small", "bold", "muted")
            self.when.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            row.addWidget(self.when, 0, Qt.AlignmentFlag.AlignVCenter)
        edit = QLabel()
        edit.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        edit.setPixmap(icons.pixmap("edit", "faint", 14))
        row.addWidget(edit, 0, Qt.AlignmentFlag.AlignVCenter)
        self._update_title()

    @staticmethod
    def _elide(text_value, width):
        metrics = QFontMetrics(theme.font("emph", "bold"))
        return metrics.elidedText(str(text_value or ""), Qt.TextElideMode.ElideRight, width)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self.task)
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_title()

    def _update_title(self):
        if not hasattr(self, "title"):
            return
        reserved = px(112)
        if hasattr(self, "when"):
            reserved += self.when.sizeHint().width() + px(12)
        available = max(px(60), self.width() - reserved)
        self.title.setText(self._elide(self._full_title, available))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.opened.emit(self.task)
            event.accept()
            return
        super().keyPressEvent(event)


class TaskTile(QFrame):
    """A compact grid card that opens a task or toggles its completion."""

    opened = pyqtSignal(object)
    toggled = pyqtSignal(object)

    def __init__(self, task, *, meta="", when="", parent=None):
        super().__init__(parent)
        self.task = task
        self.setObjectName("tasktile")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"Open task {task.title}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(px(164))
        done = str(task.status).casefold() in {"completed", "cancelled"}
        body = QVBoxLayout(self)
        body.setContentsMargins(px(15), px(14), px(15), px(14))
        body.setSpacing(px(8))
        top = QHBoxLayout()
        top.addWidget(label("COMPLETED" if done else "TASK", "micro", "bold",
                            "faint" if done else "accent"), 1)
        self.check = CheckButton(done)
        self.check.setAccessibleName(
            f"Mark {task.title} as {'incomplete' if done else 'complete'}")
        self.check.clicked.connect(lambda: self.toggled.emit(self.task))
        top.addWidget(self.check)
        body.addLayout(top)

        self.title = QLabel(str(task.title or ""))
        self.title.setWordWrap(True)
        self.title.setFont(theme.font("emph", "bold"))
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if done:
            font = self.title.font()
            font.setStrikeOut(True)
            self.title.setFont(font)
            self.title.setStyleSheet(f"color: {theme.t('muted')}; background: transparent;")
        body.addWidget(self.title)

        self.meta = label(meta, "small", tone="faint", wrap=True)
        self.meta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        body.addWidget(self.meta, 1)
        if when:
            self.when = label(when, "small", "bold", "muted", wrap=True)
            self.when.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            body.addWidget(self.when)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self.task)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.opened.emit(self.task)
            event.accept()
            return
        super().keyPressEvent(event)


# --------------------------------------------------------------------------
# data displays
# --------------------------------------------------------------------------

class Ring(QWidget):
    """Progress ring with a headline and caption in the middle."""

    def __init__(self, size=150, thickness=10, parent=None):
        super().__init__(parent)
        self._size = px(size)
        self._thickness = px(thickness)
        self.setFixedSize(self._size, self._size)
        self.fraction = 0.0
        self.headline = ""
        self.caption = ""
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(900)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._tick)

    def set_data(self, fraction, headline=None, caption=None, *, animate=True):
        fraction = max(0.0, min(1.0, float(fraction or 0)))
        if headline is not None:
            self.headline = headline
        if caption is not None:
            self.caption = caption
        if not animate:
            self.fraction = fraction
            self.update()
            return
        self._animation.stop()
        self._animation.setStartValue(self.fraction)
        self._animation.setEndValue(fraction)
        self._animation.start()

    def _tick(self, value):
        self.fraction = float(value)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        inset = self._thickness / 2 + px(2)
        rect = QRectF(inset, inset, self._size - inset * 2, self._size - inset * 2)
        pen = QPen(QColor(theme.t("track")))
        pen.setWidthF(self._thickness)
        painter.setPen(pen)
        painter.drawArc(rect, 0, 360 * 16)
        pen.setColor(QColor(theme.t("accent")))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, 90 * 16, -int(359.9 * 16 * self.fraction))
        painter.setPen(QColor(theme.t("text")))
        headline_font = theme.font("title", "bold")
        headline_font.setPointSizeF(headline_font.pointSizeF() * 0.92)
        painter.setFont(headline_font)
        painter.drawText(self.rect().adjusted(0, -px(10), 0, -px(10)),
                         Qt.AlignmentFlag.AlignCenter, self.headline)
        painter.setFont(theme.font("small"))
        painter.setPen(QColor(theme.t("muted")))
        painter.drawText(self.rect().adjusted(0, px(24), 0, px(24)),
                         Qt.AlignmentFlag.AlignCenter, self.caption)
        painter.end()


class Meter(QWidget):
    """Rounded bar, vertical or horizontal, with an optional animation."""

    def __init__(self, *, vertical=True, thickness=8, length=54, parent=None):
        super().__init__(parent)
        self.vertical = vertical
        self.thickness = px(thickness)
        self.length = px(length)
        if vertical:
            self.setFixedSize(self.thickness, self.length)
        else:
            self.setFixedHeight(self.thickness)
            self.setMinimumWidth(px(80))
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.fraction = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(600)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._tick)

    def set_fraction(self, value, *, animate=True):
        value = max(0.0, min(1.0, float(value or 0)))
        if not animate:
            self.fraction = value
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self.fraction)
        self._anim.setEndValue(value)
        self._anim.start()

    def _tick(self, value):
        self.fraction = float(value)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.t("track")))
        width, height = self.width(), self.height()
        # A capsule needs a radius of half its *shorter* side. Using half the
        # height on a tall 8×54 meter turned the track into an oval.
        radius = min(width, height) / 2
        painter.drawRoundedRect(QRectF(0, 0, width, height), radius, radius)
        # No fill at all for zero: a minimum-size nub read as a real value.
        if self.fraction > 0:
            painter.setBrush(QColor(theme.t("accent")))
            if self.vertical:
                used = max(2.0, height * self.fraction)
                painter.drawRoundedRect(QRectF(width - self.thickness, height - used,
                                               self.thickness, used),
                                        self.thickness / 2, self.thickness / 2)
            else:
                used = max(2.0, width * self.fraction)
                painter.drawRoundedRect(QRectF(0, 0, used, height), height / 2, height / 2)
        painter.end()


class BarChart(QWidget):
    """Minutes-per-day bars with a baseline and value labels."""

    def __init__(self, *, height=136, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(px(height))
        self.setFixedHeight(px(height))
        self.days: list[str] = []
        self.values: list[int] = []

    def set_data(self, days, values):
        self.days = list(days)
        self.values = [int(value or 0) for value in values]
        self.update()

    def paintEvent(self, _event):
        if not self.values:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(theme.font("micro", "bold"))
        metrics = painter.fontMetrics()
        peak = max(self.values + [1])
        count = len(self.values)
        slot = self.width() / max(1, count)
        bar_width = min(px(26), slot * 0.46)
        base = self.height() - px(20)
        top = px(16)
        span = base - top
        for index, minutes in enumerate(self.values):
            centre = slot * index + slot / 2
            fraction = minutes / peak
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.t("track")))
            painter.drawRoundedRect(
                QRectF(centre - bar_width / 2, top, bar_width, span),
                bar_width / 2, bar_width / 2)
            height = max(px(3), span * fraction)
            painter.setBrush(QColor(theme.t("accent") if minutes else theme.t("line_strong")))
            painter.drawRoundedRect(
                QRectF(centre - bar_width / 2, base - height, bar_width, height),
                bar_width / 2, bar_width / 2)
            painter.setPen(QColor(theme.t("faint")))
            painter.drawText(QRectF(centre - slot / 2, base + px(2), slot, px(16)),
                             Qt.AlignmentFlag.AlignCenter, self.days[index])
            if minutes:
                painter.setPen(QColor(theme.t("muted")))
                painter.drawText(QRectF(centre - slot / 2, base - height - px(17),
                                        slot, px(16)),
                                 Qt.AlignmentFlag.AlignCenter, str(minutes))
        painter.end()


class HBar(QWidget):
    """Horizontal labelled progress row (used by the review hours list)."""

    def __init__(self, fraction, width=320, parent=None):
        super().__init__(parent)
        self.fraction = max(0.0, min(1.0, float(fraction or 0)))
        self.setFixedHeight(px(10))
        self.setMinimumWidth(px(width))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.t("track")))
        painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 4, 4)
        if self.fraction > 0:
            painter.setBrush(QColor(theme.t("accent")))
            painter.drawRoundedRect(QRectF(0, 0, max(4.0, self.width() * self.fraction),
                                           self.height()), 4, 4)
        painter.end()


# --------------------------------------------------------------------------
# toasts
# --------------------------------------------------------------------------

class Toasts:
    """One transient message near the bottom of its host widget."""

    def __init__(self, host):
        self.host = host
        self.widget = None
        self.reduce_motion = False
        self._timer = QTimer(host)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show(self, message, *, kind="info", duration=2600):
        self.hide()
        plain = str(message)
        text = plain
        if kind in {"warn", "error"}:
            mark = icons.qss_asset("warning.png", "danger" if kind == "error" else "warn")
            if mark:
                side = px(15)
                text = (f'<img src="{mark}" width="{side}" height="{side}"> '
                        f'{html.escape(str(message))}')
        widget = QLabel(text, self.host)
        widget.setObjectName("toast")
        widget.setProperty("kind", kind)
        widget.setFont(theme.font("body", "bold"))
        widget.setWordWrap(True)
        widget.setMaximumWidth(px(520))
        # Measure the single line with real styling, then allow wrapping. A
        # word-wrapped label reports a tiny width hint, so "Session saved ·
        # 2 min" used to break in two and the box shrank around it.
        widget.setWordWrap(False)
        widget.adjustSize()
        self._desired = widget.width()
        widget.setWordWrap(True)
        self.widget = widget
        self._place()
        widget.show()
        widget.raise_()
        if not self.reduce_motion:
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
            self._fade = QPropertyAnimation(effect, b"opacity", widget)
            self._fade.setDuration(220)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
        self._timer.start(duration)

    def _place(self):
        widget = self.widget
        if widget is None:
            return
        limit = min(px(520), max(px(160), self.host.width() - px(24)))
        width = min(limit, max(px(120), self._desired))
        height = widget.heightForWidth(width)
        if height <= 0:
            height = widget.sizeHint().height()
        x = max(0, (self.host.width() - width) // 2)
        y = max(0, self.host.height() - height - px(28))
        widget.setGeometry(x, y, width, height)

    def set_reduce_motion(self, value):
        self.reduce_motion = bool(value)
        if self.reduce_motion and self.widget is not None:
            animation = getattr(self, "_fade", None)
            if animation is not None and animation.state() == QAbstractAnimation.State.Running:
                animation.stop()
                effect = self.widget.graphicsEffect()
                if isinstance(effect, QGraphicsOpacityEffect):
                    effect.setOpacity(1.0)

    def hide(self):
        if self.widget is not None:
            # deleteLater alone leaves the old toast painted over the new one
            # until the event loop returns; hide it first.
            self.widget.hide()
            self.widget.deleteLater()
            self.widget = None

    def reposition(self):
        self._place()
