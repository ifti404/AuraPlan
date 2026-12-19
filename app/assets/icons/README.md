# AuraPlan icons

AuraPlan uses the installed icons in this folder directly:

- `main icon.ico` and `main icon.png` are the Windows window/taskbar icon and fallback.
  The `.ico` carries 16, 24, 32, 48, 64, 128 and 256 pixel images so Windows can
  draw the title bar, taskbar and Start/Alt-Tab entries without scaling.
- `sun.png` and `moon.png` supply the light/dark mode glyphs.
- `setting.png` is part of the optional icon pack.
- `voice record.png` and `record stop.png` are used by the assistant microphone controls.
- `ai voice bubble.png` is used by the assistant greeting, its navigation entry and
  the assistant message field.
- `warning.png` marks warning and error messages.
- `left-arrow.png` and `right-arrow.png` step the task calendar's months (its header
  keeps them beside the month name) and the custom timer's value.

PyInstaller packages this folder and embeds `main icon.ico` as the executable icon.
