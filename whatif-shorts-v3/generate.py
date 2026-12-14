"""Generate one review package from the authored V3 Moon episode."""
import argparse
import json
from pathlib import Path
import tempfile

from PIL import Image, ImageDraw

from episode import COUNT, FPS, LINES, SHOTS, SOURCES, TITLE, frame
from harbor import coast
from neural import CACHE, neural_voice
from preview import encode, evidence
from review import inspect, preflight, require
from sound import mix, narration
from story import GOLD, H, W, caption_end, font, label, logo

MOVIE = 'WhatIfShorts-Moon-Pilot.mp4'


def check(lines=LINES):
    preflight(lines, count=COUNT, shots=SHOTS)
    require(35 <= COUNT / FPS <= 45, 'Outside the pilot duration range')
    require(len(lines) == len(LINES), 'Missing narration')
    for cue in lines:
        edges = (0,) + cue.cuts + (len(cue.ends),)
        require(all(a < b for a, b in zip(edges, edges[1:])), 'Invalid caption cuts')
        for a, b, words, offsets in cue.cues():
            require(b > a and words, 'Empty cue')
            require(font(52).getlength(' '.join(words)) <= 865, 'Caption too long for safe area')


def stamp(seconds):
    minutes, ms = divmod(round(1000*seconds), 60000)
    return f'00:{minutes:02d}:{ms//1000:02d},{ms%1000:03d}'


def captions(lines):
    blocks = []
    for i, line in enumerate(lines):
        for a, b, words, _ in line.cues():
            b = caption_end(lines, i, b, COUNT)
            blocks.append(f"{len(blocks)+1}\n{stamp(a)} --> {stamp(b)}\n{' '.join(words)}\n")
    return '\n'.join(blocks)


def thumbnail():
    im = coast(1.93)
    im.alpha_composite(logo(), (32,76))
    label(im, (510, 1372), 'DOUBLE THE', 113, 'white', 11)
    label(im, (510, 1556), 'MOON?', 190, GOLD, 13)
    return im.convert('RGB')


def storyboard(lines):
    # One frame per shot, with the exact frame time under each image.
    out = Image.new('RGB', (1460, 3*559+124), '#080f21')
    draw = ImageDraw.Draw(out)
    draw.text((26, 24), 'WhatIfShorts   /   MOON PILOT', font=font(43), fill='white')
    draw.text((1422, 58), f'{COUNT/FPS:g} SEC    •    {len(SHOTS)} SHOTS', fill=GOLD, font=font(30), anchor='rm')
    for i, (a,b,*_) in enumerate(SHOTS):
        n = a+round((b-a)*.68)
        x,y = 24+284*(i%5), 112+559*(i//5)
        out.paste(frame(n, lines).resize((270,480), Image.Resampling.LANCZOS), (x,y))
        draw.text((x,y+491), f'{i+1:02d}', font=font(24), fill=GOLD)
        draw.text((x+270,y+491), f'{n/FPS:.2f} s', font=font(24), fill='white', anchor='ra')
    return out


def package(output, workers=3, voice_dir=None, assets=CACHE):
    check()
    if output.exists():
        raise FileExistsError('Use a new output directory for each generation')
    output.parent.mkdir(exist_ok=True, parents=True)
    if voice_dir is None:
        lines, takes, voice = neural_voice(LINES, assets)
    else:
        lines, takes, voice = narration(voice_dir, LINES, COUNT/FPS)
    check(lines)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        temp = Path(staging)
        folder = temp/'package'
        folder.mkdir()
        movie, audio = folder/MOVIE, temp/'mix.wav'
        mix(audio, lines, takes, scratch=False, count=COUNT)
        encode(movie, audio, workers, lines, count=COUNT, painter=frame, crf=19)
        report = evidence(lines, voice)
        report['backend'] = 'WhatIfShorts V3 Moon pilot CPU v0.4'
        report['words_per_minute'] = round(len(report['words']) * 60 * FPS / COUNT, 1)
        report.update(inspect(movie, lines, count=COUNT, shots=SHOTS))
        script = {'title':TITLE, 'sources':SOURCES, 'fps':FPS, 'duration':COUNT/FPS,
                  'assumptions':['Fixed initial center-to-center distance', 'Constant mean density',
                                 'Sizes, separations and time intervals are schematic',
                                 'Illustrative local water levels without a numerical forecast'],
                  'script':[{'start':line.start, 'end':round(line.start+line.ends[-1],3),
                             'text':line.text} for line in lines],
                  'shots':[{'from':a,'until_exclusive':b,'action':action} for a,b,action,_ in SHOTS]}
        for name, data in [('script', script), ('review', report)]:
            (folder/f'{name}.json').write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
        (folder/'captions.srt').write_text(captions(lines), encoding='utf-8')
        thumbnail().save(folder/'thumbnail.png')
        storyboard(lines).save(folder/'storyboard_preview.jpg', quality=91)
        with Image.open(folder/'thumbnail.png') as im:
            require(im.size == (W,H), 'Bad thumbnail dimensions')
            im.verify()
        (folder/'README.md').write_text(
            f'# {TITLE}\n\nReview cut · {COUNT/FPS:g} seconds · 1080 × 1920 · 30 fps\n\n'
            f'Voice track — {voice["voice"]}.\n\n'
            'Watch the MP4 with sound and again muted. Captions are already visible. '
            'The SRT is included for editing. Check that the eight icons read as equivalent mass '
            'and compare the waterlines on the open coast and in the bay. The water levels are illustrative. Sizes, distances and time are compressed.\n\n'
            'See script.json for sources and review.json for technical measurements. '
            'The voice, rights, editorial review and owner approval are still pending.\n',
            encoding='utf-8')
        if output.exists():
            raise FileExistsError('Output appeared while rendering')
        folder.rename(output)
    print('One review package complete', output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--workers', type=int, choices=range(1,9), default=3)
    parser.add_argument('--voice-dir', type=Path)
    parser.add_argument('--assets', type=Path, default=CACHE, help='Local Kokoro directory')
    args = parser.parse_args()
    package(args.output, args.workers, args.voice_dir, args.assets)
