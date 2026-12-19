import shutil
import subprocess
import unittest
import branding


class CutMarks(unittest.TestCase):
    def test_default_repositions_only_at_cuts(self):
        for key in ("shots", "beats"):
            edit = {key: [{"start": s} for s in (0, 1.9, 3.7, 5, 7)]}
            marks = branding.cut_marks(edit)
            self.assertEqual([m[:2] for m in marks], [(0, 3.7), (3.7, 7), (7, None)])
            self.assertEqual(len({m[2:] for m in marks}), 3)

    def test_reject_bad_rows(self):
        for rows in ([], [[0, 2, 140, 400]], [[0, 1, 640, 1360]],
                     [[0, 1, 140, 520]] * 2, [[0, 1, "x", 550]]):
            with self.assertRaises(ValueError):
                branding.cut_marks(dict(shots=[dict(start=0)], watermarks=rows))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_real_frames_move_and_leave_prop_gap(self):
        marks = branding.cut_marks(dict(shots=[dict(start=i/4) for i in range(4)],
                                       watermarks=[[0, 2, 180, 402], [3, 4, 620, 910]]))
        cmd = branding.video_args(marks=marks)
        graph = cmd[cmd.index("-filter_complex")+1]
        data = subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
            "color=black:s=1080x1920:r=4:d=1", "-f", "lavfi", "-i", "anullsrc=d=1",
            *cmd[:cmd.index("-map")], "-map", "[v]", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
        def visible(i, x, y):
            return any(max(data[k:k+190]) > 40 for r in range(y, y+50)
                       for k in [(i*1920+r)*1080+x])
        self.assertEqual(len(data), 1080*1920*4)
        self.assertEqual([visible(i, 180, 402) for i in range(4)], [True, True, False, False])
        self.assertEqual([visible(i, 620, 910) for i in range(4)], [False, False, False, True])
        self.assertTrue(all(visible(i, 48, 84) for i in range(4)))
