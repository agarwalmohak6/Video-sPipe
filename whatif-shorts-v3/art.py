"""Cel animation primitives and the original orange-hoodie character rig."""
import re
from functools import lru_cache
from math import pi, sin, cos
import cairo
from PIL import Image

W, H = 1080, 1920
INK = '101529'


def smooth(t, a, b):
    u = min(1., max(0., (t-a)/(b-a)))
    return u*u*(3-2*u)


@lru_cache(maxsize=256)
def rgb(hexcode):
    return tuple(b / 255 for b in bytes.fromhex(hexcode))


class Canvas:
    def __init__(self, w=W, h=H):
        self.s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        self.c = cairo.Context(self.s)
        self.c.set_line_join(cairo.LINE_JOIN_ROUND)
        self.c.set_line_cap(cairo.LINE_CAP_ROUND)

    def image(self):
        self.s.flush()
        return Image.frombuffer('RGBa', (self.s.get_width(), self.s.get_height()),
                                self.s.get_data(), 'raw', 'BGRa', 0, 1).convert('RGBA')

    def paint(self, color, opacity=1):
        if isinstance(color, str):
            self.c.set_source_rgba(*rgb(color), opacity)
        else:
            self.c.set_source(color)

    def finish(self, color, edge=None, width=1, alpha=1):
        if color:
            self.paint(color, alpha)
            self.c.fill_preserve()
        if edge:
            self.paint(edge, alpha)
            self.c.set_line_width(width)
            self.c.stroke()
        self.c.new_path()

    def path(self, data, *args, **kw):
        c = self.c
        if isinstance(data, str):
            tokens = iter(re.findall(r'[MLCZ]|-?\d+(?:\.\d+)?', data))
            for op in tokens:
                if op == 'Z':
                    c.close_path()
                elif op == 'C':
                    c.curve_to(*(float(next(tokens)) for _ in range(6)))
                elif op in ('M', 'L'):
                    (c.move_to if op == 'M' else c.line_to)(float(next(tokens)), float(next(tokens)))
                else:
                    c.line_to(float(op), float(next(tokens)))
        else:
            c.move_to(*data[0])
            for point in data[1:]:
                c.line_to(*point)
        self.finish(*args, **kw)

    def oval(self, x, y, rx, ry, *args, **kw):
        c = self.c
        c.save()
        c.translate(x, y)
        c.scale(max(.001, rx), max(.001, ry))
        c.arc(0, 0, 1, 0, pi*2)
        c.restore()
        self.finish(*args, **kw)

    def rect(self, x, y, w, h, *args, **kw):
        self.c.rectangle(x, y, w, h)
        self.finish(*args, **kw)

    def glow(self, x, y, r, color, strength=.6):
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        for k, a in [(0, 1), (.15, .53), (.47, .15), (1, 0)]:
            g.add_color_stop_rgba(k, *rgb(color), strength*a)
        self.oval(x, y, r, r, g)


def gradient(x1, y1, x2, y2, *colors):
    g = cairo.LinearGradient(x1, y1, x2, y2)
    for i, col in enumerate(colors):
        g.add_color_stop_rgb(i/(len(colors)-1), *rgb(col))
    return g


def observer(d, t, *, boat_gesture=0.):
    # Head and forearm use local spaces so that joints stay connected.
    c, p, e = d.c, d.path, d.oval
    lift = smooth(t, .28, 1.44)
    shock = smooth(t, .84, 1.39)
    point = max(smooth(t, .87, 1.74), boat_gesture)
    breeze = sin(6*t) + .4*sin(12*t)
    c.save()
    c.translate(234 - 43*lift, 1058 - 34*shock + 3*sin(6*t))
    c.scale(1.07, 1.07)
    # Far sleeve, forearm and pointing hand.
    c.save()
    c.translate(106, 250)
    c.rotate(.34 - .75*point)
    p('M-60 -40 C10 -93 119 -52 183 -41 L217 9 202 65 C125 89 25 79 -50 55Z', 'c84a20', INK, 7)
    p('M42 -48 L177 -35 178 -7 112 -23 146 -7 49 -16Z', 'ff8e26')
    c.translate(166, 15)
    c.rotate(-.45 - .49*point - .03*breeze)
    p('M141 -33 L184 -36 C204 -48 239 -49 254 -43 L322 -32 C344 -27 341 -9 322 -10 L263 -12 C277 -5 277 6 269 15 C274 24 268 36 258 39 C260 51 249 58 234 57 L203 50 170 31 138 26Z',
      'ffbc89', INK, 6)
    p('M170 7 C189 -10 201 -12 221 -12 L248 3 240 13 215 11 225 28 260 36 246 54 203 48 162 26Z', 'de7156')
    p('M182 -31 C212 -44 235 -44 253 -40 L321 -30 329 -24 256 -29 222 -29Z', 'ffeac6')
    for line in ['M267 15 L241 7', 'M257 39 L235 29', 'M205 -23 C223 -18 245 -18 249 -5 C253 11 232 8 216 3 C220 11 213 24 202 29']:
        p(line, None, '672f37', 4)
    p('M117 -48 L173 -46 174 48 116 52Z', '943029', INK, 6)
    for k in range(4):
        p([(131, k*16-30), (165, k*16-31)], None, 'e76023', 3)
    p('M-50 39 C-43 -42 2 -76 71 -64 L125 -68 144 -54 139 -9 151 6 140 60 103 71 68 63 22 76 C-16 80 -35 67 -50 39Z', 'f67620', INK, 7)
    p('M-45 39 L-15 17 88 35 122 7 103 47 135 42 134 58 99 64 67 56 20 71 -22 62Z', 'ad3727')
    p('M-1 -46 L124 -63 138 -51 98 -45 103 -31 65 -43Z', 'ffbf52')
    c.restore()
    # Torso, fold shadows and hood.
    p('M-176 127 C-241 222 -212 334 -222 482 L-283 950 182 944 195 481 207 342 C215 237 155 115 73 89Z',
      gradient(-140, 332, 206, 294, 'b73825', 'fd6b18', 'ff9624'), INK, 9)
    p('M-61 186 L127 378 141 470 70 390 159 652 153 815 -189 696Z', 'ca4025')
    p('M-107 99 L-58 8 66 -10 61 110 125 163 83 204Z', 'd77555', INK, 6)
    p('M-57 0 L66 -5 62 88 18 130 -69 56Z', '8b3940')
    p('M32 166 L111 122 125 274 71 221Z', '1b2037', INK, 5)
    p('M-224 93 C-252 49 -216 -10 -175 -1 L-77 14 C-70 64 3 102 73 153 L119 259 42 213 -82 198 -192 230 -239 181Z',
      gradient(-96, 5, -132, 222, 'ffb536', 'ff741a', 'd5401e'), INK, 8)
    p('M-233 121 L-148 135 -183 109 C-123 145 -42 125 6 173 L97 230 7 202 -80 196 -187 224 -231 178Z', 'b22e24')
    p('M-222 35 C-190 -3 -130 8 -82 22 C-78 60 -2 109 39 143 L-84 72 -140 37Z', 'ffcf70')
    p('M95 154 L111 116 137 156 140 218 122 264Z', 'ffb439', INK, 6)
    p('M111 259 C139 303 131 365 149 426', None, INK, 10)
    p('M111 259 C139 303 131 365 149 426', None, 'ffe5b7', 5)
    e(111, 259, 10, 10, INK)
    # Near sleeve.
    p('M-186 205 C-98 160 -31 199 -17 274 L32 476 18 510 34 544 -12 866 -288 877 -252 381Z',
      gradient(-236, 361, 4, 295, '922c2e', 'e94f1a', 'ff9225'), INK, 8)
    p('M-173 210 C-97 170 -42 214 -29 262 L-74 228 -118 214Z', 'ffc958')
    p('M-213 277 L-165 378 -121 420 -145 370 -27 504 -101 474 -214 615Z', 'b33021')
    p('M-19 382 L-66 338 -17 405 M-28 525 L7 507 -102 543', None, '7c2526', 5)
    portrait(d, t, lift, shock, breeze)
    c.restore()


def portrait(d, t, lift, shock, breeze, *, tilt=None, smile=False):
    """Head in local neck coordinates, facing right."""
    c, p, e = d.c, d.path, d.oval
    # Independent head pitch and blink. Eyeline tracks the growing disc.
    c.save()
    c.translate(0, 14)
    c.rotate(-.135 - .36*lift + .037*sin(5.6*t) if tilt is None else tilt)
    c.translate(0, -14)
    p('M-119 -172 C-75 -296 88 -277 142 -193 L154 -119 145 -97 177 -59 153 -49 145 -20 136 -3 C132 28 119 48 99 45 L18 25 -60 -21 -101 -50Z',
      gradient(50, -186, 134, 26, 'e6875f', 'ffbd88', 'ffdb9d'), INK, 6)
    p('M-85 -121 L137 -219 132 -155 111 -134 109 -158 65 -111 65 -137 26 -78 21 -28 56 21 -4 9 -77 -38Z', 'd66c54')
    p('M151 -110 L147 -94 174 -60 153 -56 159 -63 135 -94Z', 'fff5c9')
    p('M141 -45 L135 -28 120 -25', None, 'fffcce', 4)
    blink = 1 - .99 * max(0, 1-abs(t-.58)/.082)
    c.save()
    c.translate(107, -99)
    c.scale(1, blink*(.84+.28*shock))
    p('M-32 1 C-24 -26 -3 -33 20 -22 L25 -5 C22 16 4 29 -20 16Z', 'fffbe8', INK, 4)
    e(8+3*lift, -6, 13, 20, '834026', INK, 3)
    e(11+2*lift, -10, 9, 14, INK)
    e(16, -17, 5.4, 5.4, 'ffffff')
    e(7, 5, 3, 3, 'ffbd51')
    p('M-35 6 C-26 -24 -7 -38 25 -24 L12 -19 C-11 -23 -24 -6 -35 6Z', INK)
    c.restore()
    p([(70, -131-17*shock), (102, -141-14*shock), (125, -135-12*shock)], None, '29172b', 7)
    p('M79 -48 L74 -40 M89 -48 L84 -40 M99 -49 L94 -43', None, 'd56c5b', 3)
    if smile:
        p('M98 -16 C105 -1 123 1 141 -10', None, '592435', 4.5)
    else:
        e(132, -8, 12+2*shock, 1.5+shock*10, '712638', INK, 3)
    if shock > .52 and not smile:
        e(132, -5, 8, 3*shock, 'fc957b')
    # Wind has a different phase on each tuft.
    w = int(7*breeze)
    p(f'M-54 12 L-81 -17 -92 5 -122 -28 -159 -16 -141 -48 -201 -58 -175 -77 -226 {-112+w} -177 -115 -220 {-174+w} -165 -152 -189 -211 -133 -197 -163 {-263+w} -93 -236 -109 -290 -41 -266 -23 {-332+w} 21 -276 73 -305 69 -268 C122 -275 146 -202 178 -221 L156 -185 180 -183 140 -160 119 -125 110 -179 62 -121 65 -156 25 -110 39 -64 0 -85 -13 -47 -35 -55 -32 -7Z',
      gradient(-67, -296, 10, -40, '364765', '161c33', '0c1021'), '080e22', 7)
    p('M-178 -164 L-116 -147 -151 -191 -74 -150 -114 -216 -48 -187 -49 -204 -2 -177 -16 -193 57 -166 16 -146 -6 -154 -3 -129 -66 -141 -30 -101 -139 -135Z', '2a3756')
    p('M-110 -283 L-43 -261 -25 -325 19 -269 69 -300 64 -261 C120 -269 142 -198 175 -217 C121 -183 103 -268 31 -242 L44 -224 -19 -246 -23 -284 -39 -243Z', '96ccfa')
    p('M164 -182 L130 -157 118 -133 110 -189 61 -127 83 -181 68 -167 94 -208 143 -172Z', '4e7095')
    p('M-165 -217 C-97 -238 -46 -226 -3 -203 M-157 -121 L-135 -113 M-101 -247 L-52 -229', None, '576486', 4)
    p(f'M-83 -252 C-85 {-306+w} -166 {-303+w} -172 {-278+w} C-157 {-289+w} -105 -286 -83 -252Z', INK)
    p('M-6 -78 C-29 -116 -68 -87 -49 -52 C-40 -34 -18 -27 -4 -43', 'f19b6d', INK, 5)
    p('M-36 -62 C-42 -88 -14 -85 -16 -57 L-25 -53', None, '92393c', 4)
    c.restore()
