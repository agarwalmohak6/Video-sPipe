import json
import math
import os
import shutil
import subprocess
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

WORK_DIR = os.environ.get("WHATIF_WORK_DIR") or "/tmp/video_work"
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
# PARTICLES & SCENE EFFECTS
# ================================================================
def draw_particles(frame, draw, kind, local_t, sfx, cx=None, cy=None):
    # Boom expanding shockwave ring
    if sfx == "boom" and 0.0 <= local_t <= 0.55:
        rf = local_t / 0.55
        rx = (W // 2 if cx is None else cx)
        ry = (int(H * 0.48) if cy is None else cy)
        rad = int(40 + rf * 340)
        alpha = int(200 * (1.0 - rf))
        d_ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(d_ring)
        dr.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], outline=(255, 224, 72, alpha), width=10)
        frame.alpha_composite(d_ring)

    if not kind:
        return
    if kind == "sparks":
        for k in range(14):
            ang = k * (2 * math.pi / 14) + local_t * 0.4
            dist = 80 + ((local_t * 170 + k * 45) % 240)
            px = int(W * 0.5 + math.cos(ang) * dist)
            py = int(H * 0.46 + math.sin(ang) * dist * 0.8)
            r = 6 + (k % 3) * 2
            draw.ellipse([px - r, py - r, px + r, py + r], fill=YELLOW, outline=INK, width=2)
    elif kind == "stars":
        for k in range(12):
            px = int((k * 173 + 60) % (W - 80) + 40)
            py = int((k * 129 + 240) % (int(H * 0.48)) + 200)
            tw = 0.5 + 0.5 * math.sin(local_t * 5.0 + k)
            r = int(4 + 5 * tw)
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 240, 120, 230))
    elif kind == "bubbles":
        for k in range(10):
            px = int((k * 149 + 90) % (W - 120) + 60)
            py = int(H * 0.65 - ((local_t * 120 + k * 70) % 420))
            r = 8 + (k % 4) * 4
            draw.ellipse([px - r, py - r, px + r, py + r], outline=(210, 245, 255, 220), width=3)
    elif kind == "pollen":
        for k in range(12):
            px = int(((local_t * 60 + k * 140) % (W - 60)) + 30)
            py = int(H * 0.35 + math.sin(local_t * 2.5 + k) * 90)
            draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=YELLOW)


# ================================================================
# KARAOKE CAPTIONS (2-3 words, bold yellow highlight)
# ================================================================
chunks, cur, cur_len = [], [], 0
for w in words:
    wl = len(w["word"])
    if cur and (len(cur) >= 3 or cur_len + wl + 1 > 19):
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
        if ch[0]["start"] - 0.04 <= t <= ch[-1]["end"] + 0.08:
            active_chunk = ch
            for k, wd in enumerate(ch):
                if wd["start"] - 0.02 <= t <= wd["end"] + 0.05:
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

    if total_w <= W - 90:
        x = (W - total_w) // 2
        for (txt, is_active), tw in zip(items, widths):
            col = YELLOW if is_active else WHITE
            d.text((x, y), txt, font=FONT_CAP, fill=col, stroke_width=10, stroke_fill=INK)
            x += tw + space_w
    else:
        mid = max(1, len(items) // 2)
        for row_idx, row in enumerate([items[:mid], items[mid:]]):
            rw = [int(d.textlength(t, font=FONT_CAP)) for t, _ in row]
            rtot = sum(rw) + space_w * max(0, len(row) - 1)
            x = (W - rtot) // 2
            ry = y + row_idx * int(FONT_CAP.size * 1.15)
            for (txt, is_active), tw in zip(row, rw):
                col = YELLOW if is_active else WHITE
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
MASTER_W, MASTER_H = int(round(W * 1.12)), int(round(H * 1.12))


def find_keyframe_path(key):
    if not os.path.isdir(KEYFRAMES_DIR):
        return None
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = os.path.join(KEYFRAMES_DIR, f"{key}.{ext}")
        if os.path.exists(p):
            return p
    return None


def load_master_keyframe(path):
    im = Image.open(path).convert("RGB").resize((MASTER_W, MASTER_H), Image.Resampling.LANCZOS)
    im = ImageEnhance.Sharpness(im).enhance(1.16)
    im = ImageEnhance.Color(im).enhance(1.06)
    return im


def draw_kinetic_speed_lines(draw, local_t, dur_sc):
    if local_t > 0.75:
        return
    alpha = int(135 * (1.0 - local_t / 0.75))
    cx, cy = W // 2, int(H * 0.46)
    for k in range(18):
        ang = (k * (2.0 * math.pi / 18)) + local_t * 0.6
        r_in = min(W, H) * (0.40 + 0.04 * (k % 3))
        r_out = max(W, H) * 0.85
        p0 = (cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in)
        p1 = (cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out)
        draw.line([p0, p1], fill=(255, 248, 210, alpha), width=3 + (k % 2) * 2)


scene_caches = []
for s_i, s in enumerate(scenes):
    kf_path = find_keyframe_path("hero" if s_i == 0 else f"s{s_i:02d}") or find_keyframe_path(f"s{s_i:02d}") or find_keyframe_path(f"scene_{s_i:02d}")
    kf_master = load_master_keyframe(kf_path) if kf_path else None
    bg_img, ground_y = (None, int(H * 0.66)) if kf_master is not None else build_backdrop(s["bg"])
    hb = build_pill_sprite(s["header_badge"], "yellow", FONT_HEADER) if s.get("header_badge") else None
    pills_sp = [(pl, build_pill_sprite(pl["text"].upper(), pl.get("color", "white"))) for pl in s.get("pills", [])]
    scene_caches.append((kf_master, bg_img, ground_y, hb, pills_sp))

kf_count = sum(1 for c in scene_caches if c[0] is not None)
print(f"Scene Art Mode: {kf_count}/{len(scenes)} crisp AI keyframes active", flush=True)
if os.environ.get("WHATIF_REQUIRE_AI_FRAMES") == "1" and kf_count < len(scenes):
    raise RuntimeError(
        f"Strict Kaggle AI mode blocked render: only {kf_count}/{len(scenes)} AI keyframes active (expected {len(scenes)})."
    )

out_dir = script_data.get("out_dir", "/tmp/video_out")
os.makedirs(out_dir, exist_ok=True)
thumb_out_path = os.path.join(out_dir, "thumbnail.png")

preview_thumbs = []
prev_last_rgb = None
XFADE_SEC = 0.24
CAM_MODES = ["push_in", "pan_right", "zoom_pulse", "pan_left", "pull_out"]
total_frames = int(round(total_dur * FPS))
print(f"Rendering {total_frames} frames across {len(scenes)} scenes ({total_dur:.2f}s @ {FPS}fps, {W}x{H})...", flush=True)

global_f = 0
thumb_saved = False
for s_idx, (sc, (t0, t1), cache) in enumerate(zip(scenes, scene_windows, scene_caches)):
    kf_master, bg_img, ground_y, hb_sp, pills_sp = cache
    sc_dur = max(0.2, t1 - t0)
    n_sc_frames = max(1, int(round(sc_dur * FPS)))
    mid_local = n_sc_frames // 2
    cam_mode = sc.get("camera") or CAM_MODES[s_idx % len(CAM_MODES)]
    particles_kind = sc.get("particles")
    is_thumb_hook = (s_idx == 0)

    for lf in range(n_sc_frames):
        t = t0 + lf / FPS
        local_t = t - t0
        frac = clamp01(lf / max(1, n_sc_frames - 1))
        speech_amp = mouth_envelope[global_f] if global_f < len(mouth_envelope) else 0.0
        eased = smoothstep(frac)

        if kf_master is not None:
            # Living 2.5D Ken Burns + breath sway + impact tremor sampled straight from 1.12x master art
            zoom_s, pan_x, pan_y = 1.02, 0.0, 0.0
            if is_thumb_hook or cam_mode == "push_in":
                zoom_s = 1.01 + 0.085 * eased
            elif cam_mode == "pull_out":
                zoom_s = 1.095 - 0.085 * eased
            elif cam_mode == "pan_right":
                zoom_s = 1.075
                pan_x = -38.0 + 76.0 * eased
            elif cam_mode == "pan_left":
                zoom_s = 1.075
                pan_x = 38.0 - 76.0 * eased
            elif cam_mode == "zoom_pulse":
                zoom_s = 1.02 + 0.055 * math.sin(frac * math.pi)
            pan_y = math.sin(local_t * 1.5) * 8.0
            if sc.get("sfx") == "boom" and local_t < 0.36:
                decay = 1.0 - local_t / 0.36
                pan_x += math.sin(local_t * 58.0) * 14.0 * decay
                pan_y += math.cos(local_t * 51.0) * 11.0 * decay

            cw = MASTER_W / zoom_s
            ch = MASTER_H / zoom_s
            x0 = clamp01(0.5 - pan_x / MASTER_W) * (MASTER_W - cw)
            y0 = clamp01(0.5 - pan_y / MASTER_H) * (MASTER_H - ch)
            art_rgba = kf_master.transform(
                (W, H), Image.Transform.EXTENT, (x0, y0, x0 + cw, y0 + ch), resample=Image.Resampling.BILINEAR
            ).convert("RGBA")

            if is_thumb_hook:
                paste_centered(art_rgba, SUNBURST, W // 2, int(H * 0.50), scale=2.16, angle=(local_t * 14.0) % 360)

            d_fx = ImageDraw.Draw(art_rgba)
            if sc.get("sfx") in ("boom", "whoosh"):
                draw_kinetic_speed_lines(d_fx, local_t, sc_dur)
            draw_particles(art_rgba, d_fx, particles_kind or ("stars" if is_thumb_hook else None), local_t, sc.get("sfx"))
            rgb_art = np.asarray(art_rgba.convert("RGB"), dtype=np.uint8)
        else:
            frame = bg_img.copy()
            draw_bg_dynamics(frame, sc["bg"], ground_y, t)

            if is_thumb_hook:
                paste_centered(frame, SUNBURST, W // 2, int(H * 0.52), scale=2.16, angle=(local_t * 14.0) % 360)

            draw = ImageDraw.Draw(frame)

            # Animated cartoon props fallback (offline / --no-gpu mode)
            for p in sc.get("props", []):
                render_animated_prop(frame, p, local_t, t, ground_y, sc["bg"], speech_amp, hero_scale=(1.12 if is_thumb_hook else 1.0), thumb_hook=is_thumb_hook)

            draw = ImageDraw.Draw(frame)
            draw_particles(frame, draw, particles_kind or ("stars" if is_thumb_hook else None), local_t, sc.get("sfx"))

            rgb_art = np.asarray(frame.convert("RGB"), dtype=np.uint8)
            zoom_s, pan_x, pan_y = 1.0, 0.0, 0.0
            if is_thumb_hook or cam_mode == "push_in":
                zoom_s = 1.00 + 0.045 * eased
            elif cam_mode == "pull_out":
                zoom_s = 1.045 - 0.045 * eased
            elif cam_mode == "pan_right":
                zoom_s = 1.04
                pan_x = -20.0 + 40.0 * eased
            elif cam_mode == "pan_left":
                zoom_s = 1.04
                pan_x = 20.0 - 40.0 * eased
            elif cam_mode == "zoom_pulse":
                zoom_s = 1.01 + 0.035 * math.sin(frac * math.pi)
            if sc.get("sfx") == "boom" and local_t < 0.35:
                decay = 1.0 - local_t / 0.35
                pan_x += math.sin(local_t * 55.0) * 10.0 * decay
                pan_y += math.cos(local_t * 48.0) * 8.0 * decay

            if abs(zoom_s - 1.0) > 0.002 or abs(pan_x) > 0.5 or abs(pan_y) > 0.5:
                cw = W / zoom_s
                ch = H / zoom_s
                x0 = clamp01(0.5 - pan_x / W) * (W - cw)
                y0 = clamp01(0.5 - pan_y / H) * (H - ch)
                sub = Image.fromarray(rgb_art).transform(
                    (W, H), Image.Transform.EXTENT, (x0, y0, x0 + cw, y0 + ch), resample=Image.Resampling.BILINEAR
                )
                rgb_art = np.asarray(sub, dtype=np.uint8)

        # Smooth transition from previous scene
        if prev_last_rgb is not None and local_t < XFADE_SEC:
            a = smoothstep(local_t / XFADE_SEC)
            rgb_art = np.clip((rgb_art.astype(np.float32) * a + prev_last_rgb.astype(np.float32) * (1.0 - a)), 0, 255).astype(np.uint8)

        frame = Image.fromarray(rgb_art, "RGB").convert("RGBA")
        frame.alpha_composite(TOP_SCRIM, (0, 0))
        frame.alpha_composite(BOT_SCRIM, (0, H - BOT_SCRIM.height))
        draw = ImageDraw.Draw(frame)

        # Top timeline progress bar
        prog = clamp01(t / max(0.1, total_dur))
        draw.rectangle([0, 0, int(W * prog), 10], fill=YELLOW)

        if is_thumb_hook:
            # === 4-SECOND ANIMATED HERO THUMBNAIL INTRO ===
            y_top = int(H * (0.095 if IS_VERT else 0.09))
            gap = int(FONT_THUMB.size * 1.02)
            for idx_l, ln in enumerate(THUMB_LINES):
                pop_l = ease_out_back((local_t - idx_l * 0.07) / 0.22)
                if pop_l <= 0.05:
                    continue
                col = YELLOW if idx_l == 1 else WHITE
                f_use = FONT_THUMB
                while draw.textlength(ln, font=f_use) > W - 90 and f_use.size > 54:
                    f_use = load_font(f_use.size - 8, bold=False)
                ly = y_top + idx_l * gap
                draw.text((W // 2 + 6, ly + 8), ln, font=f_use, fill=(0, 0, 0), anchor="mm", stroke_width=13, stroke_fill=(0, 0, 0))
                draw.text((W // 2, ly), ln, font=f_use, fill=col, anchor="mm", stroke_width=13, stroke_fill=INK)

            logo_pop = ease_out_back((local_t - 0.18) / 0.24)
            paste_centered(frame, LOGO_HERO, W // 2, int(H * (0.89 if IS_VERT else 0.88)), scale=logo_pop)
            if not thumb_saved and local_t >= 0.85:
                frame.convert("RGB").save(thumb_out_path, quality=96)
                thumb_saved = True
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
        if lf == n_sc_frames - 1:
            prev_last_rgb = rgb_art.copy()
        ff_proc.stdin.write(rgb.tobytes())
        global_f += 1

    print(f"  Rendered scene {s_idx + 1:02d}/{len(scenes)} ({n_sc_frames} frames)", flush=True)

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
