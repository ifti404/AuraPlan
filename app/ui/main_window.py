"""AuraPlan window: splash, profile picker, background loading and the shell."""
from __future__ import annotations

import sys
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow,
                             QMessageBox, QProgressBar, QScrollArea, QVBoxLayout,
                             QWidget)

import icons
import preferences
import theme
from diagnostics import get_logger
from page_base import label
from profile_store import ProfileStore
from shell import LogoMark, Shell
from speech import Speaker
from task_repository import TaskRepository
from theme import px
from widgets import Card, PillButton, TextInput

logger = get_logger("ui")


def voice_model_path() -> Path:
    """Where the Vosk model lives for this run.

    A frozen build reads ``model`` beside ``AuraPlan.exe`` (the portable
    layout); if that folder is absent, the copy bundled inside PyInstaller's
    ``_MEIPASS`` is used. Running from source reads the project's ``model``.
    """
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).resolve().parent / "model"
        bundled = Path(getattr(sys, "_MEIPASS", "")) / "model"
        if not beside.is_dir() and bundled.is_dir():
            return bundled
        return beside
    return Path(__file__).resolve().parents[2] / "model"


def resolve_voice_model():
    """Preload the audio runtime and validate the model folder.

    Returns ``(model_path, None)`` when voice can start, or ``(None, error)``
    with the reason, so the assistant can say why voice is unavailable.
    """
    try:
        import pyaudio  # noqa: F401  preload the microphone runtime
        import vosk  # noqa: F401  preload Vosk's native runtime
    except Exception as exc:
        logger.warning("voice setup skipped: %s", exc)
        return None, exc
    model_path = voice_model_path()
    try:
        if not model_path.is_dir() or not any(model_path.iterdir()):
            raise FileNotFoundError(
                f"Vosk model folder is missing or empty: {model_path}")
        required = (model_path / "am" / "final.mdl", model_path / "conf" / "model.conf")
        missing = [str(item.relative_to(model_path)) for item in required
                   if not item.is_file()]
        graph = model_path / "graph"
        if not ((graph / "HCLG.fst").is_file()
                or ((graph / "HCLr.fst").is_file() and (graph / "Gr.fst").is_file())):
            missing.append("graph/HCLG.fst or graph/HCLr.fst and graph/Gr.fst")
        if missing:
            raise ValueError(f"The Vosk model is incomplete; missing: "
                             f"{', '.join(missing)}")
    except Exception as exc:
        logger.warning("voice setup skipped: %s", exc)
        return None, exc
    logger.info("voice model folder ready: %s", model_path)
    return model_path, None


class MainWindow(QMainWindow):
    def __init__(self, on_close):
        super().__init__()
        self._on_close = on_close
        self.setWindowTitle("AuraPlan")

    def closeEvent(self, event):
        try:
            self._on_close()
        finally:
            event.accept()


class AuraPlanApp:
    def __init__(self, argv):
        theme.set_mode(preferences.get("theme", "light"))
        theme.set_ui_scale(theme.resolve_choice(theme.choice()))
        self.app = QApplication.instance() or QApplication(argv)
        self.app.setApplicationName("AuraPlan")
        theme.apply(self.app)

        self.window = MainWindow(self._on_close)
        self._set_icon()
        self._size_window()

        self.profile_store = None
        self.profiles = []
        self.profile = None
        self.repo = None
        self.shell = None
        self.voice_input = None
        self.voice_error = None
        self.voice_loading = False
        self._voice_model_loading = False
        self._model_dir = None
        self.speaker = Speaker()
        self._started = monotonic()
        self._repo_queue = Queue()
        self._voice_queue = Queue()
        self._startup_value = 0.0
        self._startup_target = 0.0
        self._startup_error = None
        self._startup_done = False
        self._voice_poll = QTimer(self.window)
        self._voice_poll.setInterval(200)
        self._voice_poll.timeout.connect(self._poll_voice_model)
        # One reusable timer: creating a new one for every profile selection
        # left the previous timer running and polling the new queue.
        self._startup_poll = QTimer(self.window)
        self._startup_poll.setInterval(50)
        self._startup_poll.timeout.connect(self._poll_startup)
        self._build_splash()
        self.window.show()
        QTimer.singleShot(250, self._load_profiles)

    # -- window size ---------------------------------------------------
    def _size_window(self):
        screen = self.app.primaryScreen()
        area = screen.availableGeometry() if screen is not None else None
        if area is None:
            minimum_width, minimum_height = px(1000), px(600)
            width, height = px(1240), px(820)
        else:
            available_width = max(1, area.width() - min(px(48), area.width() - 1))
            available_height = max(1, area.height() - min(px(64), area.height() - 1))
            minimum_width = min(px(1000), available_width)
            minimum_height = min(px(600), available_height)
            width = max(minimum_width, min(px(1240), available_width))
            height = max(minimum_height, min(px(820), available_height))
        self.window.setMinimumSize(minimum_width, minimum_height)
        self.window.resize(width, height)
        if area is not None:
            self.window.move(area.x() + (area.width() - self.window.width()) // 2,
                             area.y() + (area.height() - self.window.height()) // 2)

    def _set_icon(self):
        """Install the packed brand icon on the app and every window.

        Setting it on the application as well as the window keeps dialogs and
        the taskbar button branded, not just the title bar.
        """
        icon = icons.app_icon()
        if not icon.isNull():
            self.app.setWindowIcon(icon)
            self.window.setWindowIcon(icon)

    # -- splash --------------------------------------------------------
    def _build_splash(self):
        panel = QWidget()
        panel.setObjectName("root")
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        centre = QVBoxLayout()
        centre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        centre.setSpacing(px(8))
        mark = LogoMark(72)
        centre.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        title = label("AuraPlan", "display", "black")
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        centre.addWidget(title)
        caption = label("Your study day, already planned", "body", tone="muted")
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        centre.addWidget(caption)
        centre.addSpacing(px(18))
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setTextVisible(False)
        self._progress.setFixedSize(px(220), px(4))
        self._progress.setStyleSheet(
            f"QProgressBar {{ background: {theme.t('track')}; border: none;"
            f"border-radius: {px(2)}px; }}"
            f"QProgressBar::chunk {{ background: {theme.t('accent_mid')};"
            f"border-radius: {px(2)}px; }}")
        centre.addWidget(self._progress, 0, Qt.AlignmentFlag.AlignHCenter)
        self._status = label("Getting things ready…", "small", tone="faint")
        self._status.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        centre.addWidget(self._status)
        outer.addLayout(centre)
        self.window.setCentralWidget(panel)
        # One timer for the window's lifetime: creating a new one on every
        # splash (profile switch, failure retry) left the old timer running.
        if getattr(self, "_progress_timer", None) is None:
            self._progress_timer = QTimer(self.window)
            self._progress_timer.setInterval(30)
            self._progress_timer.timeout.connect(self._advance_progress)
        self._progress_timer.start()

    def _advance_progress(self):
        try:
            from PyQt6 import sip
            if not hasattr(self, "_progress") or self._progress is None or sip.isdeleted(self._progress):
                if hasattr(self, "_progress_timer") and self._progress_timer is not None:
                    self._progress_timer.stop()
                return
        except Exception:
            pass
        # The bar only moves towards the last percentage the workspace worker
        # actually reported: no invented creep towards a fixed 88 %.
        target = 100.0 if self._startup_done else float(self._startup_target)
        if self._startup_value < target:
            self._startup_value += max(0.8, (target - self._startup_value) * 0.2)
            self._startup_value = min(self._startup_value, target)
            self._progress.setValue(int(self._startup_value))
        if self._startup_done and self._startup_value >= 99.0:
            self._progress_timer.stop()
            QTimer.singleShot(80, self._finish_startup)

    # -- profile picker ------------------------------------------------
    def _load_profiles(self):
        try:
            self.profile_store = ProfileStore()
            self.profiles = self.profile_store.list_profiles()
        except Exception as exc:
            logger.exception("could not load the profile registry")
            self._show_failure(f"Could not load profiles.\n\n{exc}")
            return
        self._show_profile_picker()

    def _show_profile_picker(self):
        # The picker is scheduled shortly after launch. If a profile was opened
        # before it fired, replacing the central widget would delete the shell
        # that is already loading that profile's workspace.
        if self.profile is not None or self.shell is not None or self._startup_poll.isActive():
            return
        self._progress_timer.stop()
        self._voice_model_loading = False
        self._startup_target = 0.0
        self._startup_value = 0.0

        panel = QWidget()
        panel.setObjectName("root")
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(px(32), px(32), px(32), px(32))
        outer.setSpacing(0)

        # One compact column, vertically centred. The old screen let its scroll
        # area expand, which stranded the heading at the top edge and the
        # add-profile row at the bottom edge with a gap between them.
        sheet = QWidget()
        screen = self.window.screen()
        available_width = (screen.availableGeometry().width() if screen is not None
                           else px(520))
        sheet.setFixedWidth(min(px(520), max(px(320), available_width - px(64))))
        column = QVBoxLayout(sheet)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(px(6))
        column.addWidget(LogoMark(46), 0, Qt.AlignmentFlag.AlignHCenter)
        title = label("Who's planning today?", "display", "black")
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(title)
        caption = label("Every profile keeps its own local workspace.", "body",
                        tone="muted", wrap=True)
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(caption)
        column.addSpacing(px(18))

        if self.profiles:
            rows = len(self.profiles)
            scroller = QScrollArea()
            scroller.setWidgetResizable(True)
            scroller.setFrameShape(QFrame.Shape.NoFrame)
            scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroller.setFixedHeight(min(px(320),
                                        rows * px(72) + (rows - 1) * px(8)))
            inner = QWidget()
            inner.setObjectName("pagebody")
            cards = QVBoxLayout(inner)
            cards.setContentsMargins(0, 0, 0, 0)
            cards.setSpacing(px(8))
            for profile in self.profiles:
                card = Card(fill="surface", padding=14)
                card.setFixedHeight(px(72))
                row = QHBoxLayout()
                row.setSpacing(px(12))
                avatar = QLabel((profile["name"][:1] or "A").upper())
                avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
                avatar.setFont(theme.font("emph", "bold"))
                avatar.setFixedSize(px(40), px(40))
                avatar.setStyleSheet(f"background: {theme.t('accent_soft')};"
                                     f"color: {theme.t('accent')}; border-radius: {px(20)}px;")
                row.addWidget(avatar)
                copy = QVBoxLayout()
                copy.setSpacing(px(1))
                copy.addWidget(label(profile["name"], "emph", "bold"))
                copy.addWidget(label("Stored on this device", "micro", tone="faint"))
                row.addLayout(copy, 1)
                open_button = PillButton("Open", kind="primary", height=34)
                open_button.clicked.connect(
                    lambda _checked=False, item=profile: self._select_profile(item))
                row.addWidget(open_button, 0, Qt.AlignmentFlag.AlignVCenter)
                card.body.addLayout(row)
                cards.addWidget(card)
            cards.addStretch(1)
            scroller.setWidget(inner)
            column.addWidget(scroller)

        column.addSpacing(px(16))
        self._picker_error = label("", "small", tone="danger", wrap=True)
        column.addWidget(self._picker_error)
        create = QHBoxLayout()
        create.setSpacing(px(8))
        self.new_profile_name = TextInput("Add a profile name", height=44)
        self.new_profile_name.setMinimumWidth(px(140))
        self.new_profile_name.submit(self._create_profile)
        create.addWidget(self.new_profile_name, 1)
        add = PillButton("Add profile", kind="primary", height=44)
        add.clicked.connect(self._create_profile)
        create.addWidget(add)
        column.addLayout(create)

        outer.addStretch(1)
        outer.addWidget(sheet, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)
        self.window.setCentralWidget(panel)
        self.new_profile_name.setFocus()

    def _create_profile(self):
        try:
            profile = self.profile_store.create_profile(self.new_profile_name.text())
        except ValueError as exc:
            self._picker_error.setText(str(exc))
            self.new_profile_name.setFocus()
            return
        self._picker_error.setText("")
        self.profiles = self.profile_store.list_profiles()
        self._select_profile(profile)

    # -- workspace -----------------------------------------------------
    def _select_profile(self, profile):
        self.profile = profile
        self._started = monotonic()
        # Without this reset the previous profile's completed startup made the
        # next one return from _finish_startup before building anything, which
        # is what froze the window after "Switch profile".
        self._finish_started = False
        self._loaded_repository = None
        self._startup_error = None
        self._startup_done = False
        self._startup_value = 0.0
        self._startup_target = 0.0
        # A fresh queue means a worker left over from an earlier profile can
        # never deliver its database into this workspace.
        self._repo_queue = Queue()
        queue = self._repo_queue
        self._build_splash()
        self._status.setText(f"Opening {profile['name']}'s workspace…")
        self._progress.setValue(0)
        self._progress_timer.start()
        Thread(target=self._load_backend, args=(profile, queue), name="AuraPlanWorkspace",
               daemon=True).start()
        self._startup_poll.start()

    def _load_backend(self, profile, queue):
        """Open one workspace, reporting each real step for the splash bar."""
        try:
            queue.put(("step", 10, f"Opening {profile['name']}'s workspace…"))
            path = self.profile_store.database_path(profile["id"])
            repository = TaskRepository(path)
            queue.put(("step", 40, "Reading tasks…"))
            try:
                from backup import backup as run_backup
                queue.put(("step", 55, "Saving today's backup…"))
                run_backup(path)
            except Exception:
                logger.warning("daily backup skipped", exc_info=True)
            queue.put(("step", 70, "Checking the offline voice model…"))
            model_path, voice_error = resolve_voice_model()
            if model_path is not None:
                self._model_dir = model_path
            queue.put(("step", 90, "Building the dashboard…"))
            queue.put(("done", repository, voice_error, None))
        except Exception as exc:
            logger.exception("could not open profile %r", profile.get("name"))
            queue.put(("done", None, None, exc))

    def _poll_startup(self):
        while True:
            try:
                event = self._repo_queue.get_nowait()
            except Empty:
                return
            if event and event[0] == "step":
                _, percent, message = event
                self._startup_target = max(self._startup_target, float(percent))
                self._status.setText(str(message))
                continue
            self._startup_poll.stop()
            _, repository, voice_error, error = event
            self._startup_error = error
            self._loaded_repository = repository
            self.voice_error = voice_error
            self.voice_loading = bool(voice_error is None and self._model_dir is not None)
            self._startup_done = True
            self._startup_target = 100.0
            self._status.setText("Ready." if error is None
                                 else "Could not open the workspace.")
            return

    def _finish_startup(self):
        if getattr(self, "_finish_started", False) or self.shell is not None:
            return
        self._finish_started = True
        if hasattr(self, "_progress_timer") and self._progress_timer is not None:
            self._progress_timer.stop()
        if self._startup_error is not None:
            self._show_failure("Could not open the local task database.\n\n"
                               f"{self._startup_error}")
            return
        self._progress.setValue(100)
        self.repo = self._loaded_repository
        self._build_shell()
        if self.voice_loading:
            Thread(target=self._load_voice_model, args=(self._model_dir,),
                   name="AuraPlanVoskModel", daemon=True).start()
            self._voice_poll.start()

    def _build_shell(self):
        shell = Shell(repository=self.repo, profile=self.profile,
                      on_switch_profile=self._switch_profile,
                      on_toggle_theme=self._toggle_theme,
                      on_interface_scale=self._rescale,
                      voice=self.voice_input, voice_error=self.voice_error,
                      voice_loading=self.voice_loading, speaker=self.speaker,
                      parent=self.window)
        self.window.setCentralWidget(shell)
        self.shell = shell
        return shell

    def _show_failure(self, message):
        panel = QWidget()
        panel.setObjectName("root")
        layout = QVBoxLayout(panel)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = label(message, "body", tone="danger", wrap=True)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text.setMaximumWidth(px(560))
        layout.addWidget(text)
        self.window.setCentralWidget(panel)

    # -- voice ---------------------------------------------------------
    def _load_voice_model(self, model_path):
        try:
            from voice_input import VoiceInput
            voice = VoiceInput(model_path=model_path)
        except Exception as exc:
            logger.exception("could not load the Vosk model from %s", model_path)
            self._voice_queue.put((None, exc))
            return
        logger.info("Vosk model loaded from %s", model_path)
        self._voice_queue.put((voice, None))

    def _poll_voice_model(self):
        try:
            voice_input, error = self._voice_queue.get_nowait()
        except Empty:
            return
        self._voice_poll.stop()
        self._voice_model_loading = False
        self.voice_input = voice_input
        self.voice_error = error
        self.voice_loading = False
        if voice_input is not None:
            logger.info("voice ready: microphone recognition is available")
        else:
            logger.warning("voice unavailable: %s", error)
        if self.shell is not None:
            self.shell.set_voice(voice_input, error)

    # -- navigation and theme -----------------------------------------
    def _switch_profile(self):
        if self.shell is not None:
            self.shell.shutdown()
            self.shell.deleteLater()
            self.shell = None
        self._voice_poll.stop()
        self._voice_model_loading = False
        self._voice_queue = Queue()
        self.voice_input = None
        self.voice_error = None
        self.voice_loading = False
        self._startup_poll.stop()
        self._repo_queue = Queue()
        self.repo = None
        self.profile = None
        self._loaded_repository = None
        self._finish_started = False
        self._startup_error = None
        self._startup_done = False
        self.window.setCentralWidget(QWidget())
        self.profiles = self.profile_store.list_profiles()
        self._show_profile_picker()

    def _toggle_theme(self):
        mode = "light" if theme.mode() == "dark" else "dark"
        theme.set_mode(mode)
        preferences.set_value("theme", mode)
        theme.apply(self.app)
        self._rebuild("Light mode" if mode == "light" else "Dark mode")

    def _rescale(self):
        """Re-measure the interface for a new scale and rebuild at that size."""
        theme.set_ui_scale(theme.resolve_choice(theme.choice()))
        theme.apply(self.app)
        self._size_window()
        self._rebuild(f"Interface scale {theme.choice()}")

    def _rebuild(self, notice=None):
        """Replace the shell, keeping the open page and the user's settings."""
        saved = {}
        assistant_history = []
        if self.shell is not None:
            saved = {"view": self.shell.current, "minutes": self.shell.minutes,
                     "energy": self.shell.energy}
            assistant_history = list(self.shell.pages["assistant"].history)
            self.shell.shutdown()
            self.shell.deleteLater()
            self.shell = None
        for key, value in saved.items():
            preferences.set_value(key, value)
        if self.repo is None:
            return
        self._build_shell()
        assistant = self.shell.pages["assistant"]
        assistant.history = assistant_history
        assistant._replay()
        self.shell.navigate(saved.get("view") or "today", build=True)
        if notice:
            self.shell.notify(notice)

    # -- lifecycle -----------------------------------------------------
    def _on_close(self):
        try:
            if self.shell is not None:
                self.shell.shutdown()
        except Exception:
            pass
        try:
            self.speaker.close()
        except Exception:
            pass

    def run(self):
        return self.app.exec()
