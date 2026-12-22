"""Offline speech output.

AuraPlan never calls a cloud voice. On Windows it drives the built-in
System.Speech synthesiser through one long-lived PowerShell process, so replies
start quickly and work with no internet connection. Elsewhere it falls back to
the platform's ``say`` or ``espeak`` command when one is installed.
"""
from __future__ import annotations

import base64
import os
import queue
import shutil
import subprocess
import sys
import threading

from diagnostics import get_logger

logger = get_logger("speech")

_POWERSHELL_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
# The replies contain curly quotes and ellipses. PowerShell otherwise decodes
# redirected stdin with the console code page and speaks garbled characters.
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding $false
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = 1
while ($true) {
    $line = [Console]::In.ReadLine()
    if ($line -eq $null) { break }
    if ($line.Trim().Length -eq 0) { continue }
    try { $synth.Speak($line) } catch { }
}
"""


def _encoded_command(script: str) -> str:
    """PowerShell wants UTF-16LE, base64, no newlines."""
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


class Speaker:
    """Queued text-to-speech that never blocks the interface."""

    def __init__(self, enabled: bool = True):
        self.enabled = bool(enabled) and self.supported()
        self._queue: queue.Queue = queue.Queue()
        self._thread = None
        self._process = None
        self._lock = threading.Lock()

    # -- capability ----------------------------------------------------
    @staticmethod
    def supported() -> bool:
        if sys.platform == "win32":
            return True
        return any(shutil.which(name) for name in ("say", "espeak-ng", "espeak"))

    @property
    def available(self) -> bool:
        return Speaker.supported()

    def set_enabled(self, value: bool) -> None:
        self.enabled = bool(value) and self.supported()
        if not self.enabled:
            self.stop()

    # -- speaking ------------------------------------------------------
    def say(self, text: str) -> None:
        message = " ".join(str(text or "").replace("\n", " ").split())
        if not message or not self.enabled:
            return
        if len(message) > 400:
            message = message[:397].rstrip() + "…"
        self._ensure_thread()
        self._queue.put(message)

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._worker, name="AuraPlanSpeech",
                                            daemon=True)
            self._thread.start()

    def _worker(self) -> None:
        while True:
            message = self._queue.get()
            if message is None:
                break
            try:
                self._speak(message)
            except Exception:
                logger.warning("speech output failed", exc_info=True)
        self._shutdown_process()

    def _speak(self, message: str) -> None:
        if sys.platform == "win32":
            process = self._powershell()
            if process is None or process.poll() is not None:
                return
            try:
                process.stdin.write((message + "\n").encode("utf-8"))
                process.stdin.flush()
            except (OSError, ValueError):
                self._shutdown_process()
            return
        command = "say" if shutil.which("say") else "espeak-ng" if shutil.which("espeak-ng") else "espeak"
        try:
            subprocess.run([command, message], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=60)
        except (OSError, subprocess.SubprocessError):
            logger.warning("could not run %s", command)

    def _powershell(self):
        if self._process is not None and self._process.poll() is None:
            return self._process
        creation = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
        try:
            self._process = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-EncodedCommand", _encoded_command(_POWERSHELL_SCRIPT)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=creation,
            )
        except OSError:
            logger.warning("PowerShell is unavailable; speech is off")
            self._process = None
        return self._process

    # -- lifecycle -----------------------------------------------------
    def stop(self) -> None:
        """Cut the current sentence and drop anything still queued."""
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        self._shutdown_process()

    def close(self) -> None:
        self.enabled = False
        self._queue.put(None)
        self._shutdown_process()

    def _shutdown_process(self) -> None:
        process = self._process
        self._process = None
        if process is None:
            return
        try:
            if process.stdin:
                process.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            process.terminate()
        except OSError:
            pass
