"""Moonlit harbor. Compressed tide motion is an illustration, not a forecast."""
from functools import lru_cache
from math import sin, cos, pi
import random
import cairo

import numpy as np
from PIL import Image
from art import W, H, Canvas, gradient, INK, smooth, observer
from moon import sphere, fractal, saturate


@lru_cache(maxsize=2)
def sky(space):
    # Haze and the Milky Way are fractal noise, drawn once behind moving bodies.
    rng = np.random.default_rng(410)
    y, x = np.ogrid[:H, :W]
    f = fractal(rng, (H, W), [220, 88, 42, 22, 10, 5, 2], .69)
    p = np.exp(-((x + y*.82 - 1230 + 122*f) / 386.)**2)
    f = np.maximum(0, 1 + f*.58) * p
    if space:
        stops, colors = [0, 640, 1400, H], [(3, 6, 19), (9, 15, 40), (5, 10, 25), (9, 27, 53)]
    else:
        stops = [0, 440, 720, 895, 1040, 1190, H]
        colors = [(3, 10, 30), (12, 36, 79), (38, 84, 145), (114, 123, 181), (255, 164, 116), (255, 196, 127), (13, 25, 64)]
    rgb = np.stack([np.interp(y, stops, chan) + f * a for chan, a in zip(zip(*colors), (22, 31, 49))], -1)
    rgb += rng.normal(0, 1.45, (H, W, 1))
    out = Image.fromarray(np.clip(rgb, 0, 255).astype('uint8')).convert('RGBA')
    d = Canvas()
    for _ in range(3600 if space else 1600):
        x, y = rng.integers(0, W), rng.integers(0, H if space else 910)
        r = rng.exponential(.54)+.23
        d.oval(x, y, r, r, 'faffe9' if rng.random() > .27 else '81cbff', alpha=rng.uniform(.35, .99))
        if r > 2:
            d.glow(x, y, 10*r, '87caff')
    out.alpha_composite(d.image())
    return out


def stars(d, t, rush=0):
    rng = random.Random(43)
    for i in range(142):
        x, y = rng.randrange(W), rng.randrange(1900 if rush else 843)
        a = .23 + .77*(.5 + .5*sin(i + (i%4 + 2)*t))**4
        v = 1 + rush * (i%5 + 1) / 25
        x, y = 540+(x-540)*v, 810+(y-810)*v
        if rush:
            d.path([(x, y), (x+(x-540)*rush*.055, y+(y-810)*rush*.055)], None, 'a1d8ff', 1.8, a)
        if i % 7 == 0:
            d.glow(x, y, 34*a, '8fcbff', a)
            d.oval(x, y, 1.4, 9*a, 'ffffff', alpha=a)
            d.oval(x, y, 7*a, 1.4, 'ffffff', alpha=a)
        d.oval(x, y, 1.65, 1.65, 'ffffff', alpha=a)


@lru_cache(maxsize=1)
def clouds():
    rng = np.random.default_rng(25)
    h, w = 620, 1740
    f = fractal(rng, (h, w), [58, 27, 14, 6, 3, 1.4], .62, 4.2)
    y, x = np.ogrid[:h, :w]
    alpha = saturate((f-.36)*.98) * saturate(y / 220) * saturate((610-y) / 63)
    edge = saturate(.21+np.gradient(f, axis=0)*1.4)
    cloud = np.zeros((h, w, 4), np.uint8)
    for i, (c, lo) in enumerate([(98, 52), (88, 69), (127, 117)]):
        cloud[:, :, i] = lo + c * edge + 45*(y/h)
    cloud[:, :, 3] = alpha * 130
    return Image.fromarray(cloud)


def moonlight(im, x, y, r, yaw, phase):
    d = Canvas()
    d.glow(x, y, 2.43*r, '52aaff', .83)
    d.glow(x, y, 1.57*r, 'b3e3ff', .82)
    for k in range(1, 13):
        d.oval(x, y, r+2*k, r+2*k, 'c5e5ff', alpha=.074/k**.46)
    im.alpha_composite(d.image())
    im.alpha_composite(sphere(2*r, yaw, phase), (x-r, y-r))


def town(d, t):
    rng = random.Random(477)
    p, e, b, c = d.path, d.oval, d.rect, d.c
    # Receding headlands leave a channel through the center.
    for j, (color, high) in enumerate([('72658d', 223), ('414675', 159), ('1e335e', 110)]):
        points = []
        for x in range(-30, W+50, 16):
            onshore = (abs(x-530)/540)**1.3
            y = 1090 + j*20 - (onshore * high + 24*sin(x/94+3*j) + 12*cos(x/43+j)+rng.random()*11)
            points.append((x, y))
        p([(-32, 1280)]+points+[(1130, 1280)], color)
    for j in range(70):
        x = rng.randrange(-20, 600) if j%2 else rng.randrange(810, 1130)
        base = 1080 + rng.randrange(90) + 26*sin(.009*x)
        h = rng.randrange(27, 76)
        b(x, base-h, 31, h+132, '19284b')
        p([(x-5, base-h), (x+14, base-h-13), (x+36, base-h)], '202645', '202645', 5)
        for k in range(5):
            if rng.random() > .36:
                b(x+6+k%2*11, base-h+7+10*(k//2), 6, 5, 'ffbf65', alpha=.93)
        d.glow(x+9, base-h+12, 34, 'ff8034', .38)
    p('M670 1210 L742 1049 797 1034 821 1003 882 985 924 986 988 1020 1080 1001 1110 1230Z', '121f3f')
    p('M737 1095 L754 1054 804 1039 829 1005 909 988 858 1018 851 1048 805 1069 772 1070Z', '29436a')
    c.save()
    c.translate(883, 990)
    p('M-40 3 L-22 -149 22 -149 44 6Z', gradient(-40, 0, 39, 0, 'ffe1b2', 'f58d58', '4a4762'), INK, 4)
    p('M-35 -47 L-29 -93 30 -93 36 -47Z', 'aa373c')
    b(-6, -111, 11, 18, INK)
    b(-8, -29, 15, 28, INK)
    b(-43, -159, 86, 12, INK)
    b(-25, -200, 50, 41, 'ffda72', INK, 4)
    for k in range(-3, 4):
        b(13*k-1, -174, 3, 19, INK)
    b(-41, -177, 82, 4, INK)
    p('M-41 -198 L-8 -223 0 -245 6 -223 40 -198Z', '672b40', INK, 5)
    c.restore()
    sweep = cos(2.25*t)
    g = cairo.LinearGradient(883, 809, 883+991*sweep, 730)
    g.add_color_stop_rgba(0, 1, .91, .58, .64)
    g.add_color_stop_rgba(1, 1, .82, .43, 0)
    if abs(sweep) > .02:
        p([(883, 804), (883+995*sweep, 655), (883+995*sweep, 879), (883, 814)], g)
    d.glow(883, 809, 179, 'ffa541', .92)
    d.glow(883, 809, 61, 'fff7ba', 1)
    e(883, 809, 15, 14, 'fffce9')
    # A flock crosses the light.
    for i in range(5):
        x, y = ((i*79+117*t+344)%1390)-180, 696 + 28*sin(t*1.48+i) - i*26
        f = 12*sin(7*t+1.9*i)
        p([(x-20, y+f), (x-8, y-5), (x, y+2), (x+7, y-6), (x+17, y+.8*f)], None, '1b2744', 3)


@lru_cache(maxsize=1)
def ripples():
    rng = np.random.default_rng(5)
    return [fractal(rng, (1010, 1600), [12, 6, 3, 1.45], .78, 9) for _ in range(3)]


def sea(t, top, light):
    h = H - top
    z = (np.arange(h, dtype='f')/h)[:, None]
    x = np.arange(W, dtype='f')[None, :]
    waves = []
    for i, layer in enumerate(ripples()):
        k = 252 + (32, -48, 20)[i]*(t-5)
        j = int(k)
        waves.append((1+j-k)*layer[:h, j:j+W]+(k-j)*layer[:h, j+1:j+W+1])
    a = waves[0]*cos(t*1.95) + waves[1]*sin(t*1.95) + .7*waves[2]
    # Horizontal facets break up the reflected moon and town lights.
    u = x + 36*a
    moon = np.exp(-((u-light)/(76+230*z))**2)
    lit = moon * saturate(.55*a+.27) ** 2
    amber = np.exp(-((u-882)/(19+108*z))**2) + .56*np.exp(-((u-145)/(140+110*z))**2)
    spark = saturate(.56*waves[1]+.16) * amber * (1-z)**2.2
    surf = np.zeros((h, W, 4), np.uint8)
    for j, (base, deep, m, gold) in enumerate(((56, 4, 212, 252), (108, 24, 193, 124), (163, 51, 141, 43))):
        col = deep + ((base-deep) * (1+.16*a) + (lit+.23*moon)*m) * (1-z)**2 + spark*gold
        surf[:, :, j] = np.clip(col, 0, 255)
    surf[:, :, 3] = 255
    return Image.fromarray(surf)


def boat(d, t, level):
    c, p, b, e = d.c, d.path, d.rect, d.oval
    # Fixed harbor staff, against which the viewer can see the water rise.
    b(148, 815, 86, level-799, '0a1831', INK, 5)
    b(159, 820, 55, level-818, 'edd4a4')
    b(160, 824, 8, level-825, 'ff9851')
    for y in range(843, level-2, 19):
        b(161, y, 42 if (y-843)%76==0 else 20, 6, '7c3024')
    b(138, 803, 104, 22, '151c38')
    e(190, 802, 52, 6, '415078')
    e(191, 796, 16, 9, 'ff7243')
    d.glow(191, 796, 66, 'ff6428', .82)
    for k in range(5):
        e(187+sin(k+t*4)*19, level+8*k, 78-k*9, 4, 'aecbea', alpha=.63-k*.11)
    x, y = 611+28*sin(1.76*t), level+94+10*sin(t*4.2)
    e(x, y+2, 287, 26, '0a1630', alpha=.72)
    c.save()
    c.translate(x, y)
    c.rotate(.042*sin(t*3.45))
    # Windowed wheelhouse, rail and wind-driven pennant.
    p('M-164 -60 L-143 -186 16 -185 92 -70Z', gradient(-118, 0, 27, 0, 'ae5860', 'ffe1a9', 'fca858'), INK, 6)
    b(-157, -198, 202, 19, 'de4132', INK, 6)
    for x0 in [-122, -73, -24]:
        b(x0, -164, 37, 51, 'ffdb70', INK, 6)
        d.glow(x0+19, -138, 51, 'ff9a1e', .47)
    p('M-56 -198 L-56 -313 M-90 -244 L-19 -244 M-121 -197 L-158 -248', None, INK, 7)
    w = int(12*sin(7*t))
    p(f'M-54 -303 C-22 {-325+w} -7 {-272-w} 52 {-305+w} L33 {-281+w} 49 {-262+w} C0 {-239-w} -18 {-279+w} -54 -266Z', 'ff4e25', INK, 4)
    e(-56, -316, 7, 7, 'fff5a0')
    d.glow(-56, -316, 55, 'ffb944')
    p('M78 -77 L78 -123 235 -137 226 -91 M152 -85 L152 -129', None, INK, 6)
    p('M-242 -99 C-95 -87 127 -94 267 -116 L217 -25 161 -3 -164 0 -214 -27Z', '162d51', INK, 7)
    p('M-238 -96 C-50 -80 142 -95 260 -113 L241 -78 0 -59 -222 -66Z', 'ff7035')
    p('M-210 -45 C-40 -30 115 -34 230 -48 L219 -27 -206 -23Z', 'ffd398')
    for n in [-172, -45, 86]:
        e(n, -74, 31, 31, '0b142a', '465774', 5)
        e(n, -74, 15, 15, 'dc5b39', '162645', 5)
    c.restore()
    for i in range(16):
        xx = x+245*sin(2*i+.5*t)
        e(xx, y+7+5*(i%5)+3*sin(i+t*4), 26+17*cos(i+t*5), 2.3, '9cdcff', alpha=.65)


def coast(t):
    first = t < 2.30
    im = sky(False).copy()
    x = 658 if first else 458
    r = round(156*(1+smooth(t, .16, 1.94))) if first else 252
    y = 493 if first else int(458-8*(t-6))
    moonlight(im, x, y, r, .008*t, .36)
    d = Canvas()
    stars(d, t)
    # Avoid stars shining through the disc.
    d.c.set_operator(cairo.OPERATOR_CLEAR)
    d.oval(x, y, r+2, r+2, '000000')
    im.alpha_composite(d.image())
    im.alpha_composite(clouds(), (-520+int(41*t), 529))
    d = Canvas()
    town(d, t)
    im.alpha_composite(d.image())
    top = 1125 if first else round(1158 - 144*smooth(t, 5.84, 7.53))
    im.alpha_composite(sea(t, top, x), (0, top))
    d = Canvas()
    if first:
        observer(d, t)
    else:
        boat(d, t, top)
    im.alpha_composite(d.image())
    return im



@lru_cache(maxsize=1)
def headlands():
    """Illustrative birds-eye view. The lights trace the contours of a bay."""
    d = Canvas()
    p = d.path
    rng = random.Random(206)
    shore = [(0, 1360), (109, 1219), (88, 1189), (206, 1130), (197, 1024), (304, 981),
             (277, 868), (408, 781), (369, 642), (484, 509), (509, 337), (578, 311),
             (635, 429), (680, 641), (805, 755), (776, 841), (891, 960), (988, 970), (1025, 1082), (1080, 1095)]
    pts = []
    for (x0, y0), (x1, y1) in zip(shore, shore[1:]):
        for k in range(12):
            pts.append((x0+(x1-x0)*k/12+rng.uniform(-10, 10), y0+(y1-y0)*k/12+rng.uniform(-10, 10)))
    pts.extend([(1120, 1080), (1120, -10), (-20, -10), (-20, 1390)])
    for w, col in [(144, '1788a4'), (72, '2bbabf'), (26, 'a0f4e5'), (14, '254860')]:
        p(pts, None, col, w, .64)
    p(pts, '10263d', '759aa4', 6)
    for j in range(4):
        road=[]
        for x, y in shore:
            xx = x + (1 if x>550 else -1)*(69+j*65)
            yy = y - (93+j*75)
            road.append((xx, yy))
            for _ in range(38):
                dx, dy = xx+rng.randrange(-40, 40), yy+rng.randrange(-66, 66)
                if dx>0 and dx<W:
                    c = rng.choice(['174255', '214d51', '14394a', '1a3049', '182f3c'])
                    d.oval(dx, dy, rng.randrange(8, 31), rng.randrange(6, 22), c)
        p(road, None, '334254', 10)
        p(road, None, 'fb995d', 2, .8)
        for (x0, y0), (x1, y1) in zip(road, road[1:]):
            for a in range(6):
                x, y=x0+(x1-x0)*a/6, y0+(y1-y0)*a/6
                if 0<x<W:
                    d.rect(x-8, y-8, 15, 15, '663d41', INK, 3)
                    d.glow(x, y, 40, 'ff8c43', .75)
                    d.oval(x, y, 4, 4, 'ffe79d')
    return d.image()


def bay(t):
    # Water levels and contour lines encode direction, without invented tide heights.
    im = Image.new('RGBA', (W, H), '#072249')
    d = Canvas()
    u = smooth(t, 7.42, 9.98)
    d.glow(544, 819, 1130, '10a4dc', 1)
    d.glow(548, 517, 635, '59fef2', .8)
    for i in range(17):
        y = ((i*126-335*t)%2110)+110
        strength = min(1, y/600) * max(0, 1-(y-890)/850)
        p = [(x, y+((x-540)/58)**2 + 6*cos(.022*x+i+t*2)) for x in range(-10, 1111, 8)]
        d.path(p, None, '69d7e9', 6, .20*strength)
    rng=random.Random(972)
    for _ in range(500):
        x, y = rng.randrange(1080), (rng.randrange(1920)-t*114)%1920
        d.oval(x, y, rng.randrange(2, 11), 2, '9be2ff', alpha=.24)
    # Highlight a progression of incoming water as the gap narrows.
    for n in range(3):
        s = (t-7.43)*.48-n*.22
        if not 0 < s < 1:
            continue
        y = 1350-975*s
        width = 440-385*s
        h = 86-69*s
        xy=[(540+width*k/20, y+h*(k/20)**2) for k in range(-20, 21)]
        a = min(1, s*5, (1-s)*7)
        d.path(xy, None, '70faff', 26, a*.34)
        d.path(xy, None, 'ccffff', 8, a)
    im.alpha_composite(d.image())
    im.alpha_composite(headlands())
    d = Canvas()
    # The same red lighthouse now seen from above.
    x, y = 911, 845
    angle = 2.25*t - pi/2
    for r, col in [(67, '08142a'), (60, 'edcea0'), (52, '873138'), (45, 'ff6a35'), (29, 'ae3426'), (21, 'ffcf75')]:
        d.oval(x, y, r, r, col)
    d.path([(x, y)]+[(x+1590*cos(angle+v), y+1590*sin(angle+v)) for v in [-.12, .12]],
           'ffe4a0', alpha=.31)
    d.glow(x, y, 206, 'ff9a36', 1)
    d.oval(x, y, 15, 15, 'fff6c3')
    # Top-down view of the same trawler, drifting in the channel.
    c=d.c
    c.save()
    c.translate(570-57*u, 1063-178*u)
    c.rotate(-.26+.31*u)
    for sign in (-1, 1):
        d.path([(0, -44), (sign*40, 20), (sign*65, 167)], None, '90d9ea', 8, .66)
        d.path([(sign*18, 11), (sign*33, 164)], None, '6ce5f2', 10, .33)
    d.path('M0 -81 C-40 -40 -41 5 -31 59 L31 59 C41 5 40 -40 0 -81Z', 'fa7932', INK, 6)
    d.rect(-23, -26, 46, 68, 'ffe0a5', INK, 4)
    d.rect(-22, -14, 44, 39, 'bf362b', INK, 4)
    c.restore()
    im.alpha_composite(d.image())
    return im
