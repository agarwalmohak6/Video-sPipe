"""No real permission, media, remote writes or production assets are used."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

import finishing as f
import motion
import voice
import v4


class Tests(unittest.TestCase):
    def setUp(self):
        self.cards = v4.read(v4.ROOT / "pitches.json")
        self.p = self.cards[0]
        self.fake = dict(self.p, id="unit-test", subject="Dummy", reveal="Dummy result")
        self.ticket = dict(id="unit-test", digest=v4.digest(self.fake), decision="approved",
                           scope=v4.SCOPE, date_ist="2001-01-01", by="user", reply="test fixture")
        beats = [{"stage": stage, "start": 8 if i == 1 else i*10, "visual": "test", "claims": self.fake["core"],
                  "captions": [{"start": i*10+j*2, "end": i*10+j*2+1.5,
                                "text": "एक दो", "emphasis": 1}
                               for j in range(4 if i in (0,4) else 5)]}
                 for i, stage in enumerate(v4.FORMATS[self.fake["format"]])]
        self.edit = dict(digest=v4.digest(self.fake), voice="test", rights="test", beats=beats,
                         cover=dict(claims=self.fake["core"], headline="", frame_reason="test"))

    def test_stop_before_tts(self):
        with TemporaryDirectory() as tmp, patch.object(v4, "WORK", Path(tmp)):
            with self.assertRaisesRegex(ValueError, "HOLD"):
                voice.synthesize(self.fake, "audition", .94)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_take_checks(self):
        line = {"text":"एक दो", "claims":self.p["core"]}
        script = {"digest":v4.digest(self.fake), "takes":[line]}
        self.assertEqual(voice.takes(self.fake, script), [line])
        for key, bad in (("claims", ["x"]), ("text", "एक 2")):
            with patch.dict(line, {key:bad}), self.assertRaises(ValueError):
                voice.takes(self.fake, script)

    def test_sources(self):
        v4.validate(self.cards)
        self.p["claims"]["lift"] = ["Unlinked", "missing"]
        with self.assertRaises(ValueError):
            v4.validate(self.cards)

    def test_primary(self):
        for value in self.p["sources"].values():
            value[0] = "reporting"
        with self.assertRaises(ValueError):
            v4.validate(self.cards)

    def test_duplicates(self):
        twin = dict(self.p, id="other")
        with self.assertRaises(ValueError):
            v4.validate([self.p, twin])

    def test_variety(self):
        recent = dict(self.p, id="old", subject="other", reveal="other")
        self.assertNotEqual(v4.rank(self.cards, [recent])[0]["format"], self.p["format"])
        self.assertNotIn(self.p, v4.rank(self.cards, [self.p]))

    def test_closed(self):
        with TemporaryDirectory() as tmp, patch.object(v4, "WORK", Path(tmp)):
            for card in self.cards:
                with self.assertRaises(ValueError):
                    v4.prepare(card)
                with self.assertRaises(ValueError):
                    f.assemble(card, Path(tmp))
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_receipt(self):
        v4.gate(self.fake, self.ticket)
        for field, wrong in [("decision", "pending"), ("scope", "all"), ("by", "assistant"),
                             ("reply", ""), ("id", "other"), ("digest", "old")]:
            with self.assertRaises(ValueError):
                v4.gate(self.fake, dict(self.ticket, **{field:wrong}))
        for key in ("reveal", "lead", "question", "avoid"):
            with self.assertRaises(ValueError):
                v4.gate(dict(self.fake, **{key:"changed"}), self.ticket)

    def test_one_project(self):
        with TemporaryDirectory() as tmp, patch.object(v4, "WORK", Path(tmp)):
            folder = Path(tmp) / "unit-test"
            folder.mkdir()
            v4.write(folder / "approval.json", self.ticket)
            self.assertTrue(v4.prepare(self.fake).is_file())
            with self.assertRaises(ValueError):
                v4.prepare(self.fake)
            v4.write(folder / "delivered.json", {})
            with self.assertRaises(ValueError):
                v4.authorized(self.fake)

    def test_subtitles(self):
        ass = f.timeline(self.fake, self.edit, 50)
        self.assertIn("एक", ass)
        self.assertIn("दो", ass)
        self.assertEqual(f.stamp(59.999), "0:01:00.00")
        for text in ("Diagram not to scale", "TEMP TEXT", "bad\nline", r"{\pos(0,0)}"):
            with self.assertRaises(ValueError):
                f.clean(text)

    def test_captions(self):
        cue = self.edit["beats"][0]["captions"][0]
        for key, value in [("start", 1.2), ("end", 3.9), ("emphasis", 4), ("text", "a b c d e f")]:
            with patch.dict(cue, {key: value}), self.assertRaises(ValueError):
                f.timeline(self.fake, self.edit, 50)

    def test_outro(self):
        self.edit["beats"][-1]["captions"][-1]["end"] = 49.9
        with self.assertRaisesRegex(ValueError, "breathe"):
            f.timeline(self.fake, self.edit, 50)

    def test_unsupported(self):
        self.edit["cover"]["claims"] = ["invented"]
        with self.assertRaises(ValueError):
            f.timeline(self.fake, self.edit, 50)

    def test_speed(self):
        for b in self.edit["beats"]:
            for cue in b["captions"]:
                cue["text"] = "a b c d e"
        with self.assertRaisesRegex(ValueError, "fast"):
            f.timeline(self.fake, self.edit, 50)

    def test_media_specs(self):
        video = dict(codec_type="video", codec_name="h264", pix_fmt="yuv420p", width=1080,
                     height=1920, avg_frame_rate="30/1", duration="50")
        self.assertEqual(f.picture({"streams":[video]}, "final"), 50.)
        with self.assertRaises(ValueError):
            f.picture({"streams":[dict(video, width=720)]}, "final")
        with self.assertRaises(ValueError):
            f.audio_length({"streams":[]}, "aac")
        self.assertNotIn("-shortest", f.encode_args("out.mp4"))

    def test_delivery(self):
        with TemporaryDirectory() as tmp, patch.object(v4, "ROOT", Path(tmp)), patch.object(
                f, "inspect", return_value={"sha256":"local"}):
            root = Path(tmp)
            v4.write(root/"history.json", [])
            v4.write(root/"edit.json", {"hashes":{"cover.jpg":"cover"}})
            delivery = dict(remote_sha256="local", remote_cover_sha256="cover", watched=True,
                            shared=False, date_ist="2001-01-01")
            for k,v in [("shared", True), ("watched", False), ("remote_sha256","other")]:
                with self.assertRaises(ValueError):
                    v4.record(self.fake, root, dict(delivery, **{k:v}))
            self.assertEqual(v4.history(), [])
            v4.record(self.fake, root, delivery)
            self.assertEqual(v4.rank([self.fake], v4.history()), [])
            with self.assertRaises(ValueError):
                v4.record(self.fake, root, delivery)

    def test_mapping(self):
        route = motion.route_xy([(0,0),(0,10),(10,10)], (0,0,10,10))
        self.assertGreater(route[0][1], route[1][1])
        self.assertLess(route[1][0], route[2][0])
        self.assertEqual(motion.follow(route, 1), route)
        self.assertEqual(motion.follow([(0,0),(0,2),(2,2)], .75)[-1], (1,2))
        with self.assertRaises(ValueError):
            motion.route_xy([(0,80)], (-20,-20,20,20))

    def test_animation(self):
        obj = Mock()
        motion.keyframe(obj, "location", 1, 31, (0,0,0), (1,2,3))
        self.assertEqual(obj.location, (1,2,3))
        self.assertEqual(obj.keyframe_insert.call_count, 31)
        self.assertEqual(motion.ease(.5), .5)


if __name__ == "__main__":
    unittest.main()
