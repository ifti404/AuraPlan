"""Check supported Vosk model layouts without loading audio libraries."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for part in ("app/backend", "app/ui", "app/voices"):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

import main_window


class VoiceModelLayoutTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.model = Path(temporary.name)
        for name in ("am/final.mdl", "conf/model.conf"):
            path = self.model / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        (self.model / "graph").mkdir()
        self.addCleanup(patch.stopall)
        patch.dict(sys.modules, {"pyaudio": object(), "vosk": object()}).start()
        patch.object(main_window, "voice_model_path", return_value=self.model).start()

    def test_combined_graph(self):
        (self.model / "graph/HCLG.fst").touch()
        self.assertEqual(main_window.resolve_voice_model(), (self.model, None))

    def test_split_graph(self):
        for name in ("HCLr.fst", "Gr.fst"):
            (self.model / "graph" / name).touch()
        self.assertEqual(main_window.resolve_voice_model(), (self.model, None))

    def test_incomplete_graph(self):
        (self.model / "graph/HCLr.fst").touch()
        model, error = main_window.resolve_voice_model()
        self.assertIsNone(model)
        self.assertIsInstance(error, ValueError)
