"""Offline regression checks. No test authorizes synthesis or upload."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from email.message import Message

import finishing, guddu, illustration, v4, voice


class Documentary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for key, val in (("WORK", self.root/"private"), ("ROOT", self.root)):
            obj = patch.object(v4, key, val)
            obj.start()
            self.addCleanup(obj.stop)
        self.classic = v4.read(Path(__file__).with_name("pitches.json"))[0]
        v4.write(self.root/"pitches.json", [self.classic])
        v4.write(self.root/"history.json", [])
        self.p = v4.proposals()[0]
        self.dir = v4.WORK/self.p["id"]
        self.dir.mkdir(parents=True)
        self.ticket = dict(id=self.p["id"], decision="approved", scope=v4.SCOPE,
                           date_ist="2000-01-01", by="user", reply="test fixture",
                           digest=v4.digest(self.p))
        self.script = "एक दो तीन चार"
        self.meta = dict(provider="ElevenLabs", voice_id=guddu.VOICE_ID, voice="Guddu",
                         digest=v4.digest(self.p), script_sha256=guddu.text_hash(self.script),
                         model=guddu.MODEL, source="import", settings="test", listened=True,
                         pronunciation_notes="unit test", take_sha256="bad")
        self.cues = [dict(text=self.script, start=.12, end=1.7)]

    def prepare(self):
        v4.write(self.dir/"approval.json", self.ticket)
        v4.prepare(self.p)
        (self.dir/"script.txt").write_text(self.script)
        v4.write(self.dir/"voice-review.json", self.meta)

    def test_default_and_classic(self):
        self.assertEqual(v4.profile(self.p)["voice"], "Guddu")
        self.assertNotEqual(v4.digest(self.p), v4.digest(self.classic))
        v4.write(self.dir/"approval.json", dict(self.ticket, digest=v4.digest(self.classic)))
        self.assertEqual(v4.proposals(), [self.classic])
        with self.assertRaises(ValueError):
            v4.authorized(self.p)

    def test_private_card(self):
        v4.write(self.dir.parent/"pitches.json", [])
        d = v4.WORK/"other"
        d.mkdir()
        v4.write(d/"proposal.json", dict(self.classic, id="other", subject="Other project",
                 reveal="Other answer", lead="Second question?", question="Another one?"))
        self.assertEqual(v4.choose("other")["profile"], "guddu")

    def test_authorization(self):
        with self.assertRaisesRegex(ValueError, "HOLD"):
            guddu.generate(self.p, spend=True)
        self.prepare()
        with self.assertRaisesRegex(ValueError, "credits"):
            guddu.generate(self.p)
        with patch.dict(guddu.os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "credential"):
            guddu.generate(self.p, spend=True)
        with self.assertRaisesRegex(ValueError, "requires ElevenLabs"):
            voice.synthesize(self.p, "hm_omega", .94)

    def test_voice_binding(self):
        self.prepare()
        with self.assertRaises(FileNotFoundError):
            guddu.verify(self.p, self.dir)
        (self.dir/"guddu.mp3").write_bytes(b"test")
        for bad in [{"voice": "other"}, {"model":"different"}, {"script_sha256":"changed"},
                    {"settings":""}, {"voice_id":"wrong"}, {"listened":False}, {}]:
            v4.write(self.dir/"voice-review.json", dict(self.meta, **bad))
            with self.assertRaises(ValueError):
                guddu.verify(self.p, self.dir)

    def test_mock_synthesis(self):
        self.prepare()
        fake = Mock()
        headers = Message()
        headers["Content-Type"] = "audio/mpeg"
        fake.headers = headers
        fake.read.return_value = b"z"*4096
        opener = Mock()
        opener.open.return_value = unittest.mock.MagicMock()
        opener.open.return_value.__enter__.return_value = fake
        with patch.dict(guddu.os.environ, {"ELEVENLABS_API_KEY":"test-fixture"}), \
             patch.object(guddu.request,"build_opener",return_value=opener), \
             patch.object(finishing,"probe",return_value={"streams":[dict(
                 codec_type="audio",codec_name="mp3",duration="168")]}):
            path = guddu.generate(self.p, spend=True)
            self.assertEqual(path.stat().st_size, 4096)
            req = opener.open.call_args.args[0]
            self.assertIn("/"+guddu.VOICE_ID+"?", req.full_url)
            self.assertEqual(guddu.json.loads(req.data)["model_id"], "eleven_v4")
            with self.assertRaises(ValueError):
                guddu.generate(self.p, spend=True)
            self.assertEqual(opener.open.call_count, 1)
            self.assertFalse(v4.read(self.dir/"generation.json")["listened"])

    def test_subtitles(self):
        self.assertIn("00:00:00,120", guddu.srt(self.cues, self.script))
        with self.assertRaises(ValueError):
            guddu.srt(self.cues, "एक")
        self.assertNotIn("-vf", finishing.documentary_args("review.mp4"))

    def test_duration_pace_and_end(self):
        p = self.p
        claims = p["core"]
        starts = [0, 7, 53, 122, 157]
        beats = [dict(start=a, stage=tag, claims=claims, visual="action",
                      captions=[dict(start=a, end=a+1, text="एक दो")])
                 for a, tag in zip(starts, v4.FORMATS[p["format"]])]
        beats[-1]["captions"].append(dict(start=167, end=168.5, text="एक दो"))
        edit = dict(digest=v4.digest(p), voice="Guddu", rights="test", beats=beats,
                    shots=[dict(start=j*3, action="paint") for j in range(55)],
                    cover=dict(headline="Question?", claims=claims, frame_reason="test"))
        finishing.timeline(p, edit, 170)
        for duration in (169, 176):
            with self.assertRaises(ValueError):
                finishing.timeline(p, edit, duration)
        with patch.dict(guddu.PROFILE, {"max_wpm":1}):
            with self.assertRaisesRegex(ValueError, "fast"):
                finishing.timeline(p, dict(edit,digest=v4.digest(p)),170)
        beats[-1]["captions"][-1]["end"] = 169.45
        with self.assertRaisesRegex(ValueError, "breathe"):
            finishing.timeline(p,edit,170)

    def test_picture_and_drift(self):
        self.assertEqual(illustration.validate_cuts([0,1.5],3),[(0,90),(90,180)])
        with self.assertRaises(ValueError):
            illustration.validate_cuts([0,2,1],3)
        with patch.object(finishing, "probe", return_value={}), \
             patch.object(finishing, "picture", return_value=170), \
             patch.object(finishing, "audio_length", return_value=169.91), \
             self.assertRaisesRegex(ValueError, "unsynchronized"):
            finishing.check_output(self.dir/"movie",170)


class Mix(unittest.TestCase):
    def test_pause_and_loudness(self):
        try:
            import soundstage
            import numpy as np
        except ImportError:
            self.skipTest("Optional audio tools unavailable")
        x = np.zeros(48000)
        x[2400:9990] = .2
        x[33600:44000] = -.2
        with self.assertRaises(ValueError):
            soundstage.pace(x, {.12:.25}, 3)
        with self.assertRaises(ValueError):
            soundstage.pace(x, {.5:.25}, 2)
        y, clock = soundstage.pace(x, {.5:.25}, 3)
        self.assertAlmostEqual(clock(.2), .36)
        self.assertAlmostEqual(clock(.9), 1.31)
        self.assertEqual(y[round(clock(.9)*48000)], -.2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"sound.wav"
            score = np.zeros((len(y),2))
            with self.assertRaises(ValueError):
                soundstage.mix(path,y,score,score[:-1])
            soundstage.mix(path,y,score,score)
            self.assertTrue(path.exists())
            with self.assertRaises(FileExistsError):
                soundstage.mix(path,y,score,score)
