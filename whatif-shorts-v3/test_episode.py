from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from episode import COUNT, LINES, SHOTS
from generate import captions, check, package
from review import streams


class EpisodeTests(TestCase):
    def test_complete_timeline(self):
        check()
        self.assertEqual((COUNT, len(SHOTS)), (1200,14))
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
            with patch('generate.narration',return_value=(LINES, [], {})), patch(
                    'generate.mix',side_effect=ValueError('audio failed')):
                with self.assertRaisesRegex(ValueError,'audio failed'):
                    package(run)
            self.assertFalse(run.exists())
