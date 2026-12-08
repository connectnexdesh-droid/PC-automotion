from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import storage


class UpdateMacroEventsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.macro_dir = Path(self.temp_dir.name) / "Macros"
        self.macro_dir.mkdir()
        self.patch_dir = patch.object(storage, "MACRO_DIR", self.macro_dir)
        self.patch_dir.start()
        self.addCleanup(self.patch_dir.stop)
        self.addCleanup(self.temp_dir.cleanup)
        self.macro_path = storage.save_macro(
            "Example",
            [
                {"type": "mouse_move", "x": 10, "y": 20, "t": 0.1},
                {"type": "mouse_press", "x": 10, "y": 20, "button": "left", "t": 0.2},
            ],
            1.0,
        )

    def test_update_preserves_metadata_and_updates_event_count(self) -> None:
        updated_events = [
            {"type": "mouse_move", "x": 30, "y": 40, "t": 0.1},
        ]
        storage.update_macro_events(self.macro_path, updated_events)
        payload = json.loads(self.macro_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["name"], "Example")
        self.assertEqual(payload["event_count"], 1)
        self.assertEqual(payload["events"], updated_events)
        self.assertEqual(payload["duration"], 1.0)

    def test_rejects_non_chronological_events(self) -> None:
        events = [
            {"type": "mouse_move", "x": 0, "y": 0, "t": 0.5},
            {"type": "mouse_move", "x": 1, "y": 1, "t": 0.2},
        ]
        with self.assertRaisesRegex(ValueError, "chronological"):
            storage.update_macro_events(self.macro_path, events)

    def test_rejects_paths_outside_macro_folder(self) -> None:
        outside = Path(self.temp_dir.name) / "outside.json"
        outside.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "outside the macro folder"):
            storage.update_macro_events(outside, [])

    def test_rejects_unsupported_event_types(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported event format"):
            storage.update_macro_events(
                self.macro_path,
                [{"type": "run_shell_command", "t": 0.1}],
            )


if __name__ == "__main__":
    unittest.main()
