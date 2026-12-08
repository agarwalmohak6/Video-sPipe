import json
import math
import os
import shutil
import subprocess
import urllib.request
try:
    import cv2
    HAVE_CV2 = True
except ImportError:
    cv2 = None
    HAVE_CV2 = False
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

WORK_DIR = os.environ.get("WHATIF_WORK_DIR") or "/tmp/video_work"
os.makedirs(WORK_DIR, exist_ok=True)
FONT_DIR = "/tmp/fonts"
FPS = 30

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR) if os.path.basename(SCRIPT_DIR) == "cells" else SCRIPT_DIR
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")
LOCAL_FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")

os.makedirs(FONT_DIR, exist_ok=True)
FONT_URLS = {
    "Poppins-ExtraBold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-ExtraBold.ttf",
    "Anton-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf",
}
for fname, url in FONT_URLS.items():
    fpath = os.path.join(FONT_DIR, fname)
    local_copy = os.path.join(LOCAL_FONTS_DIR, fname)
    home_copy = os.path.expanduser(f"~/.fonts/{fname}")
    if (not os.path.exists(fpath) or os.path.getsize(fpath) < 10_000):
        for src in (local_copy, home_copy):
            if os.path.exists(src) and os.path.getsize(src) > 10_000:
                shutil.copy2(src, fpath)
                break
        else:
            try:
                urllib.request.urlretrieve(url, fpath)
            except Exception as e:
                print(f"Font download skipped ({fname}): {e}")

with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
with open(f"{WORK_DIR}/audio_meta.json") as f:
    audio_meta = json.load(f)

scenes = script_data["scenes"]
words = audio_meta["words"]
scene_windows = audio_meta["scene_windows"]
scene_durations = audio_meta["scene_durations"]
mouth_envelope = audio_meta.get("mouth_envelope", [])
total_dur = sum(scene_durations)

ASPECT = script_data.get("aspect", "9:16")
W, H = (1920, 1080) if ASPECT == "16:9" else (1080, 1920)
IS_VERT = (H > W)

INK = (24, 27, 34, 255)
WHITE = (255, 255, 255, 255)
YELLOW = (255, 212, 48, 255)
RED = (240, 74, 65, 255)
BLUE_PILL = (197, 232, 255, 255)
CYAN = (56, 165, 245, 255)


def load_font(size, bold=True):
    order = ["Poppins-ExtraBold.ttf", "Anton-Regular.ttf"] if bold else ["Anton-Regular.ttf", "Poppins-ExtraBold.ttf"]
    for name in order:
        for base in (FONT_DIR, LOCAL_FONTS_DIR, os.path.expanduser("~/.fonts")):
            p = os.path.join(base, name)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
    return ImageFont.load_default()


FONT_CAP = load_font(74 if IS_VERT else 64)
FONT_THUMB = load_font(112 if IS_VERT else 98, bold=False)
FONT_PILL = load_font(38 if IS_VERT else 32)
FONT_HEADER = load_font(40 if IS_VERT else 34)
FONT_METER_LBL = load_font(30 if IS_VERT else 26)
FONT_BRAND = load_font(32 if IS_VERT else 28)


def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def smoothstep(t):
    t = clamp01(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out_back(t):
    t = clamp01(t)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def make_sprite(w, h, fn):
    S = 2
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fn(d, w * S, h * S, S)
    return img.resize((w, h), Image.LANCZOS)


def paste_centered(canvas, sprite, cx, cy, scale=1.0, angle=0.0):
    if scale <= 0.02 or sprite is None:
        return
    sp = sprite
    if abs(scale - 1.0) > 0.012:
        nw = max(2, int(round(sp.width * scale)))
        nh = max(2, int(round(sp.height * scale)))
        sp = sp.resize((nw, nh), Image.BILINEAR)
    if abs(angle) > 0.25:
        sp = sp.rotate(-angle, resample=Image.BICUBIC, expand=True)
    x = int(round(cx - sp.width / 2))
    y = int(round(cy - sp.height / 2))
    canvas.alpha_composite(sp, (x, y))


def load_brand_logo():
    for c in [
        os.path.join(ASSETS_DIR, "logo.png"),
        os.path.join(PROJECT_DIR, "assets", "logo.png"),
        "assets/logo.png",
    ]:
        if os.path.exists(c):
            im = Image.open(c).convert("RGBA")
            th = 76 if IS_VERT else 66
            return im.resize((max(2, int(round(im.width * (th / im.height)))), th), Image.LANCZOS)

    w, h = 360, 88
    def draw(d, W2, H2, S):
        d.rounded_rectangle([8 * S, 10 * S, (w - 2) * S, (h - 2) * S], radius=40 * S, fill=(0, 0, 0, 80))
        d.rounded_rectangle([4 * S, 4 * S, (w - 6) * S, (h - 6) * S], radius=40 * S, fill=(18, 22, 33, 232), outline=(255, 255, 255, 220), width=4 * S)
        cx, cy, r = 44 * S, 43 * S, 24 * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YELLOW, outline=INK, width=4 * S)
        f_q = load_font(36 * S)
        f_w = load_font(32 * S)
        d.text((cx, cy - 2 * S), "?", font=f_q, fill=INK, anchor="mm")
        x0 = 82 * S
        d.text((x0, cy - 2 * S), "WhatIf", font=f_w, fill=YELLOW, anchor="lm")
        w1 = int(d.textlength("WhatIf", font=f_w))
        d.text((x0 + w1, cy - 2 * S), "Shorts", font=f_w, fill=WHITE, anchor="lm")
    return make_sprite(w, h, draw)


LOGO_SMALL = load_brand_logo()
th_big = 112 if IS_VERT else 94
LOGO_HERO = LOGO_SMALL.resize((max(2, int(round(LOGO_SMALL.width * (th_big / LOGO_SMALL.height)))), th_big), Image.LANCZOS)


def make_gradient_bar(w, h, top_alpha, bot_alpha):
    g = np.zeros((h, w, 4), dtype=np.uint8)
    g[:, :, 3] = np.linspace(top_alpha, bot_alpha, h, dtype=np.uint8)[:, None]
    return Image.fromarray(g, "RGBA")


BOT_SCRIM = make_gradient_bar(W, int(H * 0.30), 0, 145)
TOP_SCRIM = make_gradient_bar(W, int(H * 0.14), 105, 0)


# ================================================================
# LAYERED KNOWLEDGE-TOON BACKDROPS (with distant hills/skylines)
# ================================================================
BG_THEMES = {
    "sky_sand":      ((72, 166, 248), (150, 214, 253), (226, 198, 126), "hills_sand"),
    "sky_grass":     ((72, 166, 248), (150, 214, 253), (103, 198, 78),  "hills_green"),
    "sky_ocean":     ((65, 160, 245), (144, 212, 252), (48, 146, 232),  "ocean"),
    "soil_layers":   ((73, 166, 247), (141, 210, 252), (103, 198, 76),  "soil"),
    "night_city":    ((18, 28, 56),   (32, 48, 88),    (36, 44, 62),    "night_city"),
    "city_day":      ((86, 178, 248), (170, 224, 255), (120, 132, 150), "city_day"),
    "space_void":    ((11, 16, 34),   (22, 33, 64),    (14, 21, 44),    "stars"),
    "mars_surface":  ((120, 48, 36),  (192, 92, 58),   (186, 82, 46),   "mars"),
    "body_interior": ((64, 16, 28),   (95, 24, 42),    (50, 12, 22),    "cells"),
    "lab_clean":     ((214, 234, 254), (235, 245, 255), (182, 215, 248), "lab"),
    "tech_grid":     ((20, 32, 54),   (32, 50, 82),    (26, 40, 68),    "tech"),
    "prehistoric":   ((96, 184, 232), (182, 228, 242), (96, 174, 72),   "hills_green"),
}


def build_backdrop(theme_name):
    sky_top, sky_hor, gnd, mode = BG_THEMES.get(theme_name, BG_THEMES["sky_grass"])
    img = Image.new("RGBA", (W, H), (*sky_top, 255))
    d = ImageDraw.Draw(img)
    gy = int(H * (0.59 if IS_VERT else 0.67))
    hy = int(gy - H * 0.16)

    d.rectangle([0, hy, W, gy], fill=(*sky_hor, 255))

    # Distant depth layers behind horizon
    if mode in ("hills_green", "hills_sand"):
        hcol1 = (86, 174, 88, 255) if mode == "hills_green" else (210, 178, 108, 255)
        hcol2 = (74, 154, 76, 255) if mode == "hills_green" else (194, 162, 94, 255)
        d.pieslice([-int(W * 0.15), gy - 95, int(W * 0.58), gy + 95], 180, 360, fill=hcol2)
        d.pieslice([int(W * 0.35), gy - 115, int(W * 1.15), gy + 115], 180, 360, fill=hcol1)
    elif mode in ("night_city", "city_day"):
        rng = np.random.default_rng(77)
        b_col = (26, 36, 62, 255) if mode == "night_city" else (138, 168, 198, 255)
        w_col = (255, 218, 92, 220) if mode == "night_city" else (225, 242, 255, 210)
        bx = 10
        while bx < W - 40:
            bw = int(rng.integers(72, 128))
            bh = int(rng.integers(120, 260))
            d.rectangle([bx, gy - bh, bx + bw, gy], fill=b_col, outline=(18, 24, 38, 140), width=3)
            for wy in range(gy - bh + 18, gy - 20, 28):
                for wx in range(bx + 14, bx + bw - 18, 24):
                    if rng.random() > 0.35:
                        d.rectangle([wx, wy, wx + 10, wy + 14], fill=w_col)
            bx += bw + 10
    elif mode == "mars":
        d.pieslice([-80, gy - 85, int(W * 0.55), gy + 85], 180, 360, fill=(154, 66, 38, 255))
        d.pieslice([int(W * 0.42), gy - 110, W + 80, gy + 110], 180, 360, fill=(138, 56, 34, 255))
    elif mode == "lab":
        for gx in range(0, W, 90):
            d.line([(gx, 0), (gx, gy)], fill=(195, 222, 248, 120), width=2)
        for gyy in range(0, gy, 90):
            d.line([(0, gyy), (W, gyy)], fill=(195, 222, 248, 120), width=2)
    elif mode == "tech":
        for gx in range(0, W, 80):
            d.line([(gx, 0), (gx, H)], fill=(45, 76, 124, 120), width=2)
        for gyy in range(0, H, 80):
            d.line([(0, gyy), (W, gyy)], fill=(45, 76, 124, 120), width=2)

    # Ground region
    d.rectangle([0, gy, W, H], fill=(*gnd, 255))
    darker = tuple(max(0, c - 16) for c in gnd) + (255,)
    d.rectangle([0, gy + int(H * 0.21), W, H], fill=darker)

    if mode == "soil":
        d.rectangle([0, gy, W, gy + int(H * 0.04)], fill=(103, 198, 76, 255))
        d.rectangle([0, gy + int(H * 0.04), W, gy + int(H * 0.17)], fill=(139, 94, 60, 255))
        d.rectangle([0, gy + int(H * 0.17), W, H], fill=(94, 60, 36, 255))
        d.line([(0, gy + int(H * 0.04)), (W, gy + int(H * 0.04))], fill=INK, width=5)
        d.line([(0, gy + int(H * 0.17)), (W, gy + int(H * 0.17))], fill=INK, width=5)
    elif mode in ("stars", "night_city", "mars"):
        rng = np.random.default_rng(42)
        for _ in range(48):
            sx = int(rng.integers(20, W - 20))
            sy = int(rng.integers(24, gy - 30))
            r = int(rng.integers(2, 5))
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 255, 225, 190))
    elif mode == "cells":
        rng = np.random.default_rng(9)
        for _ in range(22):
            sx = int(rng.integers(30, W - 30))
            sy = int(rng.integers(30, H - 30))
            r = int(rng.integers(14, 36))
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(125, 32, 56, 95))

    if theme_name not in ("space_void", "body_interior", "tech_grid"):
        d.line([(0, gy), (W, gy)], fill=INK, width=6)
    return img, gy


# Soft background drifting puff cloud (pure scenery parallax)
def build_bg_puff():
    w, h = 190, 74
    def draw(d, W2, H2, S):
        for cx, cy, r in [(54, 42, 26), (95, 30, 34), (138, 42, 26)]:
            d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=(255, 255, 255, 150))
        d.rectangle([50 * S, 36 * S, 140 * S, 68 * S], fill=(255, 255, 255, 150))
    return make_sprite(w, h, draw)


BG_PUFF = build_bg_puff()


def draw_bg_dynamics(frame, theme_name, gy, t):
    d = ImageDraw.Draw(frame)
    if theme_name in ("sky_sand", "sky_grass", "sky_ocean", "city_day", "prehistoric", "lab_clean"):
        for k in range(3):
            x = int(((t * (18 + k * 6) + k * 420) % (W + 240)) - 120)
            y = int(H * (0.17 + (k % 2) * 0.08))
            paste_centered(frame, BG_PUFF, x, y, scale=0.85 + 0.15 * (k % 2))
    if theme_name == "sky_ocean":
        for k in range(6):
            wx = int(((t * 36 + k * 210) % (W + 140)) - 70)
            wy = gy + 45 + (k % 3) * 70
            d.arc([wx - 45, wy - 10, wx + 45, wy + 18], 180, 360, fill=(210, 240, 255, 190), width=5)
    elif theme_name in ("space_void", "night_city"):
        for k in range(10):
            sx = (k * 137 + 90) % (W - 60) + 30
            sy = (k * 97 + 120) % (gy - 60) + 30
            tw = 0.5 + 0.5 * math.sin(t * 3.5 + k * 1.7)
            rr = int(2 + 4 * tw)
            d.ellipse([sx - rr, sy - rr, sx + rr, sy + rr], fill=(255, 252, 200, int(110 + 135 * tw)))


# ================================================================
# ARTICULATED 30FPS ANIMATED MASCOT (legs walk/run, arms wave, mouth talks!)
# ================================================================
MASCOT_POSE_CACHE = {}


def get_mascot_sprite(mood="happy", blink=False, mouth_bin=0, stride_bin=0, arm_mode="wave"):
    key = (mood, blink, mouth_bin, stride_bin, arm_mode)
    if key in MASCOT_POSE_CACHE:
        return MASCOT_POSE_CACHE[key]
    if len(MASCOT_POSE_CACHE) > 700:
        MASCOT_POSE_CACHE.clear()

    phase = (stride_bin / 12.0) * 2.0 * math.pi
    stride = math.sin(phase) if arm_mode == "run" else 0.0
    wave = math.sin(phase) * 26.0

    w, h = 320, 430
    def draw(d, W2, H2, S):
        cx = W2 // 2
        skin = (142, 214, 118) if mood == "green" else (118, 215, 196)
        shirt = (243, 156, 18)
        pants = (44, 62, 80)

        # Ground shadow (pulses slightly with step)
        sh_rx = (70 - abs(stride) * 10) * S
        d.ellipse([cx - sh_rx, 386 * S, cx + sh_rx, 412 * S], fill=(0, 0, 0, 52))

        # Animated Legs & Shoes
        l_off = int(stride * 22 * S)
        r_off = int(-stride * 22 * S)
        l_lift = int(max(0.0, stride) * 12 * S)
        r_lift = int(max(0.0, -stride) * 12 * S)

        d.rounded_rectangle([cx - 42 * S + l_off, 298 * S, cx - 10 * S + l_off, 382 * S - l_lift], radius=10 * S, fill=pants, outline=INK, width=5 * S)
        d.rounded_rectangle([cx + 10 * S + r_off, 298 * S, cx + 42 * S + r_off, 382 * S - r_lift], radius=10 * S, fill=pants, outline=INK, width=5 * S)
        d.rounded_rectangle([cx - 56 * S + l_off, 368 * S - l_lift, cx - 6 * S + l_off, 398 * S - l_lift], radius=12 * S, fill=WHITE, outline=INK, width=5 * S)
        d.rounded_rectangle([cx + 6 * S + r_off, 368 * S - r_lift, cx + 56 * S + r_off, 398 * S - r_lift], radius=12 * S, fill=WHITE, outline=INK, width=5 * S)

        # Articulated Arms (left waves / swings opposite stride; right gestures!)
        if mood in ("shocked", "dizzy") or arm_mode == "panic":
            ay_l = -42 + math.sin(phase * 2) * 18
            ay_r = -42 - math.sin(phase * 2) * 18
        elif arm_mode == "run":
            ay_l = -10 - stride * 34
            ay_r = -10 + stride * 34
        else:
            ay_l = 16 + wave * 0.35
            ay_r = -28 - wave * 0.9

        for side, ay in [(-1, ay_l), (1, ay_r)]:
            sx0 = cx + side * 52 * S
            sy0 = 204 * S
            ex0 = cx + side * 112 * S
            ey0 = (204 + ay) * S
            d.line([(sx0, sy0), (ex0, ey0)], fill=INK, width=26 * S)
            d.line([(sx0, sy0), (ex0, ey0)], fill=shirt, width=14 * S)
            d.ellipse([ex0 - 17 * S, ey0 - 17 * S, ex0 + 17 * S, ey0 + 17 * S], fill=skin, outline=INK, width=5 * S)

        # Torso (Orange Sweater with collar detail)
        d.rounded_rectangle([cx - 56 * S, 178 * S, cx + 56 * S, 308 * S], radius=28 * S, fill=shirt, outline=INK, width=5 * S)
        d.arc([cx - 24 * S, 168 * S, cx + 24 * S, 196 * S], 0, 180, fill=INK, width=5 * S)

        # Head (tiny subtle nod on walk/talk)
        r = 76 * S
        hy = (100 - abs(stride) * 4) * S
        d.ellipse([cx - r, hy - r, cx + r, hy + r], fill=skin, outline=INK, width=5 * S)

        # Expressive Eyes + Pupils
        ex = 30 * S
        ey = hy - 10 * S
        if blink or mood == "sleeping":
            for side in (-1, 1):
                d.arc([cx + side * ex - 20 * S, ey - 12 * S, cx + side * ex + 20 * S, ey + 14 * S], 0, 180, fill=INK, width=6 * S)
        else:
            er = 22 * S
            for side in (-1, 1):
                ecx = cx + side * ex
                d.ellipse([ecx - er, ey - er, ecx + er, ey + er], fill=WHITE, outline=INK, width=4 * S)
                pr = 8 * S
                px_off = int(math.cos(phase * 0.5) * 3 * S)
                d.ellipse([ecx - pr + px_off, ey - pr, ecx + pr + px_off, ey + pr], fill=INK)
                d.ellipse([ecx - 3 * S + px_off, ey - 7 * S, ecx + 3 * S + px_off, ey - 1 * S], fill=WHITE)
                if mood == "tired":
                    d.pieslice([ecx - er, ey - er, ecx + er, ey + er], 180, 360, fill=skin, outline=INK, width=4 * S)
                if mood == "old":
                    d.ellipse([ecx - er - 4 * S, ey - er - 4 * S, ecx + er + 4 * S, ey + er + 4 * S], outline=INK, width=4 * S)

        # Eyebrows
        if mood in ("worried", "shiver"):
            d.line([(cx - 46 * S, hy - 38 * S), (cx - 12 * S, hy - 48 * S)], fill=INK, width=6 * S)
            d.line([(cx + 12 * S, hy - 48 * S), (cx + 46 * S, hy - 38 * S)], fill=INK, width=6 * S)
        elif mood in ("shocked", "dizzy"):
            d.arc([cx - 48 * S, hy - 56 * S, cx - 12 * S, hy - 34 * S], 180, 360, fill=INK, width=6 * S)
            d.arc([cx + 12 * S, hy - 56 * S, cx + 48 * S, hy - 34 * S], 180, 360, fill=INK, width=6 * S)
        elif mood == "angry":
            d.line([(cx - 46 * S, hy - 48 * S), (cx - 12 * S, hy - 36 * S)], fill=INK, width=6 * S)
            d.line([(cx + 12 * S, hy - 36 * S), (cx + 46 * S, hy - 48 * S)], fill=INK, width=6 * S)

        # Old mustache option for 300-years topic
        if mood == "old":
            d.chord([cx - 32 * S, hy + 14 * S, cx, hy + 34 * S], 180, 360, fill=WHITE, outline=INK, width=4 * S)
            d.chord([cx, hy + 14 * S, cx + 32 * S, hy + 34 * S], 180, 360, fill=WHITE, outline=INK, width=4 * S)

        # Lip-synced Mouth
        my = hy + 32 * S
        if mood in ("shocked", "dizzy"):
            mr = (12 + mouth_bin * 3) * S
            d.ellipse([cx - mr, my - mr * 0.85, cx + mr, my + mr * 1.15], fill=(192, 57, 43), outline=INK, width=4 * S)
        elif mood in ("worried", "shiver"):
            if mouth_bin >= 2:
                d.ellipse([cx - 16 * S, my - 4 * S, cx + 16 * S, my + 18 * S], fill=(192, 57, 43), outline=INK, width=4 * S)
            else:
                d.arc([cx - 22 * S, my - 4 * S, cx + 22 * S, my + 22 * S], 180, 360, fill=INK, width=6 * S)
        else:
            if mouth_bin == 0:
                d.arc([cx - 22 * S, my - 10 * S, cx + 22 * S, my + 16 * S], 10, 170, fill=INK, width=6 * S)
            elif mouth_bin == 1:
                d.chord([cx - 22 * S, my - 12 * S, cx + 22 * S, my + 18 * S], 0, 180, fill=(192, 57, 43), outline=INK, width=4 * S)
            else:
                open_h = (22 + mouth_bin * 4) * S
                d.chord([cx - 26 * S, my - 14 * S, cx + 26 * S, my + open_h], 0, 180, fill=(192, 57, 43), outline=INK, width=4 * S)
                d.chord([cx - 14 * S, my + open_h - 14 * S, cx + 14 * S, my + open_h], 180, 360, fill=(255, 143, 171))

    sp = make_sprite(w, h, draw)
    MASCOT_POSE_CACHE[key] = sp
    return sp


# ================================================================
# CORE & EXPANDED CARTOON VECTOR PROPS (45+ Supersampled Sprites)
# ================================================================
def build_pill_sprite(text, color_key="white", font=FONT_PILL):
    bg_map = {"white": WHITE, "yellow": YELLOW, "red": RED, "blue": BLUE_PILL}
    bg = bg_map.get(color_key, WHITE)
    fg = WHITE if color_key == "red" else INK
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    bbox = tmp.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 28, 16
    pw = tw + pad_x * 2
    ph = th + pad_y * 2 + 4
    w, h = pw + 12, ph + 12

    def draw(d, W2, H2, S):
        d.rounded_rectangle([8 * S, 8 * S, (pw + 4) * S, (ph + 4) * S], radius=(ph * S) // 2, fill=(0, 0, 0, 70))
        d.rounded_rectangle([4 * S, 4 * S, pw * S, ph * S], radius=(ph * S) // 2, fill=bg, outline=INK, width=5 * S)

    sp = make_sprite(w, h, draw)
    d = ImageDraw.Draw(sp)
    tx = 4 + (pw - tw) // 2 - bbox[0]
    ty = 4 + (ph - th) // 2 - bbox[1] - 2
    d.text((tx, ty), text, font=font, fill=fg)
    return sp


def build_sun_rays():
    w, h = 290, 290
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        for k in range(12):
            ang = math.radians(k * 30)
            x1 = cx + math.cos(ang) * 74 * S
            y1 = cy + math.sin(ang) * 74 * S
            x2 = cx + math.cos(ang) * 124 * S
            y2 = cy + math.sin(ang) * 124 * S
            d.line([(x1, y1), (x2, y2)], fill=INK, width=18 * S)
            d.line([(x1, y1), (x2, y2)], fill=(255, 212, 59), width=10 * S)
    return make_sprite(w, h, draw)


def build_sun_face(mood="happy"):
    w, h = 170, 170
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        r = 68 * S
        body_col = (255, 160, 48) if mood == "angry" else (255, 212, 59)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=body_col, outline=INK, width=5 * S)
        for side in (-1, 1):
            ex = cx + side * 22 * S
            ey = cy - 10 * S
            d.ellipse([ex - 10 * S, ey - 10 * S, ex + 10 * S, ey + 10 * S], fill=WHITE, outline=INK, width=3 * S)
            d.ellipse([ex - 4 * S, ey - 4 * S, ex + 4 * S, ey + 4 * S], fill=INK)
        if mood == "angry":
            d.line([(cx - 34 * S, cy - 26 * S), (cx - 10 * S, cy - 18 * S)], fill=INK, width=5 * S)
            d.line([(cx + 34 * S, cy - 26 * S), (cx + 10 * S, cy - 18 * S)], fill=INK, width=5 * S)
            d.arc([cx - 20 * S, cy + 14 * S, cx + 20 * S, cy + 34 * S], 180, 360, fill=INK, width=5 * S)
        else:
            d.arc([cx - 22 * S, cy + 2 * S, cx + 22 * S, cy + 32 * S], 10, 170, fill=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_earth_sprite(mood="happy", dark=False):
    w, h = 330, 330
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        r = 138 * S
        sea = (22, 42, 74) if dark else (56, 158, 244)
        land = (32, 78, 56) if dark else (88, 201, 82)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=sea, outline=INK, width=6 * S)
        d.ellipse([cx - 102 * S, cy - 86 * S, cx - 16 * S, cy - 14 * S], fill=land, outline=INK, width=4 * S)
        d.ellipse([cx + 20 * S, cy - 64 * S, cx + 108 * S, cy + 28 * S], fill=land, outline=INK, width=4 * S)
        d.ellipse([cx - 58 * S, cy + 32 * S, cx + 44 * S, cy + 112 * S], fill=land, outline=INK, width=4 * S)
        if dark:
            # Tiny glowing amber city lights across night continents
            for lx, ly in [(-60, -48), (-42, -56), (55, -24), (72, -12), (-10, 68)]:
                d.ellipse([cx + (lx - 4) * S, cy + (ly - 4) * S, cx + (lx + 4) * S, cy + (ly + 4) * S], fill=YELLOW)
        for side in (-1, 1):
            ex = cx + side * 42 * S
            ey = cy - 14 * S
            d.ellipse([ex - 20 * S, ey - 20 * S, ex + 20 * S, ey + 20 * S], fill=WHITE, outline=INK, width=4 * S)
            d.ellipse([ex - 8 * S, ey - 8 * S, ex + 8 * S, ey + 8 * S], fill=INK)
        if mood in ("shocked", "dizzy"):
            d.ellipse([cx - 18 * S, cy + 28 * S, cx + 18 * S, cy + 64 * S], fill=(192, 57, 43), outline=INK, width=4 * S)
        elif mood in ("worried", "shiver"):
            d.arc([cx - 28 * S, cy + 34 * S, cx + 28 * S, cy + 62 * S], 180, 360, fill=INK, width=5 * S)
        else:
            d.chord([cx - 28 * S, cy + 20 * S, cx + 28 * S, cy + 62 * S], 0, 180, fill=(192, 57, 43), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_cloud_sprite(mood="happy"):
    w, h = 280, 180
    def draw(d, W2, H2, S):
        fill = (84, 99, 117) if mood == "storm" else WHITE
        cx, cy = W2 // 2, H2 // 2 + 10 * S
        puffs = [(-68, 8, 42), (-25, -24, 52), (30, -20, 48), (72, 10, 40)]
        for dx, dy, r in puffs:
            d.ellipse([cx + (dx - r - 6) * S, cy + (dy - r - 6) * S, cx + (dx + r + 6) * S, cy + (dy + r + 6) * S], fill=INK)
        d.rectangle([cx - 72 * S, cy - 10 * S, cx + 74 * S, cy + 56 * S], fill=INK)
        for dx, dy, r in puffs:
            d.ellipse([cx + (dx - r) * S, cy + (dy - r) * S, cx + (dx + r) * S, cy + (dy + r) * S], fill=fill)
        d.rectangle([cx - 68 * S, cy - 6 * S, cx + 70 * S, cy + 50 * S], fill=fill)
        for side in (-1, 1):
            ex = cx + side * 26 * S
            ey = cy + 6 * S
            d.ellipse([ex - 13 * S, ey - 13 * S, ex + 13 * S, ey + 13 * S], fill=WHITE, outline=INK, width=3 * S)
            d.ellipse([ex - 5 * S, ey - 5 * S, ex + 5 * S, ey + 5 * S], fill=INK)
            if mood == "storm":
                d.line([(ex - 14 * S, ey - 18 * S), (ex + 14 * S, ey - 10 * S if side == -1 else ey - 22 * S)], fill=INK, width=4 * S)
        if mood == "storm":
            d.arc([cx - 16 * S, cy + 24 * S, cx + 16 * S, cy + 40 * S], 180, 360, fill=INK, width=4 * S)
        else:
            d.arc([cx - 14 * S, cy + 16 * S, cx + 14 * S, cy + 34 * S], 0, 180, fill=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_moon_sprite(ghost=False):
    w, h = 190, 190
    def draw(d, W2, H2, S):
        fill = (214, 222, 232, 95) if ghost else (220, 228, 238, 255)
        ol = (255, 255, 255, 210) if ghost else INK
        d.ellipse([16 * S, 16 * S, W2 - 16 * S, H2 - 16 * S], fill=fill, outline=ol, width=5 * S)
        c_fill = (176, 186, 198, 90 if ghost else 255)
        for cx, cy, r in [(60, 64, 16), (124, 88, 20), (84, 130, 13)]:
            d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=c_fill, outline=ol, width=3 * S)
        if not ghost:
            cx, cy = W2 // 2, H2 // 2
            for side in (-1, 1):
                d.ellipse([cx + side * 22 * S - 6 * S, cy - 8 * S, cx + side * 22 * S + 6 * S, cy + 4 * S], fill=INK)
            d.arc([cx - 16 * S, cy + 10 * S, cx + 16 * S, cy + 28 * S], 10, 170, fill=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_mars_sprite():
    w, h = 290, 290
    def draw(d, W2, H2, S):
        cx, cy, r = W2 // 2, H2 // 2, 118 * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(214, 96, 62), outline=INK, width=6 * S)
        for dx, dy, cr in [(-45, -35, 24), (48, 20, 30), (-20, 56, 18)]:
            d.ellipse([cx + (dx - cr) * S, cy + (dy - cr) * S, cx + (dx + cr) * S, cy + (dy + cr) * S], fill=(176, 72, 46), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_jupiter_sun_sprite():
    w, h = 300, 300
    def draw(d, W2, H2, S):
        cx, cy, r = W2 // 2, H2 // 2, 112 * S
        d.ellipse([cx - 134 * S, cy - 134 * S, cx + 134 * S, cy + 134 * S], fill=(255, 190, 50, 90))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 130, 42), outline=INK, width=6 * S)
        d.rounded_rectangle([cx - 96 * S, cy - 42 * S, cx + 96 * S, cy - 16 * S], radius=12 * S, fill=(255, 204, 72))
        d.ellipse([cx - 26 * S, cy + 16 * S, cx + 52 * S, cy + 54 * S], fill=(224, 78, 38), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_asteroid_sprite():
    w, h = 210, 210
    def draw(d, W2, H2, S):
        pts = [(48*S, 40*S), (138*S, 24*S), (186*S, 92*S), (154*S, 174*S), (62*S, 182*S), (22*S, 118*S)]
        d.polygon(pts, fill=(132, 124, 118), outline=INK, width=6 * S)
        for cx, cy, r in [(86, 86, 18), (134, 122, 14)]:
            d.ellipse([(cx-r)*S, (cy-r)*S, (cx+r)*S, (cy+r)*S], fill=(102, 95, 90), outline=INK, width=3 * S)
    return make_sprite(w, h, draw)


def build_bee_sprite():
    w, h = 190, 170
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2 + 12 * S
        # Wings
        d.ellipse([cx - 48 * S, cy - 66 * S, cx - 2 * S, cy - 14 * S], fill=(210, 240, 255), outline=INK, width=4 * S)
        d.ellipse([cx + 2 * S, cy - 66 * S, cx + 48 * S, cy - 14 * S], fill=(210, 240, 255), outline=INK, width=4 * S)
        # Body
        d.ellipse([cx - 56 * S, cy - 32 * S, cx + 56 * S, cy + 36 * S], fill=YELLOW, outline=INK, width=5 * S)
        d.rectangle([cx - 18 * S, cy - 30 * S, cx - 2 * S, cy + 34 * S], fill=INK)
        d.rectangle([cx + 14 * S, cy - 28 * S, cx + 30 * S, cy + 32 * S], fill=INK)
        # Cute eye
        d.ellipse([cx - 40 * S, cy - 12 * S, cx - 24 * S, cy + 4 * S], fill=WHITE, outline=INK, width=3 * S)
        d.ellipse([cx - 35 * S, cy - 7 * S, cx - 29 * S, cy - 1 * S], fill=INK)
    return make_sprite(w, h, draw)


def build_flower_sprite():
    w, h = 180, 230
    def draw(d, W2, H2, S):
        cx = W2 // 2
        d.line([(cx, 96 * S), (cx, H2 - 14 * S)], fill=INK, width=16 * S)
        d.line([(cx, 96 * S), (cx, H2 - 14 * S)], fill=(82, 183, 72), width=8 * S)
        for ang_d in range(0, 360, 60):
            a = math.radians(ang_d)
            px = cx + math.cos(a) * 34 * S
            py = 76 * S + math.sin(a) * 34 * S
            d.ellipse([px - 22 * S, py - 22 * S, px + 22 * S, py + 22 * S], fill=(255, 118, 168), outline=INK, width=4 * S)
        d.ellipse([cx - 24 * S, 52 * S, cx + 24 * S, 100 * S], fill=YELLOW, outline=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_ant_sprite():
    w, h = 210, 160
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        for lx in (-42, 0, 42):
            d.line([(cx + lx * S, cy + 12 * S), (cx + (lx - 18) * S, cy + 52 * S)], fill=INK, width=6 * S)
            d.line([(cx + lx * S, cy + 12 * S), (cx + (lx + 18) * S, cy + 52 * S)], fill=INK, width=6 * S)
        d.ellipse([cx + 18 * S, cy - 22 * S, cx + 82 * S, cy + 32 * S], fill=(176, 58, 46), outline=INK, width=5 * S)
        d.ellipse([cx - 24 * S, cy - 16 * S, cx + 24 * S, cy + 26 * S], fill=(192, 68, 54), outline=INK, width=5 * S)
        d.ellipse([cx - 72 * S, cy - 22 * S, cx - 18 * S, cy + 28 * S], fill=(192, 68, 54), outline=INK, width=5 * S)
        d.ellipse([cx - 58 * S, cy - 10 * S, cx - 44 * S, cy + 4 * S], fill=WHITE, outline=INK, width=3 * S)
        d.ellipse([cx - 54 * S, cy - 6 * S, cx - 48 * S, cy], fill=INK)
    return make_sprite(w, h, draw)


def build_dinosaur_sprite():
    w, h = 280, 260
    def draw(d, W2, H2, S):
        col = (88, 194, 96)
        d.polygon([(36*S, 198*S), (110*S, 146*S), (126*S, 188*S)], fill=col, outline=INK, width=5 * S)
        d.rounded_rectangle([88*S, 114*S, 196*S, 196*S], radius=34*S, fill=col, outline=INK, width=5 * S)
        d.rectangle([104*S, 186*S, 130*S, 236*S], fill=col, outline=INK, width=5 * S)
        d.rectangle([158*S, 186*S, 184*S, 236*S], fill=col, outline=INK, width=5 * S)
        d.rounded_rectangle([156*S, 38*S, 244*S, 108*S], radius=24*S, fill=col, outline=INK, width=5 * S)
        d.rectangle([158*S, 86*S, 194*S, 136*S], fill=col, outline=INK, width=5 * S)
        d.ellipse([204*S, 52*S, 224*S, 72*S], fill=WHITE, outline=INK, width=3 * S)
        d.ellipse([210*S, 58*S, 218*S, 66*S], fill=INK)
    return make_sprite(w, h, draw)


def build_phone_sprite():
    w, h = 150, 240
    def draw(d, W2, H2, S):
        d.rounded_rectangle([24 * S, 16 * S, W2 - 24 * S, H2 - 16 * S], radius=24 * S, fill=(32, 40, 56), outline=INK, width=6 * S)
        d.rounded_rectangle([36 * S, 34 * S, W2 - 36 * S, H2 - 42 * S], radius=14 * S, fill=(96, 195, 255), outline=INK, width=4 * S)
        d.ellipse([W2 // 2 - 8 * S, H2 - 32 * S, W2 // 2 + 8 * S, H2 - 16 * S], fill=WHITE)
    return make_sprite(w, h, draw)


def build_wifi_off_sprite():
    w, h = 230, 210
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, 152 * S
        for r in (104, 72, 40):
            d.arc([cx - r * S, cy - r * S, cx + r * S, cy + r * S], 225, 315, fill=WHITE, width=12 * S)
        d.ellipse([cx - 12 * S, cy - 12 * S, cx + 12 * S, cy + 12 * S], fill=WHITE, outline=INK, width=4 * S)
        d.line([(42 * S, 36 * S), (188 * S, 168 * S)], fill=INK, width=22 * S)
        d.line([(42 * S, 36 * S), (188 * S, 168 * S)], fill=RED, width=12 * S)
    return make_sprite(w, h, draw)


def build_network_web_sprite():
    w, h = 260, 230
    def draw(d, W2, H2, S):
        nodes = [(130, 48), (54, 118), (206, 118), (92, 186), (168, 186)]
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                d.line([(nodes[i][0]*S, nodes[i][1]*S), (nodes[j][0]*S, nodes[j][1]*S)], fill=(120, 210, 255), width=5 * S)
        for nx, ny in nodes:
            d.ellipse([(nx-18)*S, (ny-18)*S, (nx+18)*S, (ny+18)*S], fill=YELLOW, outline=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_robot_sprite():
    w, h = 230, 260
    def draw(d, W2, H2, S):
        cx = W2 // 2
        d.line([(cx, 24*S), (cx, 54*S)], fill=INK, width=8*S)
        d.ellipse([cx - 12*S, 12*S, cx + 12*S, 36*S], fill=RED, outline=INK, width=4*S)
        d.rounded_rectangle([cx - 56*S, 50*S, cx + 56*S, 134*S], radius=18*S, fill=(176, 190, 206), outline=INK, width=5*S)
        d.rounded_rectangle([cx - 38*S, 72*S, cx + 38*S, 104*S], radius=8*S, fill=(22, 34, 52))
        d.ellipse([cx - 24*S, 80*S, cx - 10*S, 94*S], fill=(80, 240, 255))
        d.ellipse([cx + 10*S, 80*S, cx + 24*S, 94*S], fill=(80, 240, 255))
        d.rounded_rectangle([cx - 48*S, 142*S, cx + 48*S, 232*S], radius=16*S, fill=(142, 158, 176), outline=INK, width=5*S)
        d.ellipse([cx - 16*S, 168*S, cx + 16*S, 200*S], fill=YELLOW, outline=INK, width=4*S)
    return make_sprite(w, h, draw)


def build_money_bill_sprite():
    w, h = 230, 145
    def draw(d, W2, H2, S):
        d.rounded_rectangle([14*S, 18*S, W2-14*S, H2-18*S], radius=14*S, fill=(106, 204, 98), outline=INK, width=5*S)
        d.rounded_rectangle([28*S, 30*S, W2-28*S, H2-30*S], radius=8*S, outline=(46, 128, 42), width=3*S)
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([cx-28*S, cy-28*S, cx+28*S, cy+28*S], fill=(166, 234, 146), outline=INK, width=4*S)
        d.text((cx, cy), "$", font=load_font(40*S), fill=INK, anchor="mm")
    return make_sprite(w, h, draw)


def build_hospital_sprite():
    w, h = 240, 240
    def draw(d, W2, H2, S):
        d.rectangle([28*S, 44*S, W2-28*S, H2-14*S], fill=WHITE, outline=INK, width=6*S)
        d.rectangle([W2//2-14*S, 68*S, W2//2+14*S, 134*S], fill=RED)
        d.rectangle([W2//2-34*S, 88*S, W2//2+34*S, 114*S], fill=RED)
        d.rectangle([W2//2-22*S, H2-68*S, W2//2+22*S, H2-14*S], fill=(120, 195, 245), outline=INK, width=4*S)
    return make_sprite(w, h, draw)


def build_city_buildings_sprite():
    w, h = 340, 240
    def draw(d, W2, H2, S):
        for x0, x1, top, col in [(22, 108, 68, (112, 140, 174)), (114, 218, 28, (92, 122, 158)), (224, 318, 86, (132, 158, 188))]:
            d.rectangle([x0*S, top*S, x1*S, H2-12*S], fill=col, outline=INK, width=5*S)
            for wy in range(top+18, H2-36, 28):
                for wx in range(x0+14, x1-18, 24):
                    d.rectangle([wx*S, wy*S, (wx+12)*S, (wy+16)*S], fill=YELLOW, outline=INK, width=2*S)
    return make_sprite(w, h, draw)


def build_sugar_cube_sprite():
    w, h = 190, 180
    def draw(d, W2, H2, S):
        d.rounded_rectangle([32*S, 32*S, W2-32*S, H2-32*S], radius=20*S, fill=WHITE, outline=INK, width=6*S)
        for dx, dy in [(68, 72), (118, 66), (86, 114), (126, 110)]:
            d.ellipse([(dx-4)*S, (dy-4)*S, (dx+4)*S, (dy+4)*S], fill=(190, 210, 228))
    return make_sprite(w, h, draw)


def build_bed_sprite():
    w, h = 280, 180
    def draw(d, W2, H2, S):
        d.rectangle([22*S, 42*S, 46*S, H2-16*S], fill=(127, 79, 36), outline=INK, width=5*S)
        d.rectangle([W2-44*S, 76*S, W2-22*S, H2-16*S], fill=(127, 79, 36), outline=INK, width=5*S)
        d.rounded_rectangle([40*S, 88*S, W2-36*S, H2-36*S], radius=16*S, fill=(96, 178, 248), outline=INK, width=5*S)
        d.rounded_rectangle([46*S, 68*S, 108*S, 102*S], radius=12*S, fill=WHITE, outline=INK, width=4*S)
    return make_sprite(w, h, draw)


def build_teleporter_sprite():
    w, h = 230, 270
    def draw(d, W2, H2, S):
        cx = W2 // 2
        d.ellipse([32*S, 28*S, W2-32*S, H2-28*S], fill=(56, 216, 255, 190), outline=INK, width=6*S)
        d.ellipse([54*S, 50*S, W2-54*S, H2-50*S], fill=(210, 250, 255, 220), outline=(56, 165, 245), width=5*S)
        d.rounded_rectangle([24*S, H2-38*S, W2-24*S, H2-14*S], radius=10*S, fill=(102, 114, 132), outline=INK, width=5*S)
    return make_sprite(w, h, draw)


def build_leaf_sunlight_sprite():
    w, h = 200, 190
    def draw(d, W2, H2, S):
        d.chord([28*S, 36*S, 172*S, 156*S], 0, 360, fill=(88, 206, 86), outline=INK, width=6*S)
        d.line([(28*S, 96*S), (168*S, 96*S)], fill=INK, width=5*S)
        d.line([(72*S, 96*S), (102*S, 64*S)], fill=INK, width=4*S)
        d.line([(106*S, 96*S), (134*S, 126*S)], fill=INK, width=4*S)
    return make_sprite(w, h, draw)


def build_speech_bubble_sprite():
    w, h = 210, 170
    def draw(d, W2, H2, S):
        d.rounded_rectangle([20*S, 20*S, W2-20*S, H2-44*S], radius=28*S, fill=WHITE, outline=INK, width=6*S)
        d.polygon([(64*S, H2-48*S), (92*S, H2-48*S), (52*S, H2-14*S)], fill=WHITE, outline=INK, width=5*S)
        for dx in (70, 105, 140):
            d.ellipse([(dx-7)*S, 72*S, (dx+7)*S, 86*S], fill=INK)
    return make_sprite(w, h, draw)


def build_mountain_sprite(extra=""):
    w, h = 440, 300
    def draw(d, W2, H2, S):
        base_y = H2 - 20 * S
        peak = (W2 // 2, 24 * S)
        left = (24 * S, base_y)
        right = (W2 - 24 * S, base_y)
        d.polygon([peak, right, left], fill=(141, 153, 174), outline=INK, width=6 * S)
        cap_l = (W2 // 2 - 58 * S, 96 * S)
        cap_r = (W2 // 2 + 58 * S, 96 * S)
        d.polygon([peak, cap_r, (W2 // 2 + 24 * S, 114 * S), (W2 // 2, 96 * S), (W2 // 2 - 24 * S, 114 * S), cap_l],
                  fill=WHITE, outline=INK, width=5 * S)
        if "snowmelt" in (extra or ""):
            pts = [(W2 // 2 + 22 * S, 108 * S), (W2 // 2 + 65 * S, 165 * S), (W2 - 54 * S, base_y - 10 * S), (W2 - 12 * S, base_y)]
            d.line(pts, fill=INK, width=22 * S, joint="curve")
            d.line(pts, fill=(54, 165, 245), width=12 * S, joint="curve")
    return make_sprite(w, h, draw)


def build_trees_sprite():
    w, h = 380, 230
    def draw(d, W2, H2, S):
        for tx, ty, sc in [(75, 115, 0.85), (190, 95, 1.05), (305, 115, 0.85)]:
            cx, cy = tx * S, ty * S
            d.rectangle([cx - 10 * sc * S, cy + 25 * sc * S, cx + 10 * sc * S, H2 - 12 * S],
                        fill=(127, 79, 36), outline=INK, width=5 * S)
            for dx, dy, r in [(0, -24, 34), (-26, 8, 28), (26, 8, 28)]:
                d.ellipse([cx + (dx - r) * sc * S, cy + (dy - r) * sc * S,
                           cx + (dx + r) * sc * S, cy + (dy + r) * sc * S], fill=INK)
            for dx, dy, r in [(0, -24, 30), (-26, 8, 24), (26, 8, 24)]:
                d.ellipse([cx + (dx - r) * sc * S, cy + (dy - r) * sc * S,
                           cx + (dx + r) * sc * S, cy + (dy + r) * sc * S], fill=(82, 183, 72))
    return make_sprite(w, h, draw)


def build_stump_sprite():
    w, h = 210, 150
    def draw(d, W2, H2, S):
        d.polygon([(52*S, 48*S), (158*S, 48*S), (176*S, 128*S), (34*S, 128*S)], fill=(127, 79, 36), outline=INK, width=5*S)
        d.ellipse([50*S, 32*S, 160*S, 66*S], fill=(214, 174, 122), outline=INK, width=5*S)
        d.ellipse([76*S, 40*S, 134*S, 58*S], outline=(156, 108, 62), width=3*S)
    return make_sprite(w, h, draw)


def build_water_pool_sprite():
    w, h = 440, 125
    def draw(d, W2, H2, S):
        d.rounded_rectangle([8 * S, 8 * S, W2 - 8 * S, H2 - 8 * S], radius=24 * S,
                            fill=(54, 165, 245), outline=INK, width=5 * S)
        for wx, wy in [(65, 34), (205, 42), (330, 30), (130, 74), (275, 76)]:
            d.line([(wx * S, wy * S), ((wx + 36) * S, wy * S)], fill=(210, 240, 255), width=5 * S)
    return make_sprite(w, h, draw)


def build_house_sprite():
    w, h = 190, 190
    def draw(d, W2, H2, S):
        d.rectangle([32 * S, 84 * S, W2 - 32 * S, H2 - 14 * S], fill=(246, 211, 101), outline=INK, width=5 * S)
        d.polygon([(18 * S, 88 * S), (W2 // 2, 22 * S), (W2 - 18 * S, 88 * S)], fill=(231, 76, 60), outline=INK, width=5 * S)
        d.rectangle([W2 // 2 - 18 * S, H2 - 64 * S, W2 // 2 + 18 * S, H2 - 14 * S], fill=(127, 79, 36), outline=INK, width=4 * S)
        d.rectangle([46 * S, 104 * S, 74 * S, 132 * S], fill=(173, 216, 230), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_brain_sprite():
    w, h = 230, 195
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        puffs = [(-44, 0, 44), (-16, -28, 46), (26, -24, 44), (48, 4, 40), (12, 24, 38), (-22, 24, 38)]
        for dx, dy, r in puffs:
            d.ellipse([cx + (dx - r - 5) * S, cy + (dy - r - 5) * S, cx + (dx + r + 5) * S, cy + (dy + r + 5) * S], fill=INK)
        for dx, dy, r in puffs:
            d.ellipse([cx + (dx - r) * S, cy + (dy - r) * S, cx + (dx + r) * S, cy + (dy + r) * S], fill=(255, 143, 171))
        d.arc([cx - 48 * S, cy - 26 * S, cx + 8 * S, cy + 20 * S], 20, 190, fill=(210, 82, 118), width=4 * S)
        d.arc([cx - 6 * S, cy - 16 * S, cx + 48 * S, cy + 28 * S], 170, 340, fill=(210, 82, 118), width=4 * S)
    return make_sprite(w, h, draw)


def build_heart_sprite():
    w, h = 210, 195
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([cx - 76 * S, cy - 68 * S, cx + 8 * S, cy + 16 * S], fill=INK)
        d.ellipse([cx - 8 * S, cy - 68 * S, cx + 76 * S, cy + 16 * S], fill=INK)
        d.polygon([(cx - 74 * S, cy - 10 * S), (cx + 74 * S, cy - 10 * S), (cx, cy + 78 * S)], fill=INK)
        d.ellipse([cx - 70 * S, cy - 62 * S, cx + 4 * S, cy + 12 * S], fill=(230, 57, 70))
        d.ellipse([cx - 4 * S, cy - 62 * S, cx + 70 * S, cy + 12 * S], fill=(230, 57, 70))
        d.polygon([(cx - 66 * S, cy - 10 * S), (cx + 66 * S, cy - 10 * S), (cx, cy + 70 * S)], fill=(230, 57, 70))
        d.ellipse([cx - 48 * S, cy - 44 * S, cx - 26 * S, cy - 22 * S], fill=(255, 180, 185))
    return make_sprite(w, h, draw)


def build_lungs_sprite():
    w, h = 230, 210
    def draw(d, W2, H2, S):
        cx = W2 // 2
        d.rectangle([cx - 12 * S, 18 * S, cx + 12 * S, 92 * S], fill=(255, 160, 180), outline=INK, width=5 * S)
        d.rounded_rectangle([cx - 96 * S, 52 * S, cx - 18 * S, 182 * S], radius=36 * S, fill=(255, 117, 143), outline=INK, width=5 * S)
        d.rounded_rectangle([cx + 18 * S, 52 * S, cx + 96 * S, 182 * S], radius=36 * S, fill=(255, 117, 143), outline=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_eye_sprite():
    w, h = 230, 150
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([16 * S, 18 * S, W2 - 16 * S, H2 - 18 * S], fill=WHITE, outline=INK, width=6 * S)
        d.ellipse([cx - 38 * S, cy - 38 * S, cx + 38 * S, cy + 38 * S], fill=(64, 156, 255), outline=INK, width=4 * S)
        d.ellipse([cx - 18 * S, cy - 18 * S, cx + 18 * S, cy + 18 * S], fill=INK)
        d.ellipse([cx - 8 * S, cy - 14 * S, cx + 4 * S, cy - 2 * S], fill=WHITE)
    return make_sprite(w, h, draw)


def build_clock_sprite():
    w, h = 190, 190
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([14 * S, 14 * S, W2 - 14 * S, H2 - 14 * S], fill=WHITE, outline=INK, width=6 * S)
        d.ellipse([cx - 8 * S, cy - 8 * S, cx + 8 * S, cy + 8 * S], fill=INK)
        d.line([(cx, cy), (cx, cy - 50 * S)], fill=INK, width=7 * S)
        d.line([(cx, cy), (cx + 38 * S, cy + 16 * S)], fill=RED, width=6 * S)
    return make_sprite(w, h, draw)


def build_coffee_sprite():
    w, h = 170, 190
    def draw(d, W2, H2, S):
        d.arc([108 * S, 68 * S, 152 * S, 128 * S], -90, 90, fill=INK, width=14 * S)
        d.arc([110 * S, 72 * S, 146 * S, 124 * S], -90, 90, fill=WHITE, width=7 * S)
        d.rounded_rectangle([28 * S, 54 * S, 122 * S, 166 * S], radius=22 * S, fill=WHITE, outline=INK, width=5 * S)
        d.ellipse([34 * S, 46 * S, 116 * S, 70 * S], fill=(111, 78, 55), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_bacteria_sprite():
    w, h = 170, 170
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        for k in range(8):
            ang = math.radians(k * 45)
            d.line([(cx, cy), (cx + math.cos(ang) * 70 * S, cy + math.sin(ang) * 70 * S)], fill=INK, width=10 * S)
        d.ellipse([cx - 46 * S, cy - 46 * S, cx + 46 * S, cy + 46 * S], fill=(163, 230, 53), outline=INK, width=5 * S)
        d.ellipse([cx - 22 * S, cy - 16 * S, cx - 6 * S, cy], fill=INK)
        d.ellipse([cx + 6 * S, cy - 16 * S, cx + 22 * S, cy], fill=INK)
    return make_sprite(w, h, draw)


def build_black_hole_sprite():
    w, h = 260, 260
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([14 * S, 14 * S, W2 - 14 * S, H2 - 14 * S], fill=(255, 140, 26), outline=INK, width=5 * S)
        d.ellipse([38 * S, 38 * S, W2 - 38 * S, H2 - 38 * S], fill=(255, 200, 60))
        d.ellipse([64 * S, 64 * S, W2 - 64 * S, H2 - 64 * S], fill=(10, 12, 18), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_loop_arrow_sprite():
    w, h = 440, 440
    def draw(d, W2, H2, S):
        cx, cy, r = W2 // 2, H2 // 2, 178 * S
        for start, end in [(-72, 72), (108, 252)]:
            d.arc([cx - r, cy - r, cx + r, cy + r], start, end, fill=INK, width=26 * S)
            d.arc([cx - r, cy - r, cx + r, cy + r], start + 2, end - 2, fill=WHITE, width=14 * S)
            ang = math.radians(end)
            tx, ty = cx + math.cos(ang) * r, cy + math.sin(ang) * r
            tang = ang + math.pi / 2
            p1 = (tx + math.cos(tang) * 24 * S, ty + math.sin(tang) * 24 * S)
            p2 = (tx - math.cos(ang) * 24 * S - math.cos(tang) * 14 * S, ty - math.sin(ang) * 24 * S - math.sin(tang) * 14 * S)
            p3 = (tx + math.cos(ang) * 24 * S - math.cos(tang) * 14 * S, ty + math.sin(ang) * 24 * S - math.sin(tang) * 14 * S)
            d.polygon([p1, p2, p3], fill=WHITE, outline=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_tsunami_wave_sprite():
    w, h = 440, 360
    def draw(d, W2, H2, S):
        pts = [
            (20 * S, H2 - 20 * S), (20 * S, 180 * S),
            (95 * S, 70 * S), (255 * S, 36 * S),
            (375 * S, 85 * S), (325 * S, 165 * S),
            (235 * S, 130 * S), (225 * S, 215 * S),
            (395 * S, H2 - 20 * S),
        ]
        d.polygon(pts, fill=(54, 165, 245), outline=INK, width=6 * S)
        for fx, fy, fr in [(335, 92, 34), (370, 118, 28), (285, 62, 26)]:
            d.ellipse([(fx - fr) * S, (fy - fr) * S, (fx + fr) * S, (fy + fr) * S], fill=WHITE, outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_magnet_sprite():
    w, h = 210, 210
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.arc([cx - 66 * S, cy - 60 * S, cx + 66 * S, cy + 72 * S], 0, 180, fill=INK, width=42 * S)
        d.arc([cx - 66 * S, cy - 60 * S, cx + 66 * S, cy + 72 * S], 0, 180, fill=RED, width=30 * S)
        d.rectangle([cx - 86 * S, cy - 42 * S, cx - 46 * S, cy + 8 * S], fill=WHITE, outline=INK, width=5 * S)
        d.rectangle([cx + 46 * S, cy - 42 * S, cx + 86 * S, cy + 8 * S], fill=WHITE, outline=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_rocket_sprite():
    w, h = 200, 280
    def draw(d, W2, H2, S):
        cx = W2 // 2
        d.polygon([(cx - 22 * S, 200 * S), (cx + 22 * S, 200 * S), (cx, 258 * S)], fill=YELLOW, outline=INK, width=4 * S)
        d.polygon([(cx - 38 * S, 155 * S), (cx - 72 * S, 205 * S), (cx - 32 * S, 196 * S)], fill=RED, outline=INK, width=5 * S)
        d.polygon([(cx + 38 * S, 155 * S), (cx + 72 * S, 205 * S), (cx + 32 * S, 196 * S)], fill=RED, outline=INK, width=5 * S)
        d.ellipse([cx - 42 * S, 36 * S, cx + 42 * S, 215 * S], fill=WHITE, outline=INK, width=5 * S)
        d.chord([cx - 40 * S, 36 * S, cx + 40 * S, 108 * S], 180, 360, fill=RED, outline=INK, width=5 * S)
        d.ellipse([cx - 20 * S, 96 * S, cx + 20 * S, 136 * S], fill=(96, 195, 255), outline=INK, width=5 * S)
    return make_sprite(w, h, draw)


def build_volcano_sprite():
    w, h = 380, 280
    def draw(d, W2, H2, S):
        base_y = H2 - 16 * S
        d.polygon([(W2 // 2 - 48 * S, 58 * S), (W2 // 2 + 48 * S, 58 * S), (W2 - 22 * S, base_y), (22 * S, base_y)],
                  fill=(121, 85, 72), outline=INK, width=6 * S)
        d.polygon([(W2 // 2 - 36 * S, 58 * S), (W2 // 2 + 36 * S, 58 * S), (W2 // 2 + 18 * S, 155 * S), (W2 // 2 - 12 * S, 125 * S)],
                  fill=(255, 112, 32), outline=INK, width=4 * S)
        for lx, ly, lr in [(W2 // 2 - 24, 34, 14), (W2 // 2 + 18, 28, 12), (W2 // 2, 18, 16)]:
            d.ellipse([(lx - lr) * S, (ly - lr) * S, (lx + lr) * S, (ly + lr) * S], fill=YELLOW, outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_fire_sprite():
    w, h = 190, 230
    def draw(d, W2, H2, S):
        cx = W2 // 2
        d.polygon([(cx, 18 * S), (cx + 68 * S, 140 * S), (cx + 42 * S, 206 * S), (cx - 42 * S, 206 * S), (cx - 68 * S, 140 * S)],
                  fill=(255, 109, 32), outline=INK, width=6 * S)
        d.polygon([(cx, 72 * S), (cx + 36 * S, 154 * S), (cx + 18 * S, 200 * S), (cx - 18 * S, 200 * S), (cx - 36 * S, 154 * S)],
                  fill=YELLOW, outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_ice_sprite():
    w, h = 210, 210
    def draw(d, W2, H2, S):
        d.rounded_rectangle([26 * S, 26 * S, W2 - 26 * S, H2 - 26 * S], radius=24 * S, fill=(144, 224, 239), outline=INK, width=6 * S)
        d.line([(54 * S, 58 * S), (96 * S, 58 * S)], fill=WHITE, width=8 * S)
        d.line([(54 * S, 58 * S), (54 * S, 96 * S)], fill=WHITE, width=8 * S)
    return make_sprite(w, h, draw)


def build_shield_sprite():
    w, h = 220, 240
    def draw(d, W2, H2, S):
        cx = W2 // 2
        pts = [(cx, 20 * S), (W2 - 24 * S, 52 * S), (W2 - 36 * S, 155 * S), (cx, 218 * S), (36 * S, 155 * S), (24 * S, 52 * S)]
        d.polygon(pts, fill=(56, 165, 245), outline=INK, width=6 * S)
        pts2 = [(cx, 44 * S), (W2 - 44 * S, 68 * S), (W2 - 52 * S, 146 * S), (cx, 192 * S), (52 * S, 146 * S), (44 * S, 68 * S)]
        d.polygon(pts2, fill=(144, 224, 239), outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_lightning_sprite():
    w, h = 160, 240
    def draw(d, W2, H2, S):
        pts = [(94 * S, 16 * S), (34 * S, 128 * S), (78 * S, 128 * S), (56 * S, 224 * S), (128 * S, 102 * S), (84 * S, 102 * S)]
        d.polygon(pts, fill=YELLOW, outline=INK, width=6 * S)
    return make_sprite(w, h, draw)


def build_atom_sprite():
    w, h = 260, 260
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([cx - 98 * S, cy - 42 * S, cx + 98 * S, cy + 42 * S], outline=INK, width=16 * S)
        d.ellipse([cx - 98 * S, cy - 42 * S, cx + 98 * S, cy + 42 * S], outline=(144, 224, 239), width=8 * S)
        d.ellipse([cx - 42 * S, cy - 98 * S, cx + 42 * S, cy + 98 * S], outline=INK, width=16 * S)
        d.ellipse([cx - 42 * S, cy - 98 * S, cx + 42 * S, cy + 98 * S], outline=(144, 224, 239), width=8 * S)
        d.ellipse([cx - 26 * S, cy - 26 * S, cx + 26 * S, cy + 26 * S], fill=(56, 165, 245), outline=INK, width=5 * S)
        for ex, ey in [(cx + 94, cy), (cx, cy - 94)]:
            d.ellipse([(ex - 13) * S, (ey - 13) * S, (ex + 13) * S, (ey + 13) * S], fill=YELLOW, outline=INK, width=4 * S)
    return make_sprite(w, h, draw)


def build_arrow_sprite(direction="right"):
    w, h = 150, 110
    def draw(d, W2, H2, S):
        pts = [
            (18 * S, 36 * S), (82 * S, 36 * S), (82 * S, 16 * S),
            (134 * S, 55 * S), (82 * S, 94 * S), (82 * S, 74 * S), (18 * S, 74 * S)
        ]
        d.polygon(pts, fill=WHITE, outline=INK, width=5 * S)
    sp = make_sprite(w, h, draw)
    rot_map = {"right": 0, "down": 90, "left": 180, "up": 270}
    ang = rot_map.get(direction, 0)
    return sp.rotate(-ang, expand=True) if ang else sp


SPRITE_CACHE = {
    "sun_rays": build_sun_rays(),
    "sun_face_happy": build_sun_face("happy"),
    "sun_face_angry": build_sun_face("angry"),
    "earth_happy": build_earth_sprite("happy"),
    "earth_shocked": build_earth_sprite("shocked"),
    "earth_worried": build_earth_sprite("worried"),
    "earth_shiver": build_earth_sprite("shiver"),
    "earth_dizzy": build_earth_sprite("dizzy"),
    "dark_earth": build_earth_sprite("worried", dark=True),
    "cloud_happy": build_cloud_sprite("happy"),
    "cloud_storm": build_cloud_sprite("storm"),
    "moon": build_moon_sprite(ghost=False),
    "moon_ghost": build_moon_sprite(ghost=True),
    "mars": build_mars_sprite(),
    "jupiter_sun": build_jupiter_sun_sprite(),
    "asteroid": build_asteroid_sprite(),
    "bee": build_bee_sprite(),
    "flower": build_flower_sprite(),
    "ant": build_ant_sprite(),
    "dinosaur": build_dinosaur_sprite(),
    "phone": build_phone_sprite(),
    "wifi_off": build_wifi_off_sprite(),
    "network_web": build_network_web_sprite(),
    "robot": build_robot_sprite(),
    "money_bill": build_money_bill_sprite(),
    "hospital": build_hospital_sprite(),
    "city_buildings": build_city_buildings_sprite(),
    "sugar_cube": build_sugar_cube_sprite(),
    "bed": build_bed_sprite(),
    "teleporter": build_teleporter_sprite(),
    "leaf_sunlight": build_leaf_sunlight_sprite(),
    "speech_bubble": build_speech_bubble_sprite(),
    "trees": build_trees_sprite(),
    "stump": build_stump_sprite(),
    "water_pool": build_water_pool_sprite(),
    "tsunami_wave": build_tsunami_wave_sprite(),
    "house": build_house_sprite(),
    "brain": build_brain_sprite(),
    "heart": build_heart_sprite(),
    "lungs": build_lungs_sprite(),
    "eye": build_eye_sprite(),
    "clock": build_clock_sprite(),
    "coffee": build_coffee_sprite(),
    "bacteria": build_bacteria_sprite(),
    "black_hole": build_black_hole_sprite(),
    "magnet": build_magnet_sprite(),
    "rocket": build_rocket_sprite(),
    "volcano": build_volcano_sprite(),
    "fire": build_fire_sprite(),
    "ice": build_ice_sprite(),
    "shield": build_shield_sprite(),
    "lightning": build_lightning_sprite(),
    "atom": build_atom_sprite(),
    "loop_arrow": build_loop_arrow_sprite(),
    "arrow_right": build_arrow_sprite("right"),
    "arrow_left": build_arrow_sprite("left"),
    "arrow_up": build_arrow_sprite("up"),
    "arrow_down": build_arrow_sprite("down"),
}

PROP_ALIASES = {
    "city": "city_buildings",
    "wifi": "wifi_off",
    "network": "network_web",
    "jupiter": "jupiter_sun",
    "money": "money_bill",
    "sugar": "sugar_cube",
    "leaf": "leaf_sunlight",
    "globe_flags": "earth_happy",
    "globe_dark": "dark_earth",
    "dark_moon": "moon_ghost",
}


def get_pos(slot):
    if IS_VERT:
        table = {
            "top_left":   (int(W * 0.23), int(H * 0.335)),
            "top_mid":    (int(W * 0.50), int(H * 0.335)),
            "top_right":  (int(W * 0.77), int(H * 0.335)),
            "upper_mid":  (int(W * 0.50), int(H * 0.395)),
            "left":       (int(W * 0.27), int(H * 0.49)),
            "center":     (int(W * 0.50), int(H * 0.47)),
            "right":      (int(W * 0.75), int(H * 0.49)),
            "bottom":     (int(W * 0.50), int(H * 0.62)),
        }
    else:
        table = {
            "top_left":   (int(W * 0.20), int(H * 0.29)),
            "top_mid":    (int(W * 0.50), int(H * 0.29)),
            "top_right":  (int(W * 0.80), int(H * 0.29)),
            "upper_mid":  (int(W * 0.50), int(H * 0.35)),
            "left":       (int(W * 0.24), int(H * 0.50)),
            "center":     (int(W * 0.50), int(H * 0.48)),
            "right":      (int(W * 0.76), int(H * 0.50)),
            "bottom":     (int(W * 0.50), int(H * 0.66)),
        }
    return table.get(slot, table["center"])


def get_pill_pos(slot):
    if IS_VERT:
        table = {
            "top_left":  (int(W * 0.27), int(H * 0.150)),
            "top_right": (int(W * 0.73), int(H * 0.150)),
            "upper_mid": (int(W * 0.50), int(H * 0.220)),
        }
    else:
        table = {
            "top_left":  (int(W * 0.20), int(H * 0.145)),
            "top_right": (int(W * 0.80), int(H * 0.145)),
            "upper_mid": (int(W * 0.50), int(H * 0.205)),
        }
    return table.get(slot, table["top_left"])


# ================================================================
# CINEMATIC FINISH & SCENE EFFECTS (NO DOT CLUTTER)
# ================================================================
def build_vignette_overlay(w, h, strength=0.22):
    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    r2 = xx * xx + yy * yy
    dark = np.clip(strength * np.clip(r2 - 0.35, 0.0, 1.6), 0.0, 0.26)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 3] = np.clip(dark * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


VIGNETTE_OVERLAY = build_vignette_overlay(W, H, strength=0.20)
_GRAIN_RNG = np.random.default_rng(42)
GRAIN_TILES = [_GRAIN_RNG.integers(-4, 5, size=(H, W, 1), dtype=np.int16) for _ in range(6)]
BASE_GRID_X, BASE_GRID_Y = (
    np.meshgrid(
        np.arange(W, dtype=np.float32) - (W * 0.5),
        np.arange(H, dtype=np.float32) - (H * 0.5),
    )
    if HAVE_CV2 else (None, None)
)

MESH_NX, MESH_NY = 16, 28
_m_xs = np.linspace(0, W, MESH_NX + 1)
_m_ys = np.linspace(0, H, MESH_NY + 1)
MESH_GX, MESH_GY = np.meshgrid(_m_xs - (W * 0.5), _m_ys - (H * 0.5))
MESH_DESTS = [
    (int(_m_xs[i]), int(_m_ys[j]), int(_m_xs[i + 1]), int(_m_ys[j + 1]))
    for j in range(MESH_NY)
    for i in range(MESH_NX)
]
_MASTER_PIL_CACHE = {}


def apply_cinematic_finish(rgb, frame_idx):
    # Subtle 35mm-style luminance grain via lightweight int16 clamped math
    buf = rgb.astype(np.int16)
    buf += GRAIN_TILES[frame_idx % len(GRAIN_TILES)]
    np.clip(buf, 0, 255, out=buf)
    return buf.astype(np.uint8)


def draw_particles(frame, draw, kind, local_t, sfx, cx=None, cy=None):
    # Intentionally removes all repetitive circular yellow/white dot clouds.
    # Preserves crisp shockwave & impact flash strictly for genuine "boom" beats.
    if sfx == "boom" and 0.0 <= local_t <= 0.45:
        rf = local_t / 0.45
        rx = W // 2 if cx is None else cx
        ry = int(H * 0.48) if cy is None else cy
        rad = int(48 + rf * 360)
        alpha = int(190 * (1.0 - rf))
        d_ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(d_ring)
        if local_t <= 0.12:
            flash_a = int(105 * (1.0 - local_t / 0.12))
            dr.rectangle([0, 0, W, H], fill=(255, 250, 230, flash_a))
        dr.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], outline=(255, 224, 72, alpha), width=11)
        frame.alpha_composite(d_ring)


# ================================================================
# KARAOKE CAPTIONS (3-4 crisp words, bold yellow highlight)
# ================================================================
chunks, cur, cur_len = [], [], 0
for w in words:
    wl = len(w["word"])
    if cur and (len(cur) >= 4 or cur_len + wl + 1 > 25):
        chunks.append(cur)
        cur = [w]
        cur_len = wl
    else:
        cur.append(w)
        cur_len += wl + (1 if len(cur) > 1 else 0)
if cur:
    chunks.append(cur)


def draw_captions(frame, t):
    active_chunk, active_idx = None, -1
    for ch in chunks:
        if ch[0]["start"] - 0.05 <= t <= ch[-1]["end"] + 0.10:
            active_chunk = ch
            for k, wd in enumerate(ch):
                if wd["start"] - 0.02 <= t <= wd["end"] + 0.06:
                    active_idx = k
                    break
            break
    if not active_chunk:
        return

    d = ImageDraw.Draw(frame)
    items = [(wd["word"].upper(), k == active_idx) for k, wd in enumerate(active_chunk)]
    space_w = int(d.textlength(" ", font=FONT_CAP))
    widths = [int(d.textlength(txt, font=FONT_CAP)) for txt, _ in items]
    total_w = sum(widths) + space_w * max(0, len(items) - 1)
    y = int(H * (0.76 if IS_VERT else 0.85))

    if total_w <= W - 96:
        x = (W - total_w) // 2
        for (txt, is_active), tw in zip(items, widths):
            col = YELLOW if is_active else WHITE
            d.text((x + 4, y + 5), txt, font=FONT_CAP, fill=(0, 0, 0, 210), stroke_width=10, stroke_fill=(0, 0, 0, 210))
            d.text((x, y), txt, font=FONT_CAP, fill=col, stroke_width=10, stroke_fill=INK)
            x += tw + space_w
    else:
        mid = max(1, len(items) // 2)
        for row_idx, row in enumerate([items[:mid], items[mid:]]):
            rw = [int(d.textlength(t, font=FONT_CAP)) for t, _ in row]
            rtot = sum(rw) + space_w * max(0, len(row) - 1)
            x = (W - rtot) // 2
            ry = y + row_idx * int(FONT_CAP.size * 1.12)
            for (txt, is_active), tw in zip(row, rw):
                col = YELLOW if is_active else WHITE
                d.text((x + 4, ry + 5), txt, font=FONT_CAP, fill=(0, 0, 0, 210), stroke_width=10, stroke_fill=(0, 0, 0, 210))
                d.text((x, ry), txt, font=FONT_CAP, fill=col, stroke_width=10, stroke_fill=INK)
                x += tw + space_w


# ================================================================
# STARBURST & 4-SECOND HERO THUMBNAIL RENDERER
# ================================================================
def build_sunburst_overlay():
    w, h = W // 2, H // 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = w // 2, int(h * 0.52)
    for k in range(16):
        a0 = math.radians(k * 22.5)
        a1 = a0 + math.radians(9.5)
        rr = max(w, h)
        pts = [(cx, cy), (cx + math.cos(a0) * rr, cy + math.sin(a0) * rr), (cx + math.cos(a1) * rr, cy + math.sin(a1) * rr)]
        d.polygon(pts, fill=(255, 255, 255, 24))
    return img


SUNBURST = build_sunburst_overlay()


def derive_thumb_headline(sc_data):
    th = sc_data.get("thumb_headline")
    if isinstance(th, str):
        th = [p.strip() for p in th.replace("|", "\n").splitlines() if p.strip()]
    if isinstance(th, list) and len(th) >= 2:
        clean = [str(x).upper().strip() for x in th[:3] if str(x).strip()]
        if len(clean) >= 2 and sum(len(x) for x in clean) >= 5:
            return clean
    words_t = [w.strip("?!.,") for w in sc_data.get("topic", sc_data.get("title", "WHAT IF")).split()]
    if len(words_t) >= 5:
        mid = max(2, len(words_t) // 2)
        return [" ".join(words_t[:2]).upper(), " ".join(words_t[2:mid+1]).upper(), (" ".join(words_t[mid+1:]) + "?").upper()]
    return ["WHAT IF...", (words_t[-1] if words_t else "THIS").upper(), "HAPPENED?"]


THUMB_LINES = derive_thumb_headline(script_data)


def render_animated_prop(frame, p, local_t, t, gy, bg_name, speech_amp, hero_scale=1.0, thumb_hook=False):
    et = p.get("enter_time", 0.0)
    if t < et:
        return
    pop = ease_out_back((t - et) / 0.22) * hero_scale
    cx, cy = get_pos(p.get("pos", "center"))
    if thumb_hook and p.get("pos", "center") in ("top_left", "top_mid", "top_right", "upper_mid"):
        cy += int(H * (0.075 if IS_VERT else 0.06))
    raw_type = p["type"]
    ptype = PROP_ALIASES.get(raw_type, raw_type)
    mood = p.get("mood", "happy")
    mot = p.get("motion", "bob")
    extra = p.get("extra", "") or ""
    d = ImageDraw.Draw(frame)

    dx, dy, ang, mul = 0.0, 0.0, 0.0, 1.0
    if mot in ("bob", "sway"):
        dy = math.sin(local_t * 3.8) * 10
        if mot == "sway":
            ang = math.sin(local_t * 2.4) * 6.0
    elif mot == "float":
        dy = math.sin(local_t * 2.5) * 16
    elif mot in ("shake", "panic"):
        dx = math.sin(local_t * 36.0) * 11
        dy = math.cos(local_t * 31.0) * 6
    elif mot == "rotate":
        ang = (math.sin(local_t * 3.0) * 8.0) if ptype in ("sun", "earth", "cloud", "dark_earth") else ((local_t * 34.0) % 360)
    elif mot == "pulse":
        freq = 7.5 if extra == "fast" else 4.2
        mul = 1.0 + 0.09 * math.sin(local_t * freq)
    elif mot in ("fly_right", "walk_right"):
        frac = clamp01((t - et) / 2.6)
        dx = (-90 + frac * 220) if mot == "walk_right" else (frac * 170)
        ang = 12.0 if mot == "fly_right" else 0.0
    elif mot == "walk_left":
        frac = clamp01((t - et) / 2.6)
        dx = 90 - frac * 220
    elif mot == "tilt":
        ang = 14.0 * math.sin(local_t * 3.0)
    elif mot == "stretch":
        mul = 1.0 + 0.12 * math.sin(local_t * 3.2)

    if ptype == "mascot":
        blink = ((local_t % 3.2) > 3.05)
        mouth_bin = min(3, int(speech_amp * 3.8)) if speech_amp > 0.08 else 0
        stride_bin = int((local_t * 10) % 12)
        arm_mode = "run" if mot in ("walk_right", "walk_left", "fly_right", "run") else ("panic" if mood in ("shocked", "dizzy") else "wave")
        sp = get_mascot_sprite(mood, blink, mouth_bin, stride_bin, arm_mode)
        sc_mascot = 0.58 if mood == "tiny" else 1.0
        base_y = (gy - int(sp.height * sc_mascot * hero_scale) // 2 + 18) if (
            p.get("pos", "center") in ("left", "center", "right")
            and bg_name not in ("space_void", "body_interior", "tech_grid")
            and mot != "fly_right"
        ) else cy
        paste_centered(frame, sp, cx + dx, base_y + dy, scale=pop * mul * sc_mascot, angle=ang)
        if mood == "sleeping":
            z_off = (local_t * 28) % 44
            d.text((cx + 55, base_y - 140 - z_off), "Z", font=FONT_PILL, fill=WHITE, stroke_width=5, stroke_fill=INK)
        elif mood in ("shocked", "worried") and int(local_t * 6) % 2 == 0:
            # Tiny comic sweat bead
            d.ellipse([cx + 56, base_y - 145, cx + 68, base_y - 128], fill=CYAN, outline=INK, width=3)
    elif ptype == "sun":
        paste_centered(frame, SPRITE_CACHE["sun_rays"], cx + dx, cy + dy, scale=pop * mul, angle=(local_t * 20.0) % 360)
        face_key = "sun_face_angry" if mood == "angry" else "sun_face_happy"
        paste_centered(frame, SPRITE_CACHE[face_key], cx + dx, cy + dy, scale=pop * mul, angle=math.sin(local_t * 3.0) * 5.0)
    elif ptype == "heart":
        beat = 1.0 + 0.16 * max(0.0, math.sin(local_t * (8.0 if extra == "fast" else 4.5))) ** 3
        paste_centered(frame, SPRITE_CACHE["heart"], cx + dx, cy + dy, scale=pop * beat * 1.45, angle=ang)
    elif ptype == "wavy_rise":
        for wx in [-120, -40, 40, 120]:
            rise = (local_t * 60) % 120
            pts = []
            for k in range(10):
                yy = cy + 80 - k * 18 - rise * 0.5
                xx = cx + wx + math.sin(k * 0.8 + local_t * 5) * 10
                pts.append((xx, yy))
            d.line(pts, fill=WHITE, width=7, joint="curve")
    elif ptype == "mountain":
        sp = build_mountain_sprite(extra)
        paste_centered(frame, sp, cx, gy - sp.height // 2 + 12, scale=pop)
    elif ptype == "volcano":
        sp = SPRITE_CACHE["volcano"]
        paste_centered(frame, sp, cx + dx, gy - sp.height // 2 + 12, scale=pop * mul)
    elif ptype == "tsunami_wave":
        sp = SPRITE_CACHE["tsunami_wave"]
        surge = math.sin(local_t * 2.5) * 18
        paste_centered(frame, sp, cx + surge, gy - sp.height // 2 + 12, scale=pop * mul)
    elif ptype in ("trees", "house", "hospital", "city_buildings", "stump", "bed"):
        sp = SPRITE_CACHE[ptype]
        base_y = (gy - sp.height // 2 + 12) if bg_name not in ("space_void", "body_interior", "tech_grid") else cy
        paste_centered(frame, sp, cx + dx, base_y + dy, scale=pop * mul, angle=ang * 0.5)
    elif ptype == "water_pool":
        sp = SPRITE_CACHE["water_pool"]
        paste_centered(frame, sp, cx + dx, gy + 70 + dy * 0.3, scale=pop)
    elif ptype == "loop_arrow":
        paste_centered(frame, SPRITE_CACHE["loop_arrow"], cx, cy, scale=pop, angle=(local_t * 24) % 360)
        if extra:
            paste_centered(frame, build_pill_sprite(extra.upper(), "white", FONT_METER_LBL), cx, cy, scale=pop)
    elif ptype == "arrow_flow":
        sp = SPRITE_CACHE.get(f"arrow_{extra}", SPRITE_CACHE["arrow_right"])
        step = math.sin(local_t * 5.0) * 14
        ox = step if extra in ("right", "left", "") else 0
        oy = step if extra in ("up", "down") else 0
        paste_centered(frame, sp, cx + ox, cy + oy, scale=pop)
    elif ptype == "earth":
        sp = SPRITE_CACHE.get(f"earth_{mood}", SPRITE_CACHE["earth_happy"])
        paste_centered(frame, sp, cx + dx, cy + dy, scale=pop * mul, angle=ang)
    elif ptype == "cloud":
        sp = SPRITE_CACHE.get(f"cloud_{mood}", SPRITE_CACHE["cloud_happy"])
        paste_centered(frame, sp, cx + dx, cy + dy, scale=pop * mul, angle=ang)
        if extra in ("rain", "snow"):
            for dk in range(6):
                rx = cx - 75 + dk * 30
                ry = cy + 80 + ((local_t * 190 + dk * 47) % 160)
                if extra == "rain":
                    d.ellipse([rx - 5, ry - 9, rx + 5, ry + 9], fill=(56, 165, 245), outline=INK, width=2)
                else:
                    d.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], fill=WHITE, outline=INK, width=2)
    else:
        sp = SPRITE_CACHE.get(ptype)
        if sp is not None:
            hero_boost = 1.42 if p.get("pos") == "center" else 1.22
            paste_centered(frame, sp, cx + dx, cy + dy, scale=pop * mul * hero_boost, angle=ang)


# ================================================================
# RENDER VIDEO STREAMING STRAIGHT TO FFMPEG
# ================================================================
raw_video_path = f"{WORK_DIR}/toon_video.mp4"
ff_proc = subprocess.Popen([
    "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
    "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
    raw_video_path,
], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

KEYFRAMES_DIR = script_data.get("keyframes_dir") or f"{WORK_DIR}/keyframes"
MASTER_W, MASTER_H = int(round(W * 1.30)), int(round(H * 1.30))
TOP_HEADER_SCRIM = make_gradient_bar(W, int(H * 0.22), 185, 0)
FONT_HOOK_HDR = load_font(72 if IS_VERT else 60)


def derive_top_question_lines(sc_data, thumb_lines):
    # Clean 2-line question header for Beats 0-1 (Iftales/Shorts active hook style)
    if len(thumb_lines) >= 3:
        line1 = thumb_lines[0]
        line2 = f"{thumb_lines[1]} {thumb_lines[2]}".strip()
        if len(line1) < 12:
            line1 = f"{thumb_lines[0]} {thumb_lines[1]}".strip()
            line2 = thumb_lines[2]
        return [line1, line2]
    if len(thumb_lines) == 2:
        return list(thumb_lines[:2])
    q = str(sc_data.get("topic") or sc_data.get("title") or "WHAT IF...?").strip().upper()
    if not q.endswith("?"):
        q += "?"
    pts = q.split()
    mid = max(1, len(pts) // 2)
    return [" ".join(pts[:mid]), " ".join(pts[mid:])]


TOP_Q_LINES = derive_top_question_lines(script_data, THUMB_LINES)


def find_keyframe_path(key):
    if not os.path.isdir(KEYFRAMES_DIR):
        return None
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = os.path.join(KEYFRAMES_DIR, f"{key}.{ext}")
        if os.path.exists(p):
            return p
    return None


def find_depth_path(key):
    if not os.path.isdir(KEYFRAMES_DIR):
        return None
    for suffix in ("_depth.png", "_depth.jpg"):
        p = os.path.join(KEYFRAMES_DIR, f"{key}{suffix}")
        if os.path.exists(p):
            return p
    return None


def load_master_keyframe_rgb(path):
    im = Image.open(path).convert("RGB").resize((MASTER_W, MASTER_H), Image.Resampling.LANCZOS)
    im = ImageEnhance.Sharpness(im).enhance(1.16)
    im = ImageEnhance.Color(im).enhance(1.06)
    return np.asarray(im, dtype=np.uint8)


def _pil_mesh_warp(master_rgb, depth_master, eff_scale, cos_r, sin_r, cx_m, cy_m, par_x, par_y):
    key = id(master_rgb)
    pil_im = _MASTER_PIL_CACHE.get(key)
    if pil_im is None:
        pil_im = Image.fromarray(master_rgb, "RGB")
        _MASTER_PIL_CACHE[key] = pil_im

    if depth_master is None or (abs(par_x) <= 0.2 and abs(par_y) <= 0.2):
        a = cos_r * eff_scale
        b = -sin_r * eff_scale
        c = cx_m - (W * 0.5 * cos_r - H * 0.5 * sin_r) * eff_scale
        d = sin_r * eff_scale
        e = cos_r * eff_scale
        f = cy_m - (W * 0.5 * sin_r + H * 0.5 * cos_r) * eff_scale
        warped = pil_im.transform((W, H), Image.Transform.AFFINE, (a, b, c, d, e, f), resample=Image.Resampling.BICUBIC)
        return np.asarray(warped, dtype=np.uint8)

    mx = cx_m + (MESH_GX * cos_r - MESH_GY * sin_r) * eff_scale
    my = cy_m + (MESH_GX * sin_r + MESH_GY * cos_r) * eff_scale
    if depth_master is not None and (abs(par_x) > 0.2 or abs(par_y) > 0.2):
        ix = np.clip(np.round(mx).astype(np.int32), 0, MASTER_W - 1)
        iy = np.clip(np.round(my).astype(np.int32), 0, MASTER_H - 1)
        d_samp = depth_master[iy, ix]
        px = max(-12.0, min(12.0, par_x)) * (MASTER_W / W)
        py = max(-9.0, min(9.0, par_y)) * (MASTER_H / H)
        mx = np.clip(mx - px * d_samp, 0.0, MASTER_W - 1.0)
        my = np.clip(my - py * d_samp, 0.0, MASTER_H - 1.0)

    mesh = []
    idx = 0
    for j in range(MESH_NY):
        for i in range(MESH_NX):
            quad = (
                float(mx[j, i]), float(my[j, i]),
                float(mx[j + 1, i]), float(my[j + 1, i]),
                float(mx[j + 1, i + 1]), float(my[j + 1, i + 1]),
                float(mx[j, i + 1]), float(my[j, i + 1]),
            )
            mesh.append((MESH_DESTS[idx], quad))
            idx += 1
    warped = pil_im.transform((W, H), Image.Transform.MESH, mesh, resample=Image.Resampling.BILINEAR)
    return np.asarray(warped, dtype=np.uint8)


def _resize_rgb(arr, w, h):
    if HAVE_CV2:
        return cv2.resize(arr, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.asarray(Image.fromarray(arr, "RGB").resize((w, h), Image.Resampling.BILINEAR), dtype=np.uint8)


def load_master_depth(path):
    if not path or not os.path.exists(path):
        return None
    if HAVE_CV2:
        d_img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if d_img is None:
            return None
        d_resized = cv2.resize(d_img, (MASTER_W, MASTER_H), interpolation=cv2.INTER_LINEAR)
        d_resized = cv2.GaussianBlur(d_resized, (25, 25), 0)
    else:
        try:
            d_pil = Image.open(path).convert("L").resize((MASTER_W, MASTER_H), Image.Resampling.BILINEAR)
            d_pil = d_pil.filter(ImageFilter.GaussianBlur(radius=10))
            d_resized = np.asarray(d_pil, dtype=np.uint8)
        except Exception:
            return None
    # Centered depth in [-0.5, +0.5]: foreground shifts opposite background for 2.5D parallax
    return (d_resized.astype(np.float32) / 255.0) - 0.5


def save_standalone_thumbnail(thumb_path):
    # Full un-cropped 100% hero framing + radial sunburst + compact top headline (keeps faces clear)
    hero_path = find_keyframe_path("hero") or find_keyframe_path("s00") or find_keyframe_path("scene_00")
    if hero_path:
        im = Image.open(hero_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        im = ImageEnhance.Sharpness(im).enhance(1.16)
        im = ImageEnhance.Color(im).enhance(1.06)
        frame = im.convert("RGBA")
    else:
        bg_im, g_y = build_backdrop(scenes[0]["bg"])
        frame = bg_im.copy()
        for p in scenes[0].get("props", []):
            render_animated_prop(frame, p, 0.3, 0.3, g_y, scenes[0]["bg"], 0.0, hero_scale=1.12, thumb_hook=True)
    paste_centered(frame, SUNBURST, W // 2, int(H * 0.50), scale=2.16, angle=6.0)
    frame.alpha_composite(TOP_SCRIM, (0, 0))
    frame.alpha_composite(BOT_SCRIM, (0, H - BOT_SCRIM.height))
    d = ImageDraw.Draw(frame)
    y_top = int(H * (0.068 if IS_VERT else 0.075))
    max_sz = (94 if len(THUMB_LINES) >= 3 else 104) if IS_VERT else 88
    f_base = load_font(max_sz, bold=False)
    gap = int(f_base.size * 0.96)
    for idx_l, ln in enumerate(THUMB_LINES):
        col = YELLOW if idx_l == 1 else WHITE
        f_use = f_base
        while d.textlength(ln, font=f_use) > W - 96 and f_use.size > 50:
            f_use = load_font(f_use.size - 6, bold=False)
        ly = y_top + idx_l * gap
        d.text((W // 2 + 6, ly + 8), ln, font=f_use, fill=(0, 0, 0), anchor="mm", stroke_width=13, stroke_fill=(0, 0, 0))
        d.text((W // 2, ly), ln, font=f_use, fill=col, anchor="mm", stroke_width=13, stroke_fill=INK)
    paste_centered(frame, LOGO_HERO, W // 2, int(H * (0.89 if IS_VERT else 0.88)))
    frame.convert("RGB").save(thumb_path, quality=96)


def draw_top_question_header(frame, global_t):
    frame.alpha_composite(TOP_HEADER_SCRIM, (0, 0))
    d = ImageDraw.Draw(frame)
    y_top = int(H * (0.068 if IS_VERT else 0.062))
    gap = int(FONT_HOOK_HDR.size * 1.10)
    for idx_l, ln in enumerate(TOP_Q_LINES[:2]):
        pop_l = ease_out_back((global_t - idx_l * 0.08) / 0.20)
        if pop_l <= 0.05:
            continue
        f_use = FONT_HOOK_HDR
        while d.textlength(ln, font=f_use) > W - 120 and f_use.size > 34:
            f_use = load_font(f_use.size - 4, bold=True)
        col = YELLOW if idx_l == 1 else WHITE
        ly = y_top + idx_l * gap
        d.text((W // 2 + 4, ly + 6), ln, font=f_use, fill=(0, 0, 0, 220), anchor="mm", stroke_width=10, stroke_fill=(0, 0, 0, 220))
        d.text((W // 2, ly), ln, font=f_use, fill=col, anchor="mm", stroke_width=10, stroke_fill=INK)


def draw_kinetic_speed_lines(draw, local_t):
    if local_t > 0.55:
        return
    alpha = int(125 * (1.0 - local_t / 0.55))
    cx, cy = W // 2, int(H * 0.46)
    for k in range(18):
        ang = (k * (2.0 * math.pi / 18)) + local_t * 0.6
        r_in = min(W, H) * (0.42 + 0.04 * (k % 3))
        r_out = max(W, H) * 0.85
        p0 = (cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in)
        p1 = (cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out)
        draw.line([p0, p1], fill=(255, 248, 210, alpha), width=3 + (k % 2) * 2)


def render_subpixel_camera_frame(
    master_rgb,
    depth_master,
    cam_mode,
    sub_frac,
    sub_t,
    emphasis_boost=0.0,
    tremor=(0.0, 0.0),
    punch_offset=(0.0, 0.0),
    base_zoom=1.0,
):
    eased = smoothstep(sub_frac)
    zoom_s, pan_x, pan_y, par_x, par_y = 1.12, 0.0, 0.0, 0.0, 0.0

    if cam_mode == "push_in":
        zoom_s = 1.04 + 0.19 * eased
        pan_y = 14.0 - 28.0 * eased
        par_x = -8.0 + 16.0 * eased
    elif cam_mode == "pull_out":
        zoom_s = 1.24 - 0.20 * eased
        pan_y = -12.0 + 24.0 * eased
        par_x = 10.0 - 20.0 * eased
    elif cam_mode == "crane_down":
        zoom_s = 1.14 + 0.04 * eased
        pan_y = -62.0 + 124.0 * eased
        par_y = -14.0 + 28.0 * eased
    elif cam_mode == "crane_up":
        zoom_s = 1.14 + 0.04 * eased
        pan_y = 62.0 - 124.0 * eased
        par_y = 14.0 - 28.0 * eased
    elif cam_mode == "pan_right":
        zoom_s = 1.16 + 0.03 * eased
        pan_x = -72.0 + 144.0 * eased
        par_x = -14.0 + 28.0 * eased
    elif cam_mode == "pan_left":
        zoom_s = 1.16 + 0.03 * eased
        pan_x = 72.0 - 144.0 * eased
        par_x = 14.0 - 28.0 * eased
    elif cam_mode == "parallax_dolly":
        zoom_s = 1.09 + 0.14 * eased
        pan_x = -30.0 + 60.0 * eased
        par_x = -18.0 + 36.0 * eased
    elif cam_mode == "slam_zoom":
        if sub_t < 0.42:
            zoom_s = 1.30 - 0.16 * ease_out_back(sub_t / 0.42)
        else:
            zoom_s = 1.14 + 0.06 * smoothstep((sub_t - 0.42) / max(0.25, sub_t))
        par_x = -10.0 + 20.0 * eased
    else:
        zoom_s = 1.07 + 0.14 * eased

    zoom_total = max(1.02, zoom_s * base_zoom * (1.0 + emphasis_boost))
    inv_s = 1.0 / zoom_total
    roll_rad = math.radians(math.sin(sub_t * 1.15) * 0.85)
    cos_r, sin_r = math.cos(roll_rad), math.sin(roll_rad)
    breath_y = math.sin(sub_t * 1.85) * 6.0

    # Target size of W in master coords = MASTER_W / zoom_total (remember master is already 1.30x W)
    eff_scale = (MASTER_W / W) * inv_s
    cx_m = (MASTER_W * 0.5) + pan_x + punch_offset[0] + tremor[0]
    cy_m = (MASTER_H * 0.5) + pan_y + breath_y + punch_offset[1] + tremor[1]

    if HAVE_CV2:
        map_x = cx_m + (BASE_GRID_X * cos_r - BASE_GRID_Y * sin_r) * eff_scale
        map_y = cy_m + (BASE_GRID_X * sin_r + BASE_GRID_Y * cos_r) * eff_scale
        if depth_master is not None and (abs(par_x) > 0.2 or abs(par_y) > 0.2):
            d_samp = cv2.remap(depth_master, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            px = max(-12.0, min(12.0, par_x)) * (MASTER_W / W)
            py = max(-9.0, min(9.0, par_y)) * (MASTER_H / H)
            map_x = map_x - px * d_samp
            map_y = map_y - py * d_samp
        return cv2.remap(master_rgb, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    return _pil_mesh_warp(master_rgb, depth_master, eff_scale, cos_r, sin_r, cx_m, cy_m, par_x, par_y)


def apply_transition(prev_rgb, cur_rgb, dt, trans_dur, trans_kind):
    if prev_rgb is None or dt >= trans_dur:
        return cur_rgb
    a = smoothstep(dt / max(0.01, trans_dur))
    if trans_kind == "whip_pan":
        shift = int(round((1.0 - a) * (W * 0.42)))
        blended = cur_rgb.copy()
        if 0 < shift < W:
            blended[:, :W - shift] = prev_rgb[:, shift:]
            blended[:, W - shift:] = cur_rgb[:, :shift]
            im_mix = Image.blend(Image.fromarray(blended, "RGB"), Image.fromarray(cur_rgb, "RGB"), 0.45 * a + 0.15)
            return np.asarray(im_mix, dtype=np.uint8)
    elif trans_kind == "flash_cut":
        im_mix = Image.blend(Image.fromarray(prev_rgb, "RGB"), Image.fromarray(cur_rgb, "RGB"), a)
        flash = int(round(max(0.0, 1.0 - abs(a - 0.35) / 0.35) * 75.0))
        if flash > 0:
            buf = np.asarray(im_mix, dtype=np.int16) + flash
            return np.clip(buf, 0, 255).astype(np.uint8)
        return np.asarray(im_mix, dtype=np.uint8)
    elif trans_kind == "zoom_through":
        z = 1.0 + 0.16 * (1.0 - a)
        cw = max(2, int(round(W / z)))
        ch = max(2, int(round(H / z)))
        x0 = (W - cw) // 2
        y0 = (H - ch) // 2
        zoomed_cur = _resize_rgb(cur_rgb[y0:y0 + ch, x0:x0 + cw], W, H)
        im_mix = Image.blend(Image.fromarray(prev_rgb, "RGB"), Image.fromarray(zoomed_cur, "RGB"), a)
        return np.asarray(im_mix, dtype=np.uint8)
    return np.asarray(Image.blend(Image.fromarray(prev_rgb, "RGB"), Image.fromarray(cur_rgb, "RGB"), a), dtype=np.uint8)


scene_caches = []
for s_i, s in enumerate(scenes):
    kf_path = find_keyframe_path(f"s{s_i:02d}") or find_keyframe_path(f"scene_{s_i:02d}") or (find_keyframe_path("hero") if s_i == 0 else None)
    depth_path = find_depth_path(f"s{s_i:02d}")
    kf_rgb = load_master_keyframe_rgb(kf_path) if kf_path else None
    kf_depth = load_master_depth(depth_path) if depth_path else None

    alt_path = find_keyframe_path(f"s{s_i:02d}_alt")
    alt_depth_path = find_depth_path(f"s{s_i:02d}_alt")
    alt_rgb = load_master_keyframe_rgb(alt_path) if alt_path else None
    alt_depth = load_master_depth(alt_depth_path) if alt_depth_path else None

    bg_img, ground_y = (None, int(H * 0.66)) if kf_rgb is not None else build_backdrop(s["bg"])
    hb = build_pill_sprite(s["header_badge"], "yellow", FONT_HEADER) if s.get("header_badge") else None
    pills_sp = [(pl, build_pill_sprite(pl["text"].upper(), pl.get("color", "white"))) for pl in s.get("pills", [])]
    scene_caches.append((kf_rgb, kf_depth, alt_rgb, alt_depth, bg_img, ground_y, hb, pills_sp))

kf_count = sum(1 for c in scene_caches if c[0] is not None)
depth_count = sum(1 for c in scene_caches if c[1] is not None)
alt_count = sum(1 for c in scene_caches if c[2] is not None)
print(f"Scene Art Mode: {kf_count}/{len(scenes)} crisp AI keyframes | {depth_count} depth maps | {alt_count} alt angles", flush=True)
if os.environ.get("WHATIF_REQUIRE_AI_FRAMES") == "1" and kf_count < len(scenes):
    raise RuntimeError(
        f"Strict Kaggle AI mode blocked render: only {kf_count}/{len(scenes)} AI keyframes active (expected {len(scenes)})."
    )

out_dir = script_data.get("out_dir", "/tmp/video_out")
os.makedirs(out_dir, exist_ok=True)
thumb_out_path = os.path.join(out_dir, "thumbnail.png")
save_standalone_thumbnail(thumb_out_path)

preview_thumbs = []
CAM_MODES = ["push_in", "crane_down", "pan_right", "pull_out", "pan_left", "crane_up", "parallax_dolly", "slam_zoom"]
ALT_CAM_MAP = {
    "push_in": "pan_right",
    "pull_out": "crane_down",
    "crane_down": "push_in",
    "crane_up": "pan_left",
    "pan_right": "crane_up",
    "pan_left": "pull_out",
    "parallax_dolly": "push_in",
    "slam_zoom": "pan_left",
}

climax_idx = 0
for s_i, sc in enumerate(scenes):
    if sc.get("role") in ("boom", "turn") or sc.get("sfx") == "boom":
        climax_idx = s_i
        break
if climax_idx == 0 and len(scenes) >= 5:
    climax_idx = len(scenes) // 2

emph_times = sorted(float(x) for x in audio_meta.get("emphasis_times", []) if isinstance(x, (int, float)))
emp_ptr = 0


def build_scene_shots(s_idx, sc, t0, t1, cache):
    kf_rgb, kf_depth, alt_rgb, alt_depth, bg_img, ground_y, hb_sp, pills_sp = cache
    sc_dur = max(0.2, t1 - t0)
    cam_primary = sc.get("camera") or CAM_MODES[s_idx % len(CAM_MODES)]
    if cam_primary not in ALT_CAM_MAP:
        cam_primary = CAM_MODES[s_idx % len(CAM_MODES)]
    shots = []

    work_t0 = t0
    if s_idx == 0 and len(scenes) >= 4 and sc_dur >= 2.2 and climax_idx != 0 and scene_caches[climax_idx][0] is not None:
        flash_end = min(t0 + 0.68, t1 - 1.4)
        shots.append({
            "key": "cold_open_flash",
            "t0": t0,
            "t1": flash_end,
            "rgb": scene_caches[climax_idx][0],
            "depth": scene_caches[climax_idx][1],
            "cam": "slam_zoom",
            "base_zoom": 1.04,
            "punch": (0.0, 0.0),
            "trans": ("hard_cut", 0.04),
        })
        work_t0 = flash_end

    rem_dur = t1 - work_t0
    split_t = sc.get("split_time")
    if not isinstance(split_t, (int, float)) or not (work_t0 + 1.45 <= split_t <= t1 - 1.45):
        split_t = (work_t0 + rem_dur * 0.52) if rem_dur >= 4.0 else None

    entry_trans = (
        ("flash_cut", 0.14) if sc.get("sfx") == "boom" else
        ("whip_pan", 0.16) if (s_idx > 0 and (sc.get("sfx") == "whoosh" or s_idx % 3 == 0)) else
        ("zoom_through", 0.16) if (s_idx > 0 and s_idx % 4 == 2) else
        ("hard_cut", 0.06)
    )
    if s_idx == 0 and work_t0 > t0:
        entry_trans = ("whip_pan", 0.16)

    if split_t is None:
        shots.append({
            "key": f"s{s_idx:02d}_a",
            "t0": work_t0,
            "t1": t1,
            "rgb": kf_rgb,
            "depth": kf_depth,
            "cam": cam_primary,
            "base_zoom": 1.0,
            "punch": (0.0, 0.0),
            "trans": entry_trans,
        })
    else:
        shots.append({
            "key": f"s{s_idx:02d}_a",
            "t0": work_t0,
            "t1": split_t,
            "rgb": kf_rgb,
            "depth": kf_depth,
            "cam": cam_primary,
            "base_zoom": 1.0,
            "punch": (0.0, 0.0),
            "trans": entry_trans,
        })
        use_alt = alt_rgb is not None
        alt_cam = ALT_CAM_MAP.get(cam_primary, "push_in")
        punch = (0.0, 0.0) if use_alt else ((64.0 if s_idx % 2 == 0 else -64.0), (-42.0 if s_idx % 3 == 0 else 28.0))
        b_zoom = 1.0 if use_alt else 1.18
        if (t1 - split_t) >= 4.0:
            mid2 = split_t + (t1 - split_t) * 0.52
            shots.append({
                "key": f"s{s_idx:02d}_b",
                "t0": split_t,
                "t1": mid2,
                "rgb": alt_rgb if use_alt else kf_rgb,
                "depth": alt_depth if use_alt else kf_depth,
                "cam": alt_cam,
                "base_zoom": b_zoom,
                "punch": punch,
                "trans": ("hard_cut", 0.05),
            })
            shots.append({
                "key": f"s{s_idx:02d}_c",
                "t0": mid2,
                "t1": t1,
                "rgb": kf_rgb,
                "depth": kf_depth,
                "cam": ALT_CAM_MAP.get(alt_cam, "pull_out"),
                "base_zoom": 1.12,
                "punch": (-punch[0] * 0.7, 20.0),
                "trans": ("zoom_through", 0.14),
            })
        else:
            shots.append({
                "key": f"s{s_idx:02d}_b",
                "t0": split_t,
                "t1": t1,
                "rgb": alt_rgb if use_alt else kf_rgb,
                "depth": alt_depth if use_alt else kf_depth,
                "cam": alt_cam,
                "base_zoom": b_zoom,
                "punch": punch,
                "trans": ("hard_cut", 0.05),
            })
    return shots


all_shots_count = sum(len(build_scene_shots(i, sc, w0, w1, c)) for i, (sc, (w0, w1), c) in enumerate(zip(scenes, scene_windows, scene_caches)))
total_frames = int(round(total_dur * FPS))
print(f"Rendering {total_frames} frames across {len(scenes)} scenes ({all_shots_count} shots, {total_dur:.2f}s @ {FPS}fps, {W}x{H})...", flush=True)

global_f = 0
prev_seg_key = None
prev_last_rgb_art = None
trans_from_rgb = None
trans_t0 = 0.0
trans_kind = "hard_cut"
trans_dur = 0.06

for s_idx, (sc, (t0, t1), cache) in enumerate(zip(scenes, scene_windows, scene_caches)):
    kf_rgb, kf_depth, alt_rgb, alt_depth, bg_img, ground_y, hb_sp, pills_sp = cache
    sc_dur = max(0.2, t1 - t0)
    n_sc_frames = max(1, int(round(sc_dur * FPS)))
    mid_local = n_sc_frames // 2
    shots = build_scene_shots(s_idx, sc, t0, t1, cache)
    shot_idx = 0
    is_open_beats = (s_idx in (0, 1))

    for lf in range(n_sc_frames):
        t = t0 + lf / FPS
        local_t = t - t0
        while shot_idx + 1 < len(shots) and t >= shots[shot_idx]["t1"]:
            shot_idx += 1
        cur_shot = shots[shot_idx]
        sub_dur = max(0.2, cur_shot["t1"] - cur_shot["t0"])
        sub_t = max(0.0, t - cur_shot["t0"])
        sub_frac = clamp01(sub_t / sub_dur)
        speech_amp = mouth_envelope[global_f] if global_f < len(mouth_envelope) else 0.0

        while emp_ptr + 1 < len(emph_times) and emph_times[emp_ptr] + 0.22 < t:
            emp_ptr += 1
        emp_boost = 0.0
        if emp_ptr < len(emph_times):
            dt_emp = t - emph_times[emp_ptr]
            if 0.0 <= dt_emp <= 0.20:
                emp_boost = 0.032 * math.sin(math.pi * (dt_emp / 0.20))

        tremor = (0.0, 0.0)
        if sc.get("sfx") == "boom" and local_t < 0.36:
            decay = 1.0 - local_t / 0.36
            tremor = (math.sin(local_t * 58.0) * 16.0 * decay, math.cos(local_t * 51.0) * 12.0 * decay)

        if cur_shot["rgb"] is not None:
            rgb_art = render_subpixel_camera_frame(
                cur_shot["rgb"],
                cur_shot["depth"],
                cur_shot["cam"],
                sub_frac,
                sub_t,
                emphasis_boost=emp_boost,
                tremor=tremor,
                punch_offset=cur_shot["punch"],
                base_zoom=cur_shot["base_zoom"],
            )
            if sc.get("sfx") in ("boom", "whoosh") and local_t <= 0.55:
                art_rgba = Image.fromarray(rgb_art, "RGB").convert("RGBA")
                d_fx = ImageDraw.Draw(art_rgba)
                draw_kinetic_speed_lines(d_fx, local_t)
                draw_particles(art_rgba, d_fx, None, local_t, sc.get("sfx"))
                rgb_art = np.asarray(art_rgba.convert("RGB"), dtype=np.uint8)
        else:
            frame = bg_img.copy()
            draw_bg_dynamics(frame, sc["bg"], ground_y, t)
            for p in sc.get("props", []):
                render_animated_prop(frame, p, local_t, t, ground_y, sc["bg"], speech_amp, hero_scale=1.0, thumb_hook=False)
            draw = ImageDraw.Draw(frame)
            draw_particles(frame, draw, None, local_t, sc.get("sfx"))
            rgb_art = np.asarray(frame.convert("RGB"), dtype=np.uint8)
            zoom_s = 1.02 + 0.06 * smoothstep(sub_frac) + emp_boost
            cw = max(2, int(round(W / zoom_s)))
            ch = max(2, int(round(H / zoom_s)))
            x0 = max(0, min(W - cw, (W - cw) // 2 + int(tremor[0])))
            y0 = max(0, min(H - ch, (H - ch) // 2 + int(tremor[1])))
            rgb_art = _resize_rgb(rgb_art[y0:y0 + ch, x0:x0 + cw], W, H)

        if cur_shot["key"] != prev_seg_key:
            if prev_last_rgb_art is not None:
                trans_from_rgb = prev_last_rgb_art
                trans_t0 = t
                trans_kind, trans_dur = cur_shot["trans"]
            prev_seg_key = cur_shot["key"]

        prev_last_rgb_art = rgb_art
        if trans_from_rgb is not None:
            dt_tr = t - trans_t0
            if dt_tr < trans_dur:
                rgb_art = apply_transition(trans_from_rgb, rgb_art, dt_tr, trans_dur, trans_kind)
            else:
                trans_from_rgb = None

        rgb_art = apply_cinematic_finish(rgb_art, global_f)

        frame = Image.fromarray(rgb_art, "RGB").convert("RGBA")
        frame.alpha_composite(VIGNETTE_OVERLAY, (0, 0))
        frame.alpha_composite(TOP_SCRIM, (0, 0))
        frame.alpha_composite(BOT_SCRIM, (0, H - BOT_SCRIM.height))
        draw = ImageDraw.Draw(frame)

        # Top timeline progress bar
        prog = clamp01(t / max(0.1, total_dur))
        draw.rectangle([0, 0, int(W * prog), 10], fill=YELLOW)

        if is_open_beats:
            # Persistent slim 2-line Top Question Header across Beats 0-1 (no frozen 4s cover)
            draw_top_question_header(frame, t)
        else:
            # Persistent WhatIfShorts brand logo (top-left) + Scene Milestone Badge (top-right)
            wm_pos = (32, int(H * 0.040) + LOGO_SMALL.height // 2)
            paste_centered(frame, LOGO_SMALL, 32 + LOGO_SMALL.width // 2, wm_pos[1])
            if hb_sp is not None:
                sc_pop = ease_out_back(local_t / 0.18)
                paste_centered(frame, hb_sp, W - 32 - hb_sp.width // 2, wm_pos[1], scale=sc_pop)

            # Word-synced callout pills
            for pl, sp in pills_sp:
                et = pl.get("enter_time", t0 + 0.3)
                if t >= et:
                    sc_pop = ease_out_back((t - et) / 0.18)
                    px, py = get_pill_pos(pl.get("pos", "top_left"))
                    paste_centered(frame, sp, px, py, scale=sc_pop)

            # Animated stat meter inside clean translucent HUD pill
            meter = sc.get("meter")
            if meter and t >= meter.get("enter_time", t0):
                mt_frac = clamp01((t - meter["enter_time"]) / 1.4)
                cur_val = int(round(meter["from"] + (meter["to"] - meter["from"]) * mt_frac))
                pct = clamp01(cur_val / max(1, max(abs(meter["from"]), abs(meter["to"]), 100)))
                bw = int(W * (0.62 if IS_VERT else 0.42))
                bh = 30
                bx = (W - bw) // 2
                by = int(H * (0.218 if IS_VERT else 0.195))
                draw.rounded_rectangle([bx - 22, by - 50, bx + bw + 22, by + bh + 16], radius=24, fill=(14, 18, 28, 185), outline=(255, 255, 255, 160), width=3)
                lbl_txt = f"{meter['label']}: {cur_val}{meter.get('suffix', '')}"
                draw.text((W // 2, by - 25), lbl_txt, font=FONT_METER_LBL, fill=YELLOW, anchor="mm", stroke_width=4, stroke_fill=INK)
                draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=bh // 2, fill=WHITE, outline=INK, width=4)
                fill_w = max(bh, int(bw * pct))
                draw.rounded_rectangle([bx, by, bx + fill_w, by + bh], radius=bh // 2, fill=CYAN, outline=INK, width=4)

        draw_captions(frame, t)

        rgb = frame.convert("RGB")
        if lf == mid_local:
            preview_thumbs.append(rgb.copy())
        ff_proc.stdin.write(rgb.tobytes())
        global_f += 1

    print(f"  Rendered scene {s_idx + 1:02d}/{len(scenes)} ({n_sc_frames} frames, {len(shots)} shots)", flush=True)

ff_proc.stdin.close()
stderr_out = ff_proc.stderr.read().decode(errors="ignore")
if ff_proc.wait() != 0:
    raise RuntimeError(f"FFmpeg rawvideo encode failed:\n{stderr_out[-1200:]}")

cols = min(4, max(1, len(preview_thumbs)))
rows = math.ceil(len(preview_thumbs) / cols)
tw, th = (270, 480) if IS_VERT else (480, 270)
grid = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (22, 24, 34))
for idx, im in enumerate(preview_thumbs):
    r, c = divmod(idx, cols)
    grid.paste(im.resize((tw, th), Image.LANCZOS), (c * tw + (c + 1) * 8, r * th + (r + 1) * 8))
grid_path = os.path.join(out_dir, "storyboard_preview.jpg")
grid.save(grid_path, quality=92)
print(f"Rendered {global_f} frames -> {raw_video_path}")
print(f"Thumbnail    -> {thumb_out_path}")
print(f"Preview grid -> {grid_path}")
