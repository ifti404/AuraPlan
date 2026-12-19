# Windows portable build

AuraPlan is packaged as a 64-bit Windows folder bundle. Build it on Windows
with 64-bit Python 3.12; the frozen build does not require Python on the target
computer.

Run from PowerShell in the project folder:

```powershell
.\build_windows.ps1 -Python "C:\Path\To\Python312\python.exe"
```

The script installs dependencies into `.venv-build`, builds the application,
and creates:

- `dist\AuraPlan\AuraPlan.exe` — run directly from the extracted folder.
- `dist\AuraPlan-portable.zip` — copy this ZIP to a USB drive and extract it
  before running.

The portable folder keeps tasks and profiles in `data\` beside the executable.
Normal packaged runs without `portable.mode` use the Windows user's Local App
Data directory instead.

## Vosk voice model

A Vosk model is not downloaded by the build, and its licence is separate from
AuraPlan's. The build copies the project's `model\` folder into the bundle,
omitting the optional `rnnlm\` directory from the source model because it
failed to load with the Windows Vosk runtime during testing. Existing bundle
models are preserved during rebuilds, including any previously installed
`rnnlm\` directory. Use a clean output folder to omit that directory too.
With a valid model, the
folder then contains `am\final.mdl`, `conf\model.conf`, and either
`graph\HCLG.fst` or both `graph\HCLr.fst` and `graph\Gr.fst`.
Model files are stored, not deflated, in the archive, which keeps packaging
fast but makes the ZIP roughly the size of the model (about 2.8 GB with the
full English model).

Without a model in `model\`, the bundle keeps only `model\README.txt`, the
planner still opens, and voice input reports as unavailable until a valid model
is added beside `AuraPlan.exe`.

## Checking voice in a packaged build

Run the self-check on the built bundle before distributing it:

```powershell
.\dist\AuraPlan\AuraPlan.exe --voice-check
```

It opens the first profile with the window's own startup path (offscreen), waits
for the background model load, and builds a Vosk recognizer from the model the
window ended up with. Every step is written to `data\logs\auraplan.log` as a
`VOICE CHECK` line, and the command exits 0 when voice is ready or 1 with the
reason when it is not. It needs no microphone or visible window, so it can run
unattended; extracting the ZIP first is enough to check a release.

The produced app is Windows x64. Rebuild on the target operating system for
macOS or Linux.
