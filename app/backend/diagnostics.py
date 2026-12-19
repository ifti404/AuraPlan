"""Rotating log file and global crash handling for AuraPlan.

A windowed build has no console, so an unhandled exception would otherwise
vanish. Everything logged here lands next to the database (AppData when the app
is packaged), and a crash shows one dialog naming that file.
"""
from __future__ import annotations

import logging
import platform
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from database import DEFAULT_DB_PATH

LOGGER_NAME = "auraplan"
MAX_BYTES = 1_000_000        # rotate after ~1 MB
BACKUP_COUNT = 3             # keep three older files
_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def log_directory() -> Path:
    """Where logs live: beside the database, in AppData when packaged."""
    return Path(DEFAULT_DB_PATH).parent / "logs"


def log_path() -> Path:
    return log_directory() / "auraplan.log"


def get_logger(name: str = "") -> logging.Logger:
    """Return a child of the AuraPlan logger, e.g. ``get_logger("ui")``."""
    return logging.getLogger(LOGGER_NAME if not name else f"{LOGGER_NAME}.{name}")


def setup_logging(level: int = logging.INFO) -> Path:
    """Configure the rotating file log once and return the file it writes."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    if not any(isinstance(handler, RotatingFileHandler) for handler in logger.handlers):
        directory = log_directory()
        try:
            directory.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(log_path(), maxBytes=MAX_BYTES,
                                          backupCount=BACKUP_COUNT, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(handler)
        except OSError:
            # A read-only or locked profile folder must not stop the app.
            pass
        if sys.stderr is not None and not getattr(sys, "frozen", False):
            console = logging.StreamHandler()
            console.setFormatter(logging.Formatter("%(levelname)-7s %(message)s"))
            logger.addHandler(console)
    return log_path()


def log_startup(database=None) -> None:
    """Record the environment once per launch; the first thing to read in a report."""
    get_logger("startup").info(
        "AuraPlan starting: python=%s platform=%s frozen=%s database=%s",
        platform.python_version(), platform.platform(), bool(getattr(sys, "frozen", False)),
        database if database is not None else DEFAULT_DB_PATH,
    )


def _record(exc_type, exc_value, exc_tb) -> str:
    """Log a traceback and return its text; Ctrl+C is not a crash."""
    if isinstance(exc_value, KeyboardInterrupt):
        return ""
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    get_logger("crash").error("unhandled exception\n%s", text)
    return text


def install_exception_hooks(window=None, *, notify=None) -> None:
    """Send every unhandled failure to the log.

    Two sources matter: ``sys.excepthook`` (the main thread, which Qt also uses
    for exceptions raised inside slots) and ``threading`` (the Vosk model loader
    and the workspace loader run in workers). ``notify(text)`` shows the user the
    message; by default it is a message box naming the log file.
    """
    shown = {"active": False}

    def report(exc_type, exc_value, exc_tb):
        text = _record(exc_type, exc_value, exc_tb)
        if not text or shown["active"]:
            return
        shown["active"] = True
        try:
            (notify or _show_message_box)(text)
        except Exception:
            get_logger("crash").exception("could not show the crash dialog")
        finally:
            shown["active"] = False

    sys.excepthook = report

    def thread_hook(args):
        report(args.exc_type, args.exc_value, args.exc_traceback)

    threading.excepthook = thread_hook
    if window is not None:
        window.report_callback_exception = report


def _show_message_box(text: str) -> None:
    """One dialog per crash, naming the log file so a report can include it."""
    try:
        from PyQt6.QtWidgets import QApplication, QMessageBox
    except ImportError:                      # pragma: no cover - Qt is a hard dependency
        return
    if QApplication.instance() is None:
        return
    lines = [line for line in text.strip().splitlines() if line.strip()]
    summary = lines[-1] if lines else "Unknown error"
    QMessageBox.critical(
        None, "AuraPlan hit an error",
        f"{summary}\n\nDetails were saved to:\n{log_path()}",
    )
