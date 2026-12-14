import os
import struct
import tempfile
import unittest
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cells"))
from qa_short import png_dimensions, script_creative_checks


class ShortsQaTests(unittest.TestCase):
    def test_reads_png_dimensions(self):
        header = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", 1080, 1920)
        )
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(header)
            path = handle.name
        try:
            self.assertEqual(png_dimensions(path), (1080, 1920))
        finally:
            os.unlink(path)


    def test_detects_missing_visual_and_repeated_narration(self):
        script = {
            "title": "What if Earth had two moons?",
            "description": "A science scenario.",
            "thumb_headline": ["TWO MOONS"],
            "scenes": [
                {"narration": "Look up tonight.", "visual_prompt": "Earth with two moons"},
                {"narration": "The tides would change.", "visual_prompt": ""},
                {"narration": "Look up tonight.", "visual_prompt": "Ocean tides"},
            ],
        }
        result = script_creative_checks(script)
        self.assertEqual(result["visual_prompt_coverage"], 2)
        self.assertEqual(result["duplicate_narration_lines"], 1)
        self.assertTrue(result["title_present"])

    def test_rejects_non_png(self):
        with tempfile.NamedTemporaryFile(delete=False) as handle:
            handle.write(b"not a png")
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                png_dimensions(path)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
