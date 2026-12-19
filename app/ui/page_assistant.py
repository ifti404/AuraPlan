"""Assistant screen: a living orb, spoken replies and typed commands."""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
                             QVBoxLayout, QWidget)

import theme
from PyQt6.QtCore import QSize
from page_base import label
from theme import px
import icons
from widgets import Card, IconButton, PillButton, TextInput
from voice_session import VoiceSession

CHIPS = ("What's next?", "What's due today?", "I have two hours")

STATE_TEXT = {"idle": "Ready when you are", "listening": "Listening…",
              "thinking": "Thinking…", "speaking": "Speaking…"}


class Orb(QWidget):
    """Painted orb: soft glow, breathing core and a listening waveform."""

    def __init__(self, parent=None, *, reduced_motion=False):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedSize(px(200), px(158))
        self.state = "idle"
        self.reduced_motion = bool(reduced_motion)
        self.phase = 0.0
        self.level = 0.0
        # The assistant's own artwork from the icon pack, tinted for the core.
        self._bubble = icons.asset_pixmap("ai voice bubble.png", "accent_ink", 36)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._advance)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.reduced_motion:
            self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def set_state(self, state):
        self.state = state
        if not self.reduced_motion and state == "listening" and not self._timer.isActive():
            self._timer.start()
        if self.reduced_motion:
            self.phase = 0.0
            self.level = {"listening": 1.0, "speaking": 0.4}.get(state, 0.14)
            self.update()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def set_reduce_motion(self, value):
        self.reduced_motion = bool(value)
        if self.reduced_motion:
            self._timer.stop()
            self.phase = 0.0
            self.level = {"listening": 1.0, "speaking": 0.4}.get(self.state, 0.14)
            self.update()
        elif self.isVisible():
            self._timer.start()

    def _advance(self):
        self.phase += 0.08
        target = 1.0 if self.state == "listening" else 0.4 if self.state == "speaking" else 0.14
        self.level += (target - self.level) * 0.1
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = self.width() / 2, self.height() / 2
        accent = QColor(theme.t("accent"))
        glow = QRadialGradient(QPointF(cx, cy), px(96))
        edge = QColor(accent)
        edge.setAlpha(0)
        start = QColor(accent)
        start.setAlpha(70)
        glow.setColorAt(0.0, start)
        glow.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(cx, cy), px(96), px(96))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        ring = QColor(theme.t("accent"))
        ring.setAlpha(150 if self.underMouse() else 90)
        painter.setPen(ring)
        radius = px(62) + px(4) * math.sin(self.phase) + self.level * px(9)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        core = px(33) + self.level * px(3) * (0.6 + 0.4 * math.sin(self.phase * 1.4))
        painter.drawEllipse(QPointF(cx, cy), core, core)
        if not self._bubble.isNull():
            painter.drawPixmap(int(cx - self._bubble.width() / 2),
                               int(cy - self._bubble.height() / 2), self._bubble)
        if self.state == "listening":
            halo = QColor(theme.t("accent"))
            halo.setAlpha(70 + int(50 * abs(math.sin(self.phase))))
            pen = QPen(halo)
            pen.setWidthF(px(3))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), px(80) + self.level * px(6),
                                px(80) + self.level * px(6))
        elif self.state == "thinking":
            pen = QPen(QColor(theme.t("accent")))
            pen.setWidthF(px(3))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            extent = int(-60 - 120 * (0.5 + 0.5 * math.sin(self.phase * 1.2)))
            painter.drawArc(QRectF(cx - px(47), cy - px(47), px(94), px(94)),
                            int(self.phase * 40 * 16), extent * 16)
        painter.end()


class AssistantPage(QWidget):
    """The orb, the conversation and the input stay in view; the thread scrolls."""

    @staticmethod
    def _alive(widget) -> bool:
        """False when Qt has already destroyed ``widget``'s C++ object."""
        try:
            from PyQt6 import sip
            return widget is not None and not sip.isdeleted(widget)
        except Exception:
            return widget is not None

    voice_started = pyqtSignal()
    voice_finished = pyqtSignal(str, object)
    voice_partial = pyqtSignal(object)

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.history: list[tuple[str, str]] = []
        self.greeting_card = None
        self.bubbles: list[tuple[Card, QLabel]] = []
        self.session = None
        self.state = "idle"
        self.partial = ""
        self.voice_finished.connect(self._finished)
        self.voice_partial.connect(self._partial)
        self.voice_started.connect(self._started_listening)
        self._build()

    # -- layout --------------------------------------------------------
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(px(38), px(26), px(38), px(22))
        outer.setSpacing(px(6))

        head = QHBoxLayout()
        copy = QVBoxLayout()
        copy.setSpacing(px(2))
        copy.addWidget(label("ASSISTANT", "micro", "bold", "faint"))
        copy.addWidget(label("Just say it", "display", "black"))
        head.addLayout(copy, 1)
        self.speech_button = IconButton("volume", kind="soft", size=38)
        self.speech_button.clicked.connect(self.shell.toggle_speech)
        head.addWidget(self.speech_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)

        self.status = label(STATE_TEXT["idle"], "small", tone="muted")
        outer.addWidget(self.status)

        self.orb = Orb(reduced_motion=self.shell.reduce_motion)
        outer.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignHCenter)
        self.orb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.orb.mouseReleaseEvent = lambda event: (
            self.toggle_listening()
            if event.button() == Qt.MouseButton.LeftButton else None)

        self.thread_scroll = QScrollArea()
        self.thread_scroll.setWidgetResizable(True)
        self.thread_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.thread_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thread = QWidget()
        self.thread_layout = QVBoxLayout(self.thread)
        self.thread_layout.setContentsMargins(0, 0, px(8), 0)
        self.thread_layout.setSpacing(px(6))
        self.thread_layout.addStretch(1)
        self.thread_scroll.setWidget(self.thread)
        outer.addWidget(self.thread_scroll, 1)
        # Long replies grow after they are added, so the thread follows the
        # bottom until the reader scrolls up to look at something older.
        self._stick_to_bottom = True
        bar = self.thread_scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._range_changed)
        bar.valueChanged.connect(self._value_changed)

        # The page is built before the top-level window has its final width;
        # reading self.window().width() here could collapse these into three
        # full-width, square rows on a wide display.
        chips = QHBoxLayout()
        chips.setSpacing(px(6))
        for text_value in CHIPS:
            chip = PillButton(text_value, kind="soft", height=32, size="small")
            chip.setFont(theme.font("small", "normal"))
            chip.clicked.connect(lambda _checked=False, value=text_value: self.submit(value))
            chips.addWidget(chip)
        chips.addStretch(1)
        outer.addLayout(chips)

        entry = QHBoxLayout()
        entry.setSpacing(px(8))
        self.input = TextInput("Type a command, or tap the orb to talk", glyph="spark",
                               height=46)
        self.input.submit(self._submit_typed)
        entry.addWidget(self.input, 1)
        self.mic = IconButton("mic", kind="primary", size=46)
        self.mic.set_asset("voice record.png", "accent_ink")
        self.mic.clicked.connect(self.toggle_listening)
        entry.addWidget(self.mic)
        send = PillButton("Send", kind="primary", height=46)
        send.clicked.connect(self._submit_typed)
        entry.addWidget(send)
        outer.addLayout(entry)

        self._refresh_states()
        self._replay()

    def set_reduce_motion(self, value):
        self.orb.set_reduce_motion(value)

    def _started_listening(self):
        self.set_state("listening")

    # -- state ---------------------------------------------------------
    def set_state(self, state):
        self.state = state
        value = STATE_TEXT.get(state, "")
        if state == "listening" and self.partial:
            value = f"“{self.partial}”"
        self.status.setText(value)
        if hasattr(self, "orb"):
            self.orb.set_state(state)
        self._refresh_mic()

    def _refresh_states(self):
        self._refresh_mic()
        self.refresh_speech_button()
        if self.shell.voice is None and self.shell.voice_error:
            self.status.setText(f"Voice unavailable · {self.shell.voice_error}")

    def _refresh_mic(self):
        if not hasattr(self, "mic") or not self._alive(self.mic):
            return
        listening = self.state == "listening"
        self.mic.setObjectName("pill_soft" if listening else "pill_primary")
        style = self.mic.style()
        style.unpolish(self.mic)
        style.polish(self.mic)
        self.mic.set_glyph("pause" if listening else "mic",
                           "text" if listening else "accent_ink")
        self.mic.set_asset("record stop.png" if listening else "voice record.png",
                           "text" if listening else "accent_ink")
        self.mic.setIconSize(QSize(px(18), px(18)))

    def refresh_speech_button(self):
        if not self._alive(getattr(self, "speech_button", None)):
            return
        enabled = self.shell.speech_enabled
        self.speech_button.set_glyph("volume" if enabled else "mute",
                                     "accent" if enabled else "faint")
        self.speech_button.setIconSize(QSize(px(16), px(16)))

    def refresh(self):
        self._refresh_states()

    def voice_changed(self):
        self._refresh_mic()
        if self.shell.voice is None:
            self.status.setText(f"Voice unavailable · {self.shell.voice_error}"
                                if self.shell.voice_error else "Loading the offline voice model…")
        else:
            self.status.setText(STATE_TEXT["idle"])

    # -- conversation --------------------------------------------------
    def _replay(self):
        while self.thread_layout.count() > 1:
            item = self.thread_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.greeting_card = None
        self.bubbles = []
        if not self.history:
            self._greeting()
            return
        for role, text_value in self.history:
            self._bubble(role, text_value)

    def _greeting(self):
        card = Card(fill="surface", padding=18)
        top = QHBoxLayout()
        top.setSpacing(px(10))
        glyph = QLabel()
        glyph.setPixmap(icons.asset_pixmap("ai voice bubble.png", "accent", 20))
        top.addWidget(glyph, 0, Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(px(4))
        copy.addWidget(label("Ask me to plan, add, or finish", "emph", "bold"))
        copy.addWidget(label("Everything here runs on this computer: speech recognition, "
                             "the planner and the replies. Try “what's next”, “finish "
                             "chemistry lab”, or “I have three hours”.", "body",
                             tone="muted", wrap=True))
        top.addLayout(copy, 1)
        card.body.addLayout(top)
        self.greeting_card = card
        self.thread_layout.insertWidget(0, card)

    def _bubble(self, role, text_value):
        mine = role == "you"
        card = Card(fill="accent" if mine else "surface", padding=12)
        card.setMaximumWidth(px(560))
        body = QLabel(str(text_value))
        body.setWordWrap(True)
        body.setFont(theme.font("body"))
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setMaximumWidth(px(510))
        body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card.body.addWidget(body)
        self.bubbles.append((card, body))
        self.thread_layout.insertWidget(self.thread_layout.count() - 1, card, 0,
                                        Qt.AlignmentFlag.AlignRight if mine
                                        else Qt.AlignmentFlag.AlignLeft)
        QTimer.singleShot(0, self._show_bubble_end)

    def _show_bubble_end(self):
        """Fit the new bubble, then show its last line.

        Scrolling before the bubble has grown to its real height leaves the
        end of a long reply below the fold.
        """
        self._fit_bubbles()
        self._scroll_down()

    def _fit_bubbles(self):
        """Give every bubble the height its wrapped text actually needs.

        A wrapping QLabel reports a minimum height smaller than the text it
        holds, so the thread's vertical layout used to squeeze long replies
        and cut the last lines off. Heights are refreshed on resize so a
        narrower window grows the bubbles instead of clipping them.
        """
        for card, body in list(self.bubbles):
            if not self._alive(card) or not self._alive(body):
                continue
            width = body.width()
            if width <= 0:
                continue
            needed = body.heightForWidth(width)
            if needed > 0 and body.minimumHeight() != needed:
                body.setMinimumHeight(needed)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._fit_bubbles)

    def _scroll_down(self):
        self._stick_to_bottom = True
        bar = self.thread_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _range_changed(self, _minimum, maximum):
        # A bubble that grows a moment after it is added moves the maximum;
        # follow it so the end of the message is the part on screen.
        if self._stick_to_bottom:
            self.thread_scroll.verticalScrollBar().setValue(maximum)

    def _value_changed(self, value):
        bar = self.thread_scroll.verticalScrollBar()
        self._stick_to_bottom = value >= bar.maximum()

    def _submit_typed(self):
        value = self.input.text().strip()
        if not value:
            return
        self.input.clear()
        self.submit(value)

    def submit(self, text_value):
        text_value = " ".join(str(text_value).split())
        if not text_value:
            return
        if not self.history and self.greeting_card is not None:
            self.thread_layout.removeWidget(self.greeting_card)
            self.greeting_card.deleteLater()
            self.greeting_card = None
        self.history.append(("you", text_value))
        self._bubble("you", text_value)
        self.set_state("thinking")
        reply = self.shell.assistant.handle(text_value, in_focus=self.shell.focus is not None)
        self.set_state("speaking" if self.shell.speech_enabled else "idle")
        self.history.append(("aura", reply.message))
        self._bubble("aura", reply.message)
        self.shell.speak(reply.speech, kind=reply.speech_kind)
        if reply.action:
            self.shell.handle_action(reply.action)
        if self.state != "listening":
            QTimer.singleShot(900, self._settle)

    def _settle(self):
        if self.state in {"speaking", "thinking"}:
            self.set_state("idle")

    # -- microphone ----------------------------------------------------
    def toggle_listening(self):
        if self.session is not None:
            self.stop_listening()
            return
        if self.shell.voice is None:
            self.shell.notify(self.shell.voice_error or "Voice model is still loading",
                              kind="warn")
            return
        self.partial = ""
        self.set_state("listening")
        self.session = VoiceSession(
            self.shell.voice,
            on_started=self.voice_started.emit,
            on_finished=self.voice_finished.emit,
            on_partial=self.voice_partial.emit,
        )
        self.session.start()

    def _partial(self, partial):
        if self.session is None:
            return
        self.partial = partial
        self.status.setText(f"“{partial}”")
        self.orb.update()

    def _finished(self, transcript, error):
        self.session = None
        self.partial = ""
        self.set_state("idle")
        if error:
            self.status.setText(f"Microphone error · {error}")
            self.shell.notify(str(error)[:80], kind="error")
            return
        if transcript:
            self.status.setText("Processing command…")
            self.submit(transcript)
        else:
            self.status.setText("I didn't catch that. Try again, or type it.")

    def stop_listening(self):
        if self.session is not None:
            self.session.stop()
            self.session = None
        if self.state == "listening":
            self.set_state("idle")
