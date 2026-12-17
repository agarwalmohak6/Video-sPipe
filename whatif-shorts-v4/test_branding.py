"""Test the shared V4 export and delivery checks without a new episode or voice."""
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import branding as brand
import finishing as finish
import v4


class Branding(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.p = dict(v4.read(Path(__file__).with_name("pitches.json"))[0], profile="guddu")

    def test_approval_first(self):
        with patch.object(v4, "WORK", self.d), self.assertRaisesRegex(ValueError, "HOLD"):
            finish.assemble(self.p, self.d)
        self.assertEqual(list(self.d.iterdir()), [])

    def test_both_profiles(self):
        for encode in (finish.encode_args, finish.documentary_args):
            cmd = encode("out.mp4")
            self.assertIn(str(brand.LOGO), cmd)
            graph = cmd[cmd.index("-filter_complex")+1]
            self.assertIn("overlay=48:84", graph)
            self.assertEqual("ass=words.ass" in graph, encode == finish.encode_args)
            self.assertNotIn("-shortest", cmd)

    def test_protect_previous_cover(self):
        prev = self.d / brand.COVER
        prev.write_bytes(b"previous")
        with patch.object(v4, "authorized", return_value=self.d), \
             patch.object(finish, "verify_inputs", return_value=("", 170)), \
             self.assertRaisesRegex(ValueError, "Preserve"):
            finish.assemble(self.p, self.d)
        self.assertEqual(prev.read_bytes(), b"previous")

    def test_delivery_requires_branded_thumbnail(self):
        result = {"sha256": "movie", "cover_sha256": "branded"}
        v4.write(self.d / "edit.json", {"hashes": {"cover.jpg": "original"}})
        delivery = dict(remote_sha256="movie", remote_cover_sha256="original",
                        shared=False, watched=True, date_ist="2000-01-01")
        with patch.object(finish, "inspect", return_value=result):
            with self.assertRaisesRegex(ValueError, "Drive checksums"):
                v4.record(self.p, self.d, delivery)
            self.assertFalse((self.d/"delivered.json").exists())
            v4.record(self.p, self.d, dict(delivery, remote_cover_sha256="branded"))
        self.assertEqual(v4.read(self.d/"delivered.json")["remote_cover_sha256"], "branded")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_real_overlay_and_review(self):
        d = self.d
        def synth(source, *args):
            finish.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi",
                        "-i", source, *args], d)
        synth("color=0x263e27:s=1080x1920:r=60:d=1", "-c:v", "libx264", "-preset",
              "ultrafast", "-pix_fmt", "yuv420p", "picture.mp4")
        synth("sine=frequency=220:duration=1:sample_rate=48000", "-ac", "2", "sound.wav")
        synth("color=0x263e27:s=1080x1920", "-frames:v", "1", "cover.jpg")
        v4.write(d/"edit.json", {})
        with patch.object(v4, "authorized", return_value=d), \
             patch.object(finish, "verify_inputs", return_value=("test", 1.0)):
            report = finish.assemble(self.p, d)
            self.assertEqual(finish.inspect(self.p, d), report)
            self.assertNotEqual(report["cover_sha256"], finish.filehash(d/"cover.jpg"))
            self.assertEqual(brand.timing(d/"review.mp4"), ("60/1", 60))
            for path, x, y in (("review.mp4", 80, 114), (brand.COVER, 375, 316)):
                # Sample the yellow icon away from the question mark.
                import subprocess
                data = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error",
                    "-i", str(d/path), "-vf", f"crop=40:20:{x-20}:{y-10},format=rgb24",
                    "-frames:v", "1", "-f", "rawvideo", "-"])
                self.assertGreater(sum(r > 185 and g > 145 and b < 115
                    for r,g,b in zip(data[::3], data[1::3], data[2::3])), 80)
            shutil.copyfile(d/"cover.jpg", d/brand.COVER)
            with self.assertRaisesRegex(ValueError, "Changed review"):
                finish.inspect(self.p, d)
