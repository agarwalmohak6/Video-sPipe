"""Render one locally authored WhatIfShorts episode into a private review package."""
import argparse
from functools import partial
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageDraw

from covers import install_cover
from generate import captions
from neural import CACHE, FILES, REVISION, SOURCE
from preview import encode, evidence
from review import inspect, preflight, require
from sound import mix
from speech import timeline
from story import caption, font, logo, verify_assets, FPS, GOLD, ROOT, W, H


def episode(slug):
    require(re.fullmatch('[a-z][a-z0-9_]{1,47}', slug), 'Use a local episode name')
    source = ROOT/'episodes'/f'{slug}.py'
    require(source.is_file() and source.resolve().parent == ROOT/'episodes', 'Missing local episode')
    ep = import_module('episodes.'+slug)
    require(ep.SLUG == slug and ep.VOICE == 'am_michael', 'Check episode name or narrator')
    require(8 <= len(ep.BEATS) <= 16, 'Need 8 to 16 authored beats')
    for beat in ep.BEATS:
        x,y,u,v = beat['roi']
        require(0 <= x < u <= W and 0 <= y < v <= H and min(u-x,v-y) >= 96, 'Check motion region')
        require(beat['action'].strip() and beat['speech'].strip(), 'Missing script or shot')
    return ep


def pacing(lines, shots):
    count = shots[-1][1]
    preflight(lines, count=count, shots=shots)
    require(len(lines) == len(shots), 'Match each line to one shot')
    require(35 <= count/FPS <= 45, f'Retime the script ({count/FPS:.1f} s)')
    wpm = sum(len(line.text.split()) for line in lines)*60*FPS/count
    require(125 <= wpm <= 155, f'Adjust script or delivery ({wpm:.1f} wpm)')
    require(count/FPS-lines[-1].start-lines[-1].ends[-1]>=1, 'Keep the final beat')
    return round(wpm, 1)


def frame(n, lines, *, slug, shots):
    i = next(i for i,(_,stop,*_) in enumerate(shots) if n<stop)
    a,b = shots[i][:2]
    ep = import_module('episodes.'+slug)
    im = ep.paint(i, (n-a)/FPS, (n-a)/(b-a), (b-a)/FPS)
    require(im.mode=='RGBA' and im.size==(W,H), 'Expected RGBA 1080 by 1920')
    im.alpha_composite(logo(), (32,76))
    caption(im, n/FPS, lines, count=shots[-1][1])
    return im.convert('RGB')


def storyboard(ep, lines, shots, painter):
    sheet = Image.new('RGB', (1160, 108+552*((len(shots)+3)//4)), '#080f21')
    draw = ImageDraw.Draw(sheet)
    draw.text((22,25), 'WhatIfShorts   /   '+ep.GENRE, font=font(32), fill='white')
    draw.text((1135,48), f'{shots[-1][1]/FPS:.1f}s    ·    {len(shots)} shots', font=font(26),
              fill=GOLD, anchor='rm')
    for i,(a,b,*_) in enumerate(shots):
        n = a+int((b-a)*.66)
        x,y = 18+285*(i%4), 97+552*(i//4)
        sheet.paste(painter(n, lines).resize((270,480), Image.Resampling.LANCZOS), (x,y))
        draw.text((x,y+493), f'{i+1:02d}', font=font(24), fill=GOLD)
        draw.text((x+270,y+493), f'{n/FPS:.2f} s', font=font(24), fill='white', anchor='ra')
    return sheet


def package(slug, output, workers=4, assets=CACHE):
    if output.exists():
        raise FileExistsError('Use a new output directory')
    ep = episode(slug)
    verify_assets()
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        temp = Path(staging)
        folder = temp/'package'
        folder.mkdir()
        plan = json.loads((ROOT/'assets'/f'{slug}-cover.json').read_text(encoding='utf-8'))
        cover = install_cover(plan, folder, ep.TITLE, ep.BEATS, path=ROOT/'assets'/f'{slug}-cover.jpg')
        print(f'Recording {len(ep.BEATS)} lines with Kokoro Michael', flush=True)
        lines,takes,shots = timeline(ep.BEATS,assets)
        wpm = pacing(lines,shots)
        count = shots[-1][1]
        movie = folder/f'WhatIfShorts-{slug}.mp4'
        audio = temp/'mix.wav'
        painter = partial(frame, slug=slug, shots=shots)
        mix(audio, lines, takes, False, count=count, beats=[s[0]/FPS for s in shots],
            accents=getattr(ep,'ACCENTS',()))
        storyboard(ep,lines,shots,painter).save(folder/'storyboard_preview.jpg',quality=91)
        encode(movie,audio,workers,lines,count=count,painter=painter,crf=19)
        import onnxruntime as ort
        report = evidence(lines, {
            'voice':'Kokoro v1.0 · Michael (am_michael) · synthetic US English',
            'model':'Kokoro-82M v1.0 ONNX', 'voice_source':SOURCE+'/tree/'+REVISION,
            'onnxruntime':ort.__version__, 'voice_native_hz':24000,
            'voice_sha256':{key:digest for key,(_,digest) in FILES.items()},
            'take_sha256':[sha256(take.astype('<f4').tobytes()).hexdigest() for take in takes]})
        report.update(inspect(movie,lines,count=count,shots=shots))
        report.update(backend='WhatIfShorts V3 CPU daily v1', words_per_minute=wpm,
                      pending=['channel owner review and approval for any public use'], cover=cover)
        script = dict(title=ep.TITLE, genre=ep.GENRE, sources=ep.SOURCES, premise=ep.PREMISE,
                      fps=FPS, duration=count/FPS,
                      script=[dict(start=round(l.start,3), end=round(l.start+l.ends[-1],3),
                                   text=l.text) for l in lines],
                      shots=[{'from':a,'until_exclusive':b,'action':act} for a,b,act,_ in shots])
        src = Path(ep.__file__).read_bytes()
        (folder/f'{slug}.py').write_bytes(src)
        report['source_sha256'][f'episodes/{slug}.py'] = sha256(src).hexdigest()
        for name, data in [('script',script),('review',report)]:
            (folder/f'{name}.json').write_text(json.dumps(data, ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (folder/'captions.srt').write_text(captions(lines,count), encoding='utf-8')
        if output.exists():
            raise FileExistsError('Output appeared while rendering')
        folder.rename(output)
    print(f'Complete. {count/FPS:.2f} seconds, {wpm} wpm. {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slug')
    parser.add_argument('output',type=Path)
    parser.add_argument('--workers',type=int,choices=range(1,9),default=4)
    parser.add_argument('--assets',type=Path,default=CACHE)
    args=parser.parse_args()
    package(args.slug,args.output,args.workers,args.assets)
