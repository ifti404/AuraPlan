"""Offline microphone speech recognition with Vosk and PyAudio.

Install dependencies with: python -m pip install -r requirements.txt
Download and extract a Vosk model into ./model, then run this file.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DEFAULT_CHUNK_SIZE = 4_000


class VoiceInput:
    """Capture microphone audio and transcribe it locally with Vosk."""

    def __init__(self, model_path: str | Path = "model", sample_rate: int = 16_000,
                 device_index: int | None = None,
                 chunk_size: int = DEFAULT_CHUNK_SIZE) -> None:
        self.model_path = Path(model_path)
        self.sample_rate = sample_rate
        self.device_index = device_index
        self.chunk_size = chunk_size
        if sample_rate <= 0 or chunk_size <= 0:
            raise ValueError("sample_rate and chunk_size must be positive.")
        if not self.model_path.is_dir():
            raise FileNotFoundError(
                f"Vosk model directory not found: {self.model_path.resolve()}\n"
                "Download a model from https://alphacephei.com/vosk/models "
                "and extract it into that directory."
            )
        try:
            from vosk import Model, SetLogLevel
        except ImportError as exc:
            raise RuntimeError(
                "Vosk is not installed in this Python environment. "
                "Run: python -m pip install -r requirements.txt"
            ) from exc

        SetLogLevel(-1)
        try:
            self.model = Model(str(self.model_path))
        except Exception as exc:
            raise RuntimeError(
                f"Could not load the Vosk model at {self.model_path.resolve()}. "
                "Check that it was fully extracted and matches your platform."
            ) from exc
        # Recorded next to the database so a packaged build can be checked after
        # the fact: this line means libvosk accepted the bundled folder.
        from diagnostics import get_logger
        get_logger("voice").info("Vosk model loaded from %s",
                                 self.model_path.resolve())

    @staticmethod
    def list_input_devices() -> list[dict[str, Any]]:
        """Return available microphone input devices."""
        try:
            import pyaudio
        except ImportError as exc:
            raise RuntimeError(
                "PyAudio is not installed. Run: python -m pip install -r requirements.txt"
            ) from exc
        audio = pyaudio.PyAudio()
        try:
            devices = []
            for index in range(audio.get_device_count()):
                info = audio.get_device_info_by_index(index)
                if info.get("maxInputChannels", 0) > 0:
                    devices.append({
                        "index": index,
                        "name": info.get("name", "Unknown"),
                        "channels": int(info.get("maxInputChannels", 0)),
                        "default_sample_rate": int(info.get("defaultSampleRate", 0)),
                    })
            return devices
        finally:
            audio.terminate()

    def open_stream(self):
        """Open the microphone and return ``(audio, stream)``.

        The caller owns both objects and must pass them to :meth:`close_stream`.
        The single error message for a blocked or unsupported device lives here
        so the CLI and the GUI report the same thing.
        """
        try:
            import pyaudio
        except ImportError as exc:
            raise RuntimeError(
                "PyAudio is not installed. Run: python -m pip install -r requirements.txt"
            ) from exc
        audio = pyaudio.PyAudio()
        try:
            stream = audio.open(
                format=pyaudio.paInt16, channels=1, rate=self.sample_rate,
                input=True, input_device_index=self.device_index,
                frames_per_buffer=self.chunk_size,
            )
        except Exception as exc:
            audio.terminate()
            hint = f" (device index {self.device_index})" if self.device_index is not None else ""
            raise RuntimeError(
                f"Could not open microphone{hint} at {self.sample_rate} Hz. "
                "Run with --list-devices, check microphone permissions, and "
                "try a supported sample rate."
            ) from exc
        return audio, stream

    @staticmethod
    def close_stream(audio, stream) -> None:
        """Release a stream returned by :meth:`open_stream`."""
        try:
            if stream is not None:
                if stream.is_active():
                    stream.stop_stream()
                stream.close()
        finally:
            if audio is not None:
                audio.terminate()

    def transcribe(self, stream, *, stop_event=None, timeout: float | None = None,
                   on_phrase=None, on_partial=None) -> str:
        """Read audio from ``stream`` until stopped, timed out, or interrupted.

        ``stop_event`` is a ``threading.Event`` the GUI sets when the user
        presses Stop. ``on_phrase`` receives each finished phrase and
        ``on_partial`` the in-progress hypothesis. Returns the joined text.
        """
        from vosk import KaldiRecognizer
        if timeout is not None and timeout <= 0:
            raise ValueError("timeout must be greater than zero or None.")
        recognizer = KaldiRecognizer(self.model, float(self.sample_rate))
        started_at = time.monotonic()
        phrases: list[str] = []
        try:
            while not (stop_event is not None and stop_event.is_set()):
                if timeout is not None and time.monotonic() - started_at >= timeout:
                    break
                try:
                    data = stream.read(self.chunk_size, exception_on_overflow=False)
                except Exception as exc:
                    if stop_event is not None and stop_event.is_set():
                        break
                    raise RuntimeError(f"Could not read microphone audio: {exc}") from exc
                if recognizer.AcceptWaveform(data):
                    phrase = json.loads(recognizer.Result()).get("text", "").strip()
                    if phrase:
                        phrases.append(phrase)
                        if on_phrase is not None:
                            on_phrase(phrase)
                elif on_partial is not None:
                    partial = json.loads(recognizer.PartialResult()).get("partial", "").strip()
                    if partial:
                        on_partial(partial)
        except KeyboardInterrupt:
            pass
        # Preserve speech that did not yet trigger Vosk's endpoint detector.
        final_phrase = json.loads(recognizer.FinalResult()).get("text", "").strip()
        if final_phrase:
            phrases.append(final_phrase)
            if on_phrase is not None:
                on_phrase(final_phrase)
        return " ".join(phrases).strip()

    def listen(self, timeout: float | None = None) -> str:
        """Continuously print phrases until Ctrl+C or the optional timeout."""
        if timeout is not None and timeout <= 0:
            raise ValueError("timeout must be greater than zero or None.")
        audio, stream = self.open_stream()
        print("[VoiceInput] Listening... Press Ctrl+C to stop.")
        spoken: list[str] = []

        def report(phrase):
            spoken.append(phrase)
            print(f"[VoiceInput] Recognized: {phrase}")

        try:
            text = self.transcribe(stream, timeout=timeout, on_phrase=report)
        finally:
            self.close_stream(audio, stream)
        if not spoken and not text:
            print("[VoiceInput] No speech recognized.")
        return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline Vosk microphone transcription.")
    parser.add_argument("--model", default="model", help="Extracted Vosk model directory")
    parser.add_argument("--rate", type=int, default=16_000, help="Microphone sample rate (default: 16000)")
    parser.add_argument("--device", type=int, help="Input device index (default: system default)")
    parser.add_argument("--timeout", type=float, help="Stop listening after this many seconds")
    parser.add_argument("--list-devices", action="store_true", help="List microphone devices and exit")
    args = parser.parse_args()
    try:
        if args.list_devices:
            for d in VoiceInput.list_input_devices():
                print(f"{d['index']}: {d['name']} (inputs: {d['channels']}, default rate: {d['default_sample_rate']} Hz)")
            return 0
        voice = VoiceInput(args.model, args.rate, args.device)
        voice.listen(args.timeout)
        return 0
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
