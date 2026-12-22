"""Stoppable microphone session using a preloaded VoiceInput model."""
import threading


class VoiceSession:
    """Capture speech in a worker thread and stop cleanly on user request.

    The audio handling itself lives in ``VoiceInput`` so the GUI and the
    command-line recorder share one implementation.
    """

    def __init__(self, voice_input, on_started, on_finished, on_partial=None):
        self.voice_input = voice_input
        self.on_started = on_started
        self.on_finished = on_finished
        self.on_partial = on_partial
        self._stop_requested = threading.Event()
        self._thread = threading.Thread(target=self._capture, name="AuraPlanVoiceCapture", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop_requested.set()

    def _capture(self):
        audio = stream = None
        transcript, error = "", None
        try:
            audio, stream = self.voice_input.open_stream()
            self.on_started()
            transcript = self.voice_input.transcribe(
                stream, stop_event=self._stop_requested, on_partial=self.on_partial,
                # The recognizer reports a completed phrase after detecting
                # silence. End the interaction there so voice commands do not
                # require a second click to submit what was just said.
                on_phrase=self._phrase_completed,
            )
        except Exception as exc:
            error = str(exc)
        finally:
            try:
                self.voice_input.close_stream(audio, stream)
            except Exception:
                pass
        self.on_finished(transcript, error)

    def _phrase_completed(self, _phrase):
        self._stop_requested.set()
