"""Render one isolated, offline WhatIfShorts development preview."""
import argparse
from functools import partial
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import platform
import subprocess
import tempfile

import cairo
import numpy
import PIL
import scipy

from review import inspect, preflight
from sound import mix, narration
from story import ROOT, COUNT, FPS, W, H, HASHES, frame


def draw(index, lines, painter):
    return painter(index, lines).tobytes()


def evidence(lines, voice):
    source = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.glob('*.py'))}
    revision = None
    if (ROOT.parent/'.git').exists():
        clean = subprocess.check_output(['git', 'status', '--porcelain', '--', '.'], cwd=ROOT)
        if not clean:
            revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    return {'backend':'WhatIfShorts Moon CPU v0.1', 'source_sha256':source,
            'commit_if_clean':revision, 'asset_sha256':HASHES, 'model':None,
            **voice,
            'python':platform.python_version(), 'numpy':numpy.__version__, 'scipy':scipy.__version__,
            'pillow':PIL.__version__, 'pycairo':cairo.version, 'cairo':cairo.cairo_version_string(),
            'ffmpeg':subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
            'words':[{'text':word, 'start':round(line.start+a, 3), 'end':round(line.start+b, 3)}
                     for line in lines for word, a, b in zip(line.text.split(), (0,)+line.ends, line.ends)]}


def encode(movie, audio, workers, lines, *, count=COUNT, painter=frame, crf=16):
    command = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', f'{W}x{H}', '-r', str(FPS), '-i', 'pipe:0', '-i', audio, '-map', '0:v', '-map', '1:a',
               '-vf', 'scale=out_color_matrix=bt709,format=yuv420p', '-colorspace', 'bt709',
               '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:v', 'libx264', '-crf', str(crf),
               '-threads', '4', '-preset', 'fast', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', movie]
    with mp.get_context('spawn').Pool(workers) as pool, subprocess.Popen(command, stdin=subprocess.PIPE) as enc:
        try:
            # Bounded batches keep the memory footprint independent of video length.
            for start in range(0, count, 12):
                for buf in pool.imap(partial(draw, lines=lines, painter=painter), range(start, min(count, start+12))):
                    enc.stdin.write(buf)
                if start % 120 == 0 or start+12 >= count:
                    print(f'Rendered through frame {min(start+12, count)-1}', flush=True)
        finally:
            enc.stdin.close()
        if enc.wait():
            raise RuntimeError('Could not encode preview')


def render(output, workers, voice_dir=None):
    preflight()
    lines, takes, voice = narration(voice_dir)
    preflight(lines)
    # Never reuse an old review or accidentally overwrite a previous run.
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        tmp = Path(scratch)
        movie = tmp/'WhatIfShorts-Moon-V3.mp4'
        audio = tmp/'scratch.wav'
        mix(audio, lines, takes, voice_dir is None)
        encode(movie, audio, workers, lines)
        report = {**evidence(lines, voice), **inspect(movie, lines)}
        (output/'review.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
        movie.rename(output/movie.name)
        print(f'Preview only. Evidence in {output}/review.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='A new directory for one review run')
    parser.add_argument('--workers', type=int, choices=range(1, 9), default=3)
    parser.add_argument('--voice-dir', type=Path, help='Local WAV takes and words.json')
    args = parser.parse_args()
    render(args.output, args.workers, args.voice_dir)

