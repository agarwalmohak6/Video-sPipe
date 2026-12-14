from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from episode import COUNT, FPS, LINES, SHOTS
from generate import captions, check, package
from review import streams


class EpisodeTests(TestCase):
    def test_complete_timeline(self):
        check()
        self.assertEqual((COUNT, len(SHOTS)), (1335,14))
        self.assertEqual(SHOTS[-1][1], COUNT)

    def test_bad_caption_split(self):
        line = replace(LINES[0], cuts=(4,4))
        with self.assertRaisesRegex(ValueError, 'caption cuts'):
            check((line,)+LINES[1:])

    def test_all_words_in_srt(self):
        captions_only = [block.splitlines()[-1] for block in captions(LINES).strip().split('\n\n')]
        self.assertEqual(' '.join(captions_only), ' '.join(line.text for line in LINES))

    def test_reject_short_preview(self):
        video = dict(codec_type='video', width=1080, height=1920, pix_fmt='yuv420p',
                     codec_name='h264', avg_frame_rate='30/1', r_frame_rate='30/1',
                     duration='10.0', start_time='0', nb_frames='300')
        audio = dict(codec_type='audio', codec_name='aac', channels=2,
                     sample_rate='48000', duration='10.0', start_time='0')
        with self.assertRaisesRegex(ValueError, 'frame count'):
            streams({'streams':[video,audio]}, COUNT)

    def test_existing_run_protected(self):
        with TemporaryDirectory() as folder, self.assertRaises(FileExistsError):
            package(Path(folder))

    def test_failure_leaves_no_deliverable(self):
        with TemporaryDirectory() as folder:
            run = Path(folder)/'trial'
            with patch('generate.neural_voice',return_value=(LINES, [], {})), patch(
                    'generate.mix',side_effect=ValueError('audio failed')):
                with self.assertRaisesRegex(ValueError,'audio failed'):
                    package(run)
            self.assertFalse(run.exists())

    def test_full_pilot_requires_neural_assets_or_explicit_takes(self):
        with TemporaryDirectory() as tmp, patch('generate.narration') as fallback:
            out = Path(tmp)/'pilot'
            with self.assertRaisesRegex(FileNotFoundError, 'neural voice'):
                package(out, assets=Path(tmp))
            fallback.assert_not_called()
            self.assertFalse(out.exists())

    def test_unexpected_voice_rejected(self):
        from neural import neural_voice
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/'kokoro.onnx').write_bytes(b'wrong model')
            with self.assertRaisesRegex(ValueError, 'Unexpected voice asset'):
                neural_voice(LINES, folder)

    def test_authored_neural_track(self):
        from neural import VOCAB
        for i, cue in enumerate(LINES):
            a, b = cue.crop
            self.assertTrue(0 < len(cue.phones) <= 510)
            self.assertFalse(set(cue.phones)-set(VOCAB))
            self.assertAlmostEqual((b-a)/24000-cue.ends[-1], .032, delta=.001)
            end = cue.start + (b-a)/24000
            if i+1 < len(LINES):
                self.assertLess(end, LINES[i+1].start)
            self.assertTrue(all(b-a >= .60 for a,b,*_ in cue.cues()))
        self.assertGreater(COUNT/FPS-end, .80)
        self.assertLess(SHOTS[-1][0]/FPS, LINES[-1].start)

    def test_two_coasts_share_a_baseline_then_diverge(self):
        from illustrations import coast_levels
        a, b = coast_levels(0)
        self.assertEqual(a, b)
        open_water, bay = coast_levels(4.5)
        self.assertLess(bay, open_water)
        self.assertLess(open_water, a)

    def test_caption_reading_time_and_pace(self):
        from story import caption_end
        words = sum(len(line.text.split()) for line in LINES)
        self.assertLessEqual(60*FPS*words/COUNT, 155)
        last = 0
        for i, line in enumerate(LINES):
            for start, end, *_ in line.cues():
                self.assertLessEqual(last, start)
                last = caption_end(LINES, i, end, COUNT)
                self.assertGreaterEqual(last-start, .80)
        self.assertEqual(last, COUNT/FPS)

    def test_no_scene_headings_or_production_notes(self):
        from episode import frame
        # Only arithmetic may be added to the animation beyond the logo and captions.
        with patch('illustrations.label') as chart, patch('story.label') as icons:
            for start, end, *_ in SHOTS:
                frame(start+int(.72*(end-start)))
        labels = [call.args[2] for m in (chart, icons) for call in m.call_args_list]
        self.assertIn('8×', labels)
        for label in labels:
            self.assertRegex(label, r'^[0-9× ]+$')
