import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np

import review
from story import COUNT, FPS, H, W, LINES, frame


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.video = dict(codec_type='video', width=W, height=H, pix_fmt='yuv420p',
                          codec_name='h264', avg_frame_rate='30/1', r_frame_rate='30/1',
                          duration='10.0', start_time='0', nb_frames='300')
        self.audio = dict(codec_type='audio', codec_name='aac', channels=2,
                          sample_rate='48000', duration='10.0', start_time='0')

    def test_contract(self):
        review.preflight()
        self.assertEqual(review.streams({'streams':[self.video, self.audio]})['fps'], FPS)

    def test_word_count(self):
        with patch.object(review, 'LINES', [replace(LINES[0], text='Truncated')]):
            with self.assertRaisesRegex(ValueError, 'word timestamp'):
                review.preflight()

    def test_word_order(self):
        with patch.object(review, 'LINES', [replace(LINES[0], ends=LINES[0].ends[::-1])]):
            with self.assertRaisesRegex(ValueError, 'word order'):
                review.preflight()

    def test_missing_audio(self):
        with self.assertRaisesRegex(ValueError, 'one audio'):
            review.streams({'streams':[self.video]})

    def test_wrong_picture_format(self):
        for changes in ({'nb_frames':'299'}, {'width':720}, {'r_frame_rate':'24/1'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                review.streams({'streams':[self.video | changes, self.audio]})

    def test_audio_drift(self):
        for changes in ({'duration':'9.9'}, {'start_time':'0.15'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                review.streams({'streams':[self.video, self.audio | changes]})

    def test_silence_and_clipping(self):
        for v in [0., 1.]:
            with self.subTest(v=v), self.assertRaises(ValueError):
                review.measure_audio(np.full((480000, 2), v, dtype='f'))

    def test_motion_and_corruption(self):
        frames = np.random.default_rng(124).integers(
            0, 255, size=(COUNT, H//review.SCALE, W//review.SCALE), dtype=np.uint8)
        self.assertEqual(len(review.motion(frames)), 5)
        frames[125] = 0
        with self.assertRaisesRegex(ValueError, 'Black frame'):
            review.motion(frames)

    def test_frozen_subject_with_moving_caption_and_sky(self):
        frames = np.random.default_rng(18).integers(
            0, 255, size=(COUNT, H//review.SCALE, W//review.SCALE), dtype=np.uint8)
        frames[10:31, 120:223, :] = frames[9, 120:223, :]
        with self.assertRaisesRegex(ValueError, 'Insufficient motion'):
            review.motion(frames)

    def test_last_frame_and_reproducibility(self):
        self.assertEqual(frame(299).size, (1080, 1920))
        self.assertEqual(frame(299).tobytes(), frame(299).tobytes())


if __name__=='__main__':
    unittest.main()

