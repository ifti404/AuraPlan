from pathlib import Path
import os
import sys
import ctypes

# PyInstaller's windowed bootloader leaves these streams as None. Libraries
# used while constructing the Qt interface may write warnings to them during
# startup. Keep those writes harmless instead of allowing an AttributeError to
# abort the GUI before the database and dashboard initialize.
if getattr(sys, "frozen", False):
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Set a stable Windows taskbar identity before Qt creates the application
# window, so Windows associates the window with AuraPlan.exe's packaged icon.
if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AuraPlan.Desktop")
    except (AttributeError, OSError):
        pass

PROJECT_ROOT = Path(__file__).resolve().parent
for source_dir in ("app/backend", "app/ui", "app/voices"):
    path = str(PROJECT_ROOT / source_dir)
    if path not in sys.path:
        sys.path.insert(0, path)

from diagnostics import install_exception_hooks, log_startup, setup_logging
from main_window import AuraPlanApp


def _pump(app_object, seconds: float) -> None:
    """Run the event loop for ``seconds`` without showing the window."""
    import time

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app_object.app.processEvents()
        time.sleep(0.01)


def _wait_for(app_object, condition, seconds: float) -> bool:
    import time

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app_object.app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def voice_check() -> int:
    """Prove the packaged voice setup by opening a profile for real.

    Opens the first profile through the window's own startup path (which finds
    ``model`` beside the executable), waits for the background model load to
    finish, then builds a recognizer from the model the window ended up with.
    ``AuraPlan.exe --voice-check`` exits 0 on success and 1 on failure and logs
    every step beside the database, so a release can be checked on the target
    computer without a microphone or a visible window.
    """
    import os

    from diagnostics import get_logger
    from main_window import AuraPlanApp, resolve_voice_model

    check = get_logger("voicecheck")
    model_path, error = resolve_voice_model()
    if model_path is None:
        check.error("VOICE CHECK failed: %s", error)
        return 1
    check.info("VOICE CHECK model folder: %s", model_path)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = AuraPlanApp(["auraplan-voice-check"])
    try:
        if not _wait_for(app, lambda: bool(app.profiles), 30):
            check.error("VOICE CHECK failed: no profile was available")
            return 1
        check.info("VOICE CHECK opening profile: %s", app.profiles[0]["name"])
        app._select_profile(app.profiles[0])
        ready = _wait_for(
            app,
            lambda: app.shell is not None and not app.voice_loading
            and app.shell.voice is not None,
            120)
        shell = app.shell
        if not ready or shell is None or shell.voice is None:
            check.error("VOICE CHECK failed: %s",
                        (shell.voice_error if shell is not None else None)
                        or app.voice_error or "the model did not load")
            return 1
        check.info("VOICE CHECK window voice: %s", type(shell.voice).__name__)
        check.info("VOICE CHECK assistant status: %s",
                   shell.pages["assistant"].status.text())
        from vosk import KaldiRecognizer

        recognizer = KaldiRecognizer(shell.voice.model, 16000.0)
        check.info("VOICE CHECK recognizer constructed from the window model: %s",
                   type(recognizer).__name__)
    except Exception:
        check.exception("VOICE CHECK failed")
        return 1
    finally:
        try:
            app._on_close()
        except Exception:
            pass
    check.info("VOICE CHECK OK")
    return 0


def main():
    # Start logging before anything else so an early failure still leaves a trail.
    setup_logging()
    log_startup()
    install_exception_hooks()
    if "--voice-check" in sys.argv:
        return voice_check()
    app = AuraPlanApp(sys.argv)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
