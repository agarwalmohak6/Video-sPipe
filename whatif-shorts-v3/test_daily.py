import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from covers import install_cover, moon_plan, validate_plan
from daily import episode, pacing, package
from episode import Cue, SHOTS, TITLE
from speech import caption_groups
from story import ROOT


class DailyTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.mirror = episode('mirror')
        self.path = ROOT/'assets'/'mirror-cover.jpg'
        self.plan = json.loads(self.path.with_suffix('.json').read_text())

    def test_approved_covers(self):
        pilot = install_cover(moon_plan(), self.out, TITLE, SHOTS, pilot=True)
        self.assertEqual(pilot['headline'], 'TWICE AS WIDE?')
        cover = install_cover(self.plan, self.out, self.mirror.TITLE, self.mirror.BEATS, path=self.path)
        self.assertEqual(cover['headline'], 'IT WAVED FIRST')
        self.assertNotEqual(pilot['sha256'],cover['sha256'])

    def test_different_story_or_reused_moon_cover(self):
        with self.assertRaisesRegex(ValueError,'different episode'):
            validate_plan(moon_plan(), self.mirror.TITLE, self.mirror.BEATS)
        self.plan['checked_sha256'] = moon_plan()['checked_sha256']
        with self.assertRaisesRegex(ValueError,'pilot artwork'):
            install_cover(self.plan, self.out, self.mirror.TITLE, self.mirror.BEATS)

    def test_unchecked_mobile_or_stale_jpeg(self):
        self.plan['review']['mobile_readable'] = False
        with self.assertRaisesRegex(ValueError,'180 by 320'):
            validate_plan(self.plan,self.mirror.TITLE,self.mirror.BEATS)
        self.plan['review']['mobile_readable'] = True
        self.plan['checked_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError,'artwork changed'):
            install_cover(self.plan, self.out, self.mirror.TITLE, self.mirror.BEATS, path=self.path)
        self.assertFalse((self.out/'thumbnail.jpg').exists())

    def test_concepts_reference_actual_beats(self):
        self.plan['concepts'][1]['shot'] = 99
        with self.assertRaisesRegex(ValueError,'real shot'):
            validate_plan(self.plan,self.mirror.TITLE,self.mirror.BEATS)

    def test_validate_module(self):
        with self.assertRaisesRegex(ValueError,'local episode name'):
            episode('../mirror')

    def test_private_outputs(self):
        with self.assertRaises(FileExistsError):
            package('mirror',self.out)
        run = self.out/'run'
        with patch('daily.timeline',side_effect=ValueError('voice failed')):
            with self.assertRaisesRegex(ValueError,'voice failed'):
                package('mirror',run)
        self.assertFalse(run.exists())

    def test_short_caption_rejected(self):
        with self.assertRaisesRegex(ValueError,'readable captions'):
            caption_groups(['too','fast'], [.13,.34])
        self.assertEqual(caption_groups(['So','I','tapped','back.'],[.35,.53,.88,1.30]), ())

    def test_timing_and_final_hold(self):
        shots = [(i*120,(i+1)*120,'Action',(0,0,200,200)) for i in range(10)]
        def lines(n=10, duration=2.9):
            ends = tuple(duration*(j+1)/n for j in range(n))
            return [Cue(i*4., ' '.join(['word']*n), ends) for i in range(10)]
        self.assertEqual(pacing(lines(),shots),150)
        with self.assertRaisesRegex(ValueError, 'delivery'):
            pacing(lines(11),shots)
        with self.assertRaisesRegex(ValueError, 'final beat'):
            pacing(lines(duration=3.5),shots)
        with self.assertRaisesRegex(ValueError, 'Retime'):
            pacing(lines()[:8],shots[:8])
