"""Animated explanatory diagrams. Sizes, distances and water motion are illustrative."""
from functools import lru_cache
from math import pi, sin, cos, exp
import random
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from art import Canvas, W, H, gradient, observer, smooth
from harbor import sky, stars, moonlight, boat, sea, town, clouds
from moon import fractal, disc, saturate
from story import label, GOLD


@lru_cache(maxsize=1)
def atlas():
    """An original simplified world map with moving cloud cover."""
    d = Canvas(1440, 720)
    for poly in [
        [(-17, 14), (-9, 31), (8, 37), (20, 32), (33, 30), (42, 11), (51, 12),
         (41, -2), (40, -14), (33, -22), (27, -34), (18, -35), (12, -20), (9, 4),
         (-6, 5), (-16, 12)],
        [(-10, 36), (-8, 44), (3, 47), (6, 55), (19, 55), (5, 60), (24, 71), (48, 62),
         (63, 70), (99, 76), (159, 69), (179, 64), (153, 54), (163, 47), (141, 50),
         (123, 40), (122, 23), (110, 20), (105, 10), (100, 16), (98, 8), (91, 23),
         (79, 8), (70, 21), (58, 26), (53, 27), (57, 18), (46, 13), (36, 29),
         (29, 41), (22, 38), (14, 45), (17, 38), (8, 44)],
        [(-166, 68), (-134, 71), (-111, 69), (-90, 72), (-58, 61), (-74, 52),
         (-54, 51), (-80, 27), (-89, 30), (-89, 19), (-77, 8), (-93, 14),
         (-106, 24), (-116, 31), (-133, 54), (-153, 59), (-168, 55)],
        [(-78, 9), (-63, 11), (-51, 3), (-34, -7), (-39, -20), (-53, -31),
         (-63, -43), (-68, -55), (-75, -43), (-70, -20), (-81, -6)],
        [(-53, 60), (-73, 78), (-32, 84), (-17, 77), (-33, 66)],
        [(112, -22), (127, -14), (138, -17), (144, -10), (154, -27), (148, -39), (129, -32), (114, -35)],
        [(47, -13), (50, -16), (46, -26), (44, -21)],
        [(-7, 51), (-5, 59), (0, 52)], [(135, 34), (145, 44), (142, 36)],
        [(95, 5), (103, -6), (114, -8), (109, 3)], [(120, -1), (137, -8), (141, -3)]
    ]:
        d.path([(720+4*x, 360-4*y) for x,y in poly], 'ffffff')
    land = np.array(d.image())[:, :, 3].astype('f')/255
    rng = np.random.default_rng(2026)
    rough = fractal(rng, land.shape, [27, 13, 6, 3, 1.6], .76)
    mist = fractal(rng, land.shape, [49, 21, 11, 5, 2], .73, 2.3)
    return land, rough, mist


@lru_cache(maxsize=3)
def geometry(n):
    x, y, z, alpha = disc(n)
    return np.arcsin(-y)*(-720/pi)+360, np.arctan2(x,z)*720/pi+720, z, alpha


def earth(n, t):
    lat, lon, z, alpha = geometry(n)
    land, relief, clouds = atlas()
    coords = np.empty((2, n, n), 'f')
    coords[0] = lat
    coords[1] = (lon + 38*t - 107) % 1439
    rough = map_coordinates(relief, coords, order=1)
    coords[0] += 3*rough
    coords[1] += 3*rough
    ground = map_coordinates(land, coords, order=1, mode='wrap')
    coords[1] += t*8 + 4*rough
    mist = saturate(.48*map_coordinates(clouds, coords, order=1, mode='wrap')-.015)
    polar = saturate((abs(lat-360)-250)/68)
    shade = .17 + .83*saturate(z*.62 + .67*(.5-lat/720)*2 + .28 - .18*(lon-720)/360)
    rim = (1-z)**3
    a = np.empty((n, n, 4), np.uint8)
    for i, (ocean, soil, glint) in enumerate([(17, 72, 70), (94, 178, 204), (194, 125, 255)]):
        surface = ocean + ground*(soil-ocean) + (6+ground*19)*rough
        color = surface + saturate(mist+polar)*(255-surface)
        a[:, :, i] = np.clip(color*shade + rim*glint, 0, 255)
    a[:, :, 3] = 255*alpha
    return Image.fromarray(a)


def arrow(d, x, y, end, color, weight=9):
    sign = 1 if end > y else -1
    d.path([(x, y), (x, end-sign*14)], None, '092343', weight+6)
    d.path([(x, y), (x, end-sign*14)], None, color, weight)
    d.path([(x-20, end-sign*24), (x+20, end-sign*24), (x, end)], color, '102544', 2)


def diagram(t, kind):
    im = sky(True).copy()
    d = Canvas()
    stars(d, t, .065 + .75*exp(-3*t))
    y = 924 if kind!='force' else 789
    r = 219 if kind in ('distance', 'sun') else 243
    d.glow(540, y, 536, '338bff', .88)
    for k in range(14, 0, -1):
        d.oval(540, y, r+2*k, r+2*k, '2ca2ff', alpha=.039)
    if kind=='tides':
        # An exaggerated schematic of the differential pull along the lunar axis.
        spread = smooth(t, 0, 1.7)
        for sign in (-1, 1):
            for i in range(11):
                ang = i*pi/5.5 + t*1.09
                d.oval(540+122*cos(ang), y+sign*(r+52*spread+16*sin(ang)), 4, 4, 'a4ffff', alpha=.72)
        d.oval(540, y, r+3, r+16+72*spread, '20bfff', '9afcff', 4, .83)
    im.alpha_composite(d.image())
    if kind=='sun':
        d = Canvas()
        for i in range(105):
            a = 2*pi*i/105
            reach = 174+21*sin(t*5+i*.65)+17*sin(6*a+t)
            d.path([(540+124*cos(a), 377+124*sin(a)), (540+reach*cos(a), 377+reach*sin(a))],
                   None, 'ff9a28', 6, .75)
        d.glow(540, 377, 432, 'ff7c0b', .95)
        d.oval(540, 377, 141, 141, gradient(435, 231, 642, 523, 'fffbd5', 'ffce36', 'ff5517'),
               'ffdd48', 5)
        for i in range(38):
            a = i*2.41 + t*.26
            rad = 129*abs(sin(i*.36))
            d.oval(540+rad*cos(a), 377+rad*sin(a), 8, 5, 'fffad2', alpha=.32)
        im.alpha_composite(d.image())
        moonlight(im, 843, 738, 70, t*.1, .4)
    else:
        mr = 107 if kind!='force' else 69+round(62*smooth(t, .18, 1.54))
        moonlight(im, 540, 333, mr, t*.12, .34)
    im.alpha_composite(earth(2*r, t + {'pull':0,'tides':4.4,'force':6.86}.get(kind, 0)), (540-r,y-r))
    d = Canvas()
    titles = []
    if kind=='distance':
        d.path([(539, 454), (539, 685)], None, 'ffe25c', 4)
        for pos in [454, 685]:
            d.path([(507, pos), (571, pos)], None, 'ffe25c', 5)
        d.oval(539, 456+(95*t)%228, 8, 8, 'ffffcb')
        titles.append(((540, 565), 'SAME DISTANCE', 51, GOLD))
        if t>1.89:
            titles.append(((540, 1219), 'SAME DENSITY', 54, GOLD))
    elif kind=='pull':
        for sign, length, begin in [(-1, 144, .05), (1, 76, 2.23)]:
            f = smooth(t, begin, begin+.55)
            if f:
                base = y+sign*(r-21)
                end = base - (length+7*sin(5*t))*f
                arrow(d, 540, base, end, 'ffe342')
                d.oval(540, base, 12, 12, 'fff7dd', '192441', 3)
                titles.append(((746,base-18), 'NEAR' if sign<0 else 'FAR', 42, GOLD))
        titles.append(((540, 1275), 'LUNAR PULL', 58, 'white'))
    elif kind=='tides':
        for sign in [-1, 1]:
            arrow(d, 540, y+sign*173, y+sign*(292+46*smooth(t, .05, 2)), '88fbff')
        titles.append(((540, 511), 'TIDAL EFFECT', 50, GOLD))
    elif kind=='force':
        n = round(1+7*smooth(t, .7, 1.8))
        for i in range(8):
            x = 243+85*i
            d.rect(x, 1094, 65, 21, 'ffda39' if i<n else '30466c')
        titles.append(((540, 1201), f'{n}× LUNAR TIDAL FORCE', 52, GOLD))
    elif kind=='sun':
        arrow(d, 540, 725, 623-32*sin(t*3), 'ffce4a')
        titles.append(((540, 1235), 'SOLAR TIDES', 54, GOLD))
    im.alpha_composite(d.image())
    for args in titles:
        label(im, *args)
    label(im, (540, 1588), 'DIAGRAM  /  NOT TO SCALE', 31, '#acdaf5', 2)
    return im


def dimensions(t):
    """Isometric unit cells demonstrate how the three scale factors combine."""
    im = sky(True).copy()
    d = Canvas()
    stars(d, t, .04)
    d.glow(540, 813, 705, '067bcc', .78)
    angle = .58+.17*t
    factors = [smooth(t, a, a+.48) for a in (.04, 1.41, .77)]

    def project(x, y, z):
        x, y, z = [coord-(1+v)/2 for coord,v in zip((x,y,z), factors)]
        return 540+225*(x*cos(angle)-y*sin(angle)), 740+102*(x*sin(angle)+y*cos(angle))-206*z

    for k in [0,1]:
        for j in [0,1]:
            for i in [0,1]:
                if any(a and v<.004 for a,v in zip((i,j,k), factors)):
                    continue
                w,h,l = [v if a else 1. for a,v in zip((i,j,k), factors)]
                lo = [project(i+a*w,j+b*h,k) for a,b in ((0,0),(1,0),(1,1),(0,1))]
                hi = [(x,y-206*l) for x,y in lo]
                tint = ('1d60a8','388fce','81e7fc') if not k else ('d95d19','ff9326','ffdb6e')
                for s in [1,2]:
                    d.path([lo[s],lo[s+1],hi[s+1],hi[s],lo[s]],tint[s-1], '0b1b39', 6)
                d.path(hi+[hi[0]],tint[2], '0b1b39', 6)
                d.path([hi[1],hi[2],hi[3]], None, 'edfff8', 2, .82)
    im.alpha_composite(d.image())
    label(im,(540,284),'VOLUME',68)
    label(im,(540,1242),'  ×  '.join('2' if v>.5 else '1' for v in (factors[0], factors[2], factors[1])),76,GOLD)
    return im


def harbor_view(t, mode):
    im = sky(False).copy()
    returning = mode=='return'
    x, y = (695, 464) if returning else (456, 435)
    r = 260
    moonlight(im, x, y, r, .045*t, .37)
    im.alpha_composite(clouds(), (-434+int(45*t), 521))
    d = Canvas()
    town(d, t+1.8)
    im.alpha_composite(d.image())
    if mode=='rise':
        top = 1159-round(140*smooth(t, .06, 3.5))
    else:
        top = 1045 if returning else 1147
    im.alpha_composite(sea(t+1.9, top, x), (0, top))
    d = Canvas()
    if returning:
        d.c.save()
        d.c.translate(290, 221)
        d.c.scale(.74,.74)
        boat(d, t+4, top+80)
        d.c.restore()
        d.c.save()
        d.c.translate(-63, 61)
        observer(d, max(.07, 2.05-.92*t), boat_gesture=.36+.02*sin(4.1*t))
        d.c.restore()
    else:
        boat(d, t+5.4, top)
    im.alpha_composite(d.image())
    if mode=='question':
        label(im, (250, 757-round(14*sin(4*t))), 'HOW HIGH?', 45, GOLD)
    if mode=='rise':
        label(im, (530, 1316), 'ILLUSTRATIVE TIME LAPSE', 34, '#bdefff', 3)
    return im


def section(t):
    """A stylized vertical section with a shallowing floor and diminishing amplitude."""
    im = sky(False).copy()
    moonlight(im, 713, 413, 193, t*.085, .44)
    im.alpha_composite(clouds(), (-412+int(32*t), 305))
    d = Canvas()
    xs = np.arange(-4,1093,5)
    surface = [(x,711-(75-65*smooth(x,125,883))*sin(.012*x-4.7*t)) for x in xs]
    d.path(surface+[(1093,H),(-4,H)],gradient(0,675,0,1541,'1bafb8','065479','06132c'))
    d.path(surface,None,'a7fcff',8)
    for i in range(7):
        d.path([(x,y+34*(i+1)) for x,y in surface],None,'9ae0eb',4,.54-i*.058)
    for i in range(43):
        x=(i*153+t*191)%1110
        y=763+267*(.5+.5*sin(i))
        d.oval(x,y,4,4,'a1fff6',alpha=.7)
    for i,col in enumerate(['ae8555','705052','3e3344','181d37','09132b']):
        ridge=[(x,1140-353*smooth(x,18,1020)+i*57+7*sin(.052*x+i)+6*cos(.093*x)) for x in xs]
        d.path(ridge+[(1093,H),(-4,H)],col,'26344a',3)
    im.alpha_composite(d.image())
    label(im,(530,1216),'SHALLOW WATER',56,GOLD)
    label(im,(540,1588),'ILLUSTRATIVE CROSS SECTION',31,'#bdefff',2)
    return im


def coast_levels(t):
    """Two illustrative rises from a shared baseline, on identical scales."""
    return (1159-round(73*smooth(t, .3, 2.6)),
            1159-round(175*smooth(t, .3, 4.25)))


def compare_coasts(t):
    """Stack two animated cross-shore views with fixed staff and starting marks."""
    im = sky(True).copy()
    for j, (level, title) in enumerate(zip(coast_levels(t), ('OPEN COAST', 'FUNNEL BAY'))):
        scene = sky(False).copy()
        moonlight(scene, 775, 828, 89, .04*t, .37)
        scene.alpha_composite(clouds(), (-332+int(30*t), 501))
        d = Canvas()
        if j:
            for side in [1, -1]:
                d.c.save()
                if side == -1:
                    d.c.translate(W, 0)
                    d.c.scale(-1, 1)
                for i, color in enumerate(['675684','354473','192e59']):
                    d.path([(-10,790+i*53), (104,855+i*50), (146,845+i*57),
                            (266,930+i*44), (350,950+i*45), (500,1063+i*36),
                            (506,1170), (-10,1170)], color)
                d.c.restore()
        scene.alpha_composite(d.image())
        scene.alpha_composite(sea(t+1.9, level, 800), (0,level))
        d = Canvas()
        boat(d, t+3.8, level)
        for x in range(72, 950, 40):
            d.path([(x,1253),(x+18,1253)],None,'b8f7ff',5,.88)
        color = '8ffaff' if not j else 'ffdb48'
        if level < 1125:
            arrow(d,303,1250,level+94,color,8)
        im_y = 194 + 580*j
        scene.alpha_composite(d.image())
        im.alpha_composite(scene.crop((0,721,W,1295)), (0,im_y))
        label(im, (283,im_y+63), title, 48, '#9bffff' if not j else GOLD, 5)
    label(im, (533,1582), 'ILLUSTRATIVE WATER LEVELS', 31, '#bdefff', 2)
    return im
