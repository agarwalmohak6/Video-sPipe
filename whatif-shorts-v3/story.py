"""Locked 300-frame storyboard, word timings and provenance for the Moon test."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from hashlib import sha256
from math import pi, sin, cos, exp
import random
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from art import W, H, Canvas, smooth
from harbor import bay, coast, stars, sky, moonlight
from moon import sphere

FPS = 30
COUNT = 300
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT.parent / 'whatif-shorts-v2' / 'assets'
HASHES = {
    'logo.png': '6d11e71fa9479e9c1d101852dd6a9d9034379b8b7b7784243adbd6242c16ab1a',
    'fonts/Poppins-ExtraBold.ttf': 'f2ab17c1a63a0ecc12c2461848fc8a469395e3cd2d641803e889c643d9f958e1',
}
GOLD = '#ffda39'
DARK = '#070e22'
SHOTS = (
    (0, 69, 'Look up and point as the diameter doubles', (74, 770, 799, 1300)),
    (69, 116, 'Measure the rotating sphere', (235, 420, 855, 995)),
    (116, 175, 'Compare mass with eight original moons', (107, 359, 920, 1208)),
    (175, 224, 'Track the boat against the tide staff', (164, 846, 909, 1330)),
    (224, 300, 'Follow the current into the bay', (401, 580, 767, 1290)),
)


@dataclass(frozen=True)
class Line:
    start: float
    text: str
    # Offsets from the first voiced sound, derived from the AWB word relation.
    ends: tuple
    split: int = 0

    def cues(self):
        words = self.text.split()
        boundaries = (0,) + self.ends
        groups = (0, self.split, len(words)) if self.split else (0, len(words))
        for a, b in zip(groups, groups[1:]):
            yield self.start+boundaries[a], self.start+boundaries[b], words[a:b], boundaries[a:b+1]


LINES = (
    Line(.08, 'What if the Moon grew twice as wide?', (.17, .33, .40, .65, .83, 1.33, 1.52, 2.05), 4),
    Line(2.41, 'At the same density,', (.18, .25, .60, 1.21)),
    Line(3.84, 'that means eight times the mass.', (.23, .50, .66, 1.09, 1.15, 1.66), 2),
    Line(5.99, 'Tides eight times higher?', (.38, .55, .92, 1.34)),
    Line(7.48, 'It depends on the shape of your coast.', (.13, .68, .91, 1., 1.33, 1.46, 1.75, 2.38), 4),
)


def verify_assets():
    for name, expected in HASHES.items():
        if sha256((ASSETS / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Brand asset changed. Review {name} before updating its hash.')


@lru_cache(maxsize=1)
def logo():
    with Image.open(ASSETS / 'logo.png') as brand:
        return brand.convert('RGBA').resize((299, 76), Image.Resampling.LANCZOS)


@lru_cache(maxsize=64)
def font(size):
    return ImageFont.truetype(str(ASSETS/'fonts/Poppins-ExtraBold.ttf'), size)


def label(im, xy, text, size, color='white', edge=4, glow=False):
    if glow:
        layer = Image.new('RGBA', im.size)
        ImageDraw.Draw(layer).text(xy, text, font=font(size), fill='#f8972f', anchor='mm')
        im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(24)))
    ImageDraw.Draw(im).text(xy, text, font=font(size), fill=color, anchor='mm',
                            stroke_width=edge, stroke_fill=DARK)


def caption(im, t, lines, count=COUNT):
    for i, line in enumerate(lines):
        for a, b, words, offsets in line.cues():
            start = 0 if i == 0 and a == line.start else a
            end = b
            if b == line.start + line.ends[-1]:
                end = count / FPS + .05 if i == len(lines)-1 else min(b+.14, lines[i+1].start)
            if not start <= t+.035 < end:
                continue
            size = 83
            while True:
                f = font(size)
                widths = [f.getlength(w) for w in words]
                gap = f.getlength(' ')
                width = sum(widths)+gap*(len(words)-1)
                if width < 865:
                    break
                size -= 1
            x = 508-width/2
            y = 1430 + 13*(1-smooth(t, a-.035, a+.065))
            draw = ImageDraw.Draw(im)
            for j, word in enumerate(words):
                active = line.start+offsets[j] <= t+.035 < line.start+offsets[j+1]
                highlight = active or (word.strip('?,.').lower() in {'moon', 'wide', 'mass', 'higher', 'coast'} and j==len(words)-1)
                for dy, fill, stroke in [(6, DARK, 9), (0, GOLD if highlight else 'white', 6)]:
                    draw.text((x, y+dy-3*active), word, font=f, fill=fill, anchor='lm',
                              stroke_width=stroke, stroke_fill=DARK)
                x += widths[j]+gap
            return


def comparison(t):
    im = sky(True).copy()
    d = Canvas()
    pull = smooth(t, 2.3, 3.11)
    expand = smooth(t, 4.02, 4.56)
    stars(d, t, (1-pull)*.85 + .013 + exp(-((t-4.11)/.32)**2))
    d.glow(540, 762, 670, '306eb3', .5)
    # The blue limb provides depth under the mass diagram.
    for k in range(17, 0, -1):
        d.oval(505, 3590, 1960+k*4, 1960+k*4, '5cbaff', alpha=.034)
    d.oval(505, 3590, 1960, 1960, '0a2140', '61d9ff', 6)
    d.oval(505, 3601, 1960, 1960, '061326', '225295', 9)
    im.alpha_composite(d.image())
    if t < 4.10:
        r = max(2, round((603-259*pull)*(1-smooth(t, 3.81, 4.10))))
        cy = round(729-41*pull)
        moonlight(im, 540, cy, r, .01+.23*(t-2.3), .38+.34*pull)
        ruler = smooth(t, 2.73, 3.08)*(1-smooth(t, 3.78, 3.96))
        if ruler > .015:
            d = Canvas()
            length = int(r*ruler)
            y = cy + r + 79
            for sign in [-1, 1]:
                x = 540+sign*length
                d.path([(x, y-43), (x, y+36)], None, 'c1eaff', 3, ruler)
                d.path([(540, y), (x-12*sign, y)], None, 'ffda39', 5)
                d.path([(x-7*sign, y), (x-33*sign, y-14), (x-33*sign, y+14)], 'ffda39')
            im.alpha_composite(d.image())
            if ruler > .74:
                label(im, (540, y+85), '2× DIAMETER', 54, GOLD)
    if t >= 4.02:
        d = Canvas()
        d.glow(540, 780, 514, 'ff8527', .9*exp(-((t-4.14)/.28)**2))
        yr = 780
        dist = 340*expand
        if expand > .05:
            d.oval(540, yr, dist, dist, None, '98d7ff', 3, expand*.6)
            for i in range(64):
                a = i*pi/32 + t*.32
                def polar(rad):
                    return 540+rad*cos(a), yr+rad*sin(a)
                d.path([polar(dist*.66), polar(dist*(.63 if i%4 else .60))], None, 'ffc568', 3, .62*expand)
        rng = random.Random(77)
        for _ in range(87):
            a = rng.random()*2*pi
            rr = rng.uniform(220, 659)*expand
            d.oval(540+rr*cos(a), yr+rr*sin(a), 2.5, 2.5, 'ffd878', alpha=sin(pi*expand))
        im.alpha_composite(d.image())
        n = max(10, round(193*expand))
        little = sphere(n, .045+.09*(t-4.4), .43)
        # Equality in mass only. All eight icons share the original lunar texture.
        for i in range(8):
            theta = pi*i/4+.33*(t-4.6)-1.24*(1-expand)
            x, y = round(540+dist*cos(theta)), round(yr+dist*sin(theta))
            im.alpha_composite(little, (x-n//2, y-n//2))
        if expand > .55:
            size = round(177*smooth(t, 4.17, 4.45) + 12*exp(-((t-4.46)/.10)**2))
            label(im, (540, 730), '8×', max(4, size), GOLD, 4, True)
            if t >= 4.38:
                label(im, (540, 866), 'MASS', 68, 'white', 3)
    return im


def frame(index, lines=LINES):
    t = index / FPS
    if index >= 224:
        im = bay(t)
    elif 69 <= index < 175:
        im = comparison(t)
    else:
        im = coast(t)
    if 69 <= index < 116:
        label(im, (540, 222), 'SAME DISTANCE FROM EARTH', 42, '#d6f1ff', 4)
    if 175 <= index < 224:
        label(im, (530, 1322), 'ILLUSTRATIVE TIME LAPSE', 35, '#bdefff', 3)
    im.alpha_composite(logo(), (32, 76))
    caption(im, t, lines)
    return im.convert('RGB')

