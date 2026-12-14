import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

import numpy as np

from sound import SR, narration
from story import LINES


class VoiceTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.timing = [{'text': line.text, 'ends': list(line.ends)} for line in LINES]
        self.save()

    def save(self):
        (self.root/'words.json').write_text(json.dumps(self.timing))

    def test_voice_replacement(self):
        self.timing[0]['ends'][2] += .01
        self.save()
        for i, line in enumerate(LINES, 1):
            times = np.arange(int(SR*(line.ends[-1]+.01))) / SR
            samples = (np.sin(2*np.pi*215*times)*5000).astype('<i2')
            with wave.open(str(self.root/f'{i:02d}.wav'), 'wb') as f:
                f.setparams((1, 2, SR, 0, 'NONE', 'NONE'))
                f.writeframes(samples.tobytes())
        lines, takes, evidence = narration(self.root)
        self.assertEqual(len(lines), 5)
        self.assertEqual(len(takes), 5)
        self.assertAlmostEqual(lines[0].ends[2], .41)
        self.assertEqual(len(evidence['voice_sha256']), 6)

    def test_no_silent_fallback(self):
        with self.assertRaises(FileNotFoundError):
            narration(self.root)

    def test_misaligned_cue(self):
        self.timing[0]['ends'][-1] += .30
        self.save()
        with self.assertRaisesRegex(ValueError, 'misses a visual cue'):
            narration(self.root)

    def test_wrong_text(self):
        self.timing[0]['text']='Different script'
        self.save()
        with self.assertRaisesRegex(ValueError, 'script differs'):
            narration(self.root)
