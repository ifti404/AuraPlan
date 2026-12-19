"""Start AuraPlan with Windows (a Startup-folder shortcut).

A shortcut in the user's Startup folder is the least invasive way to launch a
desktop app at sign-in: no service, no registry key, and the user can delete it
from Explorer. The shortcut is created through ``WScript.Shell`` so no extra
package is needed.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

APP_NAME = "AuraPlan"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def shortcut_folder(folder=None) -> Path:
    if folder is not None:
        return Path(folder)
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def shortcut_path(folder=None) -> Path:
    return shortcut_folder(folder) / f"{APP_NAME}.lnk"


def command() -> tuple[str, str, str]:
    """(target, arguments, working directory) used by the shortcut."""
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable)
        return str(executable), "", str(executable.parent)
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    target = windowless if windowless.is_file() else python
    return str(target), f'"{_project_root() / "main.py"}"', str(_project_root())


def is_supported() -> bool:
    return sys.platform == "win32"


def is_enabled(folder=None) -> bool:
    return is_supported() and shortcut_path(folder).is_file()


def _powershell(script: str) -> None:
    handle = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if handle.returncode != 0:
        message = (handle.stderr or handle.stdout or "").strip()
        raise OSError(message or "could not create the startup shortcut")


def enable(folder=None) -> Path:
    """Create the Startup shortcut. Raises ``OSError`` when it cannot."""
    if not is_supported():
        raise OSError("automatic startup is only available on Windows")
    target, arguments, workdir = command()
    link = shortcut_path(folder)
    link.parent.mkdir(parents=True, exist_ok=True)
    # Name the installed icon; a missing file leaves a blank shortcut icon.
    icon = _project_root() / "app" / "assets" / "icons" / "main icon.ico"
    if not icon.is_file():
        icon = Path(getattr(sys, "_MEIPASS", _project_root())) / "app" / "assets" / "icons" / "main icon.ico"

    def quoted(value: str) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    script = (
        "$shell = New-Object -ComObject WScript.Shell;"
        f"$link = $shell.CreateShortcut({quoted(link)});"
        f"$link.TargetPath = {quoted(target)};"
        f"$link.Arguments = {quoted(arguments)};"
        f"$link.WorkingDirectory = {quoted(workdir)};"
        f"$link.IconLocation = {quoted(str(icon))};"
        "$link.Description = 'AuraPlan study planner';"
        "$link.Save()"
    )
    _powershell(script)
    if not link.is_file():
        raise OSError("the shortcut was not created")
    return link


def disable(folder=None) -> bool:
    """Remove the Startup shortcut; ``True`` when one was removed."""
    link = shortcut_path(folder)
    if link.is_file():
        link.unlink()
        return True
    return False
