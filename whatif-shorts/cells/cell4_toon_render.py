import json, math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WORK_DIR = "/tmp/video_work"
FONT_DIR = "/tmp/fonts"
FPS = 30

with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
with open(f"{WORK_DIR}/audio_meta.json") as f:
    audio_meta = json.load(f)

scenes = script_data["scenes"]
words = audio_meta["words"]
scene_windows = audio_meta["scene_windows"]
scene_durations = audio_meta["scene_durations"]
total_dur = sum(scene_durations)

ASPECT = script_data.get("aspect", "9:16")
W, H = (1920, 1080) if ASPECT == "16:9" else (1080, 1920)
IS_VERT = (H > W)

INK = (26, 29, 36, 255)
WHITE = (255, 255, 255, 255)
YELLOW = (255, 212, 59, 255)
RED = (240, 78, 69, 255)
BLUE_PILL = (197, 232, 255, 255)

# Load fonts cleanly with fallback
def load_font(size, bold=True):
    for name in (["Poppins-ExtraBold.ttf", "Anton-Regular.ttf"] if bold else ["Anton-Regular.ttf", "Poppins-ExtraBold.ttf"]):
        p = os.path.join(FONT_DIR, name)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()

FONT_CAP = load_font(76 if IS_VERT else 66)
FONT_PILL = load_font(40 if IS_VERT else 34)
FONT_HEADER = load_font(50 if IS_VERT else 40)
FONT_METER = load_font(46 if IS_VERT else 38)
FONT_METER_LBL = load_font(30 if IS_VERT else 26)

# ================================================================
# EASING & SUPERSAMPLED SPRITE HELPER (2x -> LANCZOS)
# ================================================================
def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)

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
    if scale <= 0.02:
        return
    sp = sprite
    if abs(scale - 1.0) > 0.015:
        nw = max(2, int(round(sp.width * scale)))
        nh = max(2, int(round(sp.height * scale)))
        sp = sp.resize((nw, nh), Image.BILINEAR)
    if abs(angle) > 0.3:
        sp = sp.rotate(-angle, resample=Image.BICUBIC, expand=True)
    x = int(round(cx - sp.width / 2))
    y = int(round(cy - sp.height / 2))
    canvas.alpha_composite(sp, (x, y))

# ================================================================
# BACKDROP CACHE (Exact crisp flat-horizon aesthetic)
# ================================================================
BG_THEMES = {
    "sky_sand":     ((73, 166, 247), (141, 210, 252), (223, 195, 120), False),
    "sky_grass":    ((73, 166, 247), (141, 210, 252), (103, 198, 76),  False),
    "sky_ocean":    ((73, 166, 247), (141, 210, 252), (52, 152, 240),  "ocean"),
    "soil_layers":  ((73, 166, 247), (141, 210, 252), (103, 198, 76),  "soil"),
    "night_city":   ((22, 34, 63),   (35, 55, 97),    (38, 46, 66),    "stars"),
    "space_void":   ((13, 19, 38),   (24, 35, 66),    (17, 25, 48),    "stars"),
    "body_interior":((64, 16, 28),   (95, 24, 42),    (50, 12, 22),    "cells"),
    "lab_clean":    ((217, 236, 255), (235, 245, 255), (184, 219, 252), False),
}

def build_backdrop(theme_name):
    sky_top, sky_hor, gnd, mode = BG_THEMES.get(theme_name, BG_THEMES["sky_grass"])
    img = Image.new("RGBA", (W, H), (*sky_top, 255))
    d = ImageDraw.Draw(img)
    gy = int(H * (0.59 if IS_VERT else 0.67))
    hy = int(gy - H * 0.14)

    # Horizon sky band
    d.rectangle([0, hy, W, gy], fill=(*sky_hor, 255))
    # Ground fill + subtle lower shade band so bottom feels grounded
    d.rectangle([0, gy, W, H], fill=(*gnd, 255))
    darker = tuple(max(0, c - 14) for c in gnd) + (255,)
    d.rectangle([0, gy + int(H * 0.21), W, H], fill=darker)

    if mode == "soil":
        d.rectangle([0, gy, W, gy + int(H * 0.04)], fill=(103, 198, 76, 255))
        d.rectangle([0, gy + int(H * 0.04), W, gy + int(H * 0.17)], fill=(139, 94, 60, 255))
        d.rectangle([0, gy + int(H * 0.17), W, H], fill=(94, 60, 36, 255))
        d.line([(0, gy + int(H * 0.04)), (W, gy + int(H * 0.04))], fill=INK, width=5)
        d.line([(0, gy + int(H * 0.17)), (W, gy + int(H * 0.17))], fill=INK, width=5)
    elif mode == "stars":
        rng = np.random.default_rng(42)
        for _ in range(55):
            sx = int(rng.integers(20, W - 20))
            sy = int(rng.integers(20, gy - 20))
            r = int(rng.integers(2, 5))
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 255, 220, 180))
    elif mode == "cells":
        rng = np.random.default_rng(9)
        for _ in range(18):
            sx = int(rng.integers(30, W - 30))
            sy = int(rng.integers(30, H - 30))
            r = int(rng.integers(14, 34))
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(120, 30, 52, 90))

    # Crisp dark horizon stroke (except space/body)
    if theme_name not in ("space_void", "body_interior"):
        d.line([(0, gy), (W, gy)], fill=INK, width=6)
    return img, gy

# ================================================================
# VECTOR SPRITE BUILDERS (2x LANCZOS thick-outlined cartoon art)
# ================================================================
def build_pill_sprite(text, color_key="white", font=FONT_PILL):
    bg_map = {"white": WHITE, "yellow": YELLOW, "red": RED, "blue": BLUE_PILL}
    bg = bg_map.get(color_key, WHITE)
    fg = WHITE if color_key == "red" else INK
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    bbox = tmp.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 32, 18
    pw = tw + pad_x * 2
    ph = th + pad_y * 2 + 6
    # Shadow padding
    w, h = pw + 12, ph + 12

    def draw(d, W2, H2, S):
        # Soft offset drop shadow
        d.rounded_rectangle([8 * S, 8 * S, (pw + 4) * S, (ph + 4) * S], radius=(ph * S) // 2, fill=(0, 0, 0, 65))
        d.rounded_rectangle([4 * S, 4 * S, pw * S, ph * S], radius=(ph * S) // 2, fill=bg, outline=INK, width=5 * S)

    sp = make_sprite(w, h, draw)
    d = ImageDraw.Draw(sp)
    tx = 4 + (pw - tw) // 2 - bbox[0]
    ty = 4 + (ph - th) // 2 - bbox[1] - 2
    d.text((tx, ty), text, font=font, fill=fg)
    return sp

def build_mascot_sprite(mood="happy", blink=False):
    # Expressive Knowledge-Toon style character (mint head, orange shirt, navy pants)
    w, h = 290, 420
    def draw(d, W2, H2, S):
        cx = W2 // 2
        # Soft ground shadow
        d.ellipse([cx - 72 * S, 382 * S, cx + 72 * S, 408 * S], fill=(0, 0, 0, 50))
        # Legs + shoes
        d.rounded_rectangle([cx - 42 * S, 298 * S, cx - 10 * S, 382 * S], radius=10 * S, fill=(44, 62, 80), outline=INK, width=5 * S)
        d.rounded_rectangle([cx + 10 * S, 298 * S, cx + 42 * S, 382 * S], radius=10 * S, fill=(44, 62, 80), outline=INK, width=5 * S)
        d.rounded_rectangle([cx - 56 * S, 368 * S, cx - 6 * S, 398 * S], radius=12 * S, fill=WHITE, outline=INK, width=5 * S)
        d.rounded_rectangle([cx + 6 * S, 368 * S, cx + 56 * S, 398 * S], radius=12 * S, fill=WHITE, outline=INK, width=5 * S)
        # Arms
        arm_angle = -42 if mood in ("shocked", "happy") else 18
        d.line([(cx - 52 * S, 205 * S), (cx - 108 * S, (205 + arm_angle) * S)], fill=INK, width=26 * S)
        d.line([(cx - 52 * S, 205 * S), (cx - 108 * S, (205 + arm_angle) * S)], fill=(243, 156, 18), width=14 * S)
        d.ellipse([cx - 124 * S, (189 + arm_angle) * S, cx - 90 * S, (223 + arm_angle) * S], fill=(118, 215, 196), outline=INK, width=5 * S)

        d.line([(cx + 52 * S, 205 * S), (cx + 108 * S, (205 + arm_angle) * S)], fill=INK, width=26 * S)
        d.line([(cx + 52 * S, 205 * S), (cx + 108 * S, (205 + arm_angle) * S)], fill=(243, 156, 18), width=14 * S)
        d.ellipse([cx + 90 * S, (189 + arm_angle) * S, cx + 124 * S, (223 + arm_angle) * S], fill=(118, 215, 196), outline=INK, width=5 * S)

        # Torso (orange sweater)
        d.rounded_rectangle([cx - 56 * S, 178 * S, cx + 56 * S, 308 * S], radius=28 * S, fill=(243, 156, 18), outline=INK, width=5 * S)
        # Head
        r = 76 * S
        hy = 100 * S
        d.ellipse([cx - r, hy - r, cx + r, hy + r], fill=(118, 215, 196), outline=INK, width=5 * S)
        # Eyes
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
                d.ellipse([ecx - pr, ey - pr, ecx + pr, ey + pr], fill=INK)
                d.ellipse([ecx - 3 * S, ey - 7 * S, ecx + 3 * S, ey - 1 * S], fill=WHITE)
                if mood == "tired":
                    d.pieslice([ecx - er, ey - er, ecx + er, ey + er], 180, 360, fill=(118, 215, 196), outline=INK, width=4 * S)
        # Eyebrows
        if mood in ("worried", "shiver"):
            d.line([(cx - 46 * S, hy - 40 * S), (cx - 12 * S, hy - 46 * S)], fill=INK, width=6 * S)
            d.line([(cx + 12 * S, hy - 46 * S), (cx + 46 * S, hy - 40 * S)], fill=INK, width=6 * S)
        elif mood == "shocked":
            d.arc([cx - 46 * S, hy - 54 * S, cx - 12 * S, hy - 34 * S], 180, 360, fill=INK, width=6 * S)
            d.arc([cx + 12 * S, hy - 54 * S, cx + 46 * S, hy - 34 * S], 180, 360, fill=INK, width=6 * S)
        # Mouth
        my = hy + 32 * S
        if mood == "happy":
            d.chord([cx - 24 * S, my - 14 * S, cx + 24 * S, my + 22 * S], 0, 180, fill=(192, 57, 43), outline=INK, width=4 * S)
        elif mood in ("shocked", "dizzy"):
            d.ellipse([cx - 17 * S, my - 12 * S, cx + 17 * S, my + 22 * S], fill=(192, 57, 43), outline=INK, width=4 * S)
        elif mood in ("worried", "shiver"):
            d.arc([cx - 22 * S, my - 4 * S, cx + 22 * S, my + 22 * S], 180, 360, fill=INK, width=6 * S)
        else:
            d.line([(cx - 16 * S, my + 4 * S), (cx + 16 * S, my + 4 * S)], fill=INK, width=6 * S)
    return make_sprite(w, h, draw)

def build_sun_sprite(mood="happy"):
    w, h = 280, 280
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        for k in range(12):
            ang = math.radians(k * 30)
            x1 = cx + math.cos(ang) * 76 * S
            y1 = cy + math.sin(ang) * 76 * S
            x2 = cx + math.cos(ang) * 120 * S
            y2 = cy + math.sin(ang) * 120 * S
            d.line([(x1, y1), (x2, y2)], fill=INK, width=18 * S)
            d.line([(x1, y1), (x2, y2)], fill=(255, 212, 59), width=10 * S)
        r = 68 * S
        body_col = (255, 165, 50) if mood == "angry" else (255, 212, 59)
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

def build_earth_sprite(mood="happy"):
    w, h = 330, 330
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        r = 138 * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(56, 158, 244), outline=INK, width=6 * S)
        d.ellipse([cx - 102 * S, cy - 86 * S, cx - 16 * S, cy - 14 * S], fill=(88, 201, 82), outline=INK, width=4 * S)
        d.ellipse([cx + 20 * S, cy - 64 * S, cx + 108 * S, cy + 28 * S], fill=(88, 201, 82), outline=INK, width=4 * S)
        d.ellipse([cx - 58 * S, cy + 32 * S, cx + 44 * S, cy + 112 * S], fill=(88, 201, 82), outline=INK, width=4 * S)
        for side in (-1, 1):
            ex = cx + side * 42 * S
            ey = cy - 14 * S
            d.ellipse([ex - 20 * S, ey - 20 * S, ex + 20 * S, ey + 20 * S], fill=WHITE, outline=INK, width=4 * S)
            d.ellipse([ex - 8 * S, ey - 8 * S, ex + 8 * S, ey + 8 * S], fill=INK)
        if mood in ("shocked", "dizzy"):
            d.ellipse([cx - 18 * S, cy + 28 * S, cx + 18 * S, cy + 64 * S], fill=(192, 57, 43), outline=INK, width=4 * S)
        elif mood == "worried":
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
        # Outer black puffs first for unified clean cloud outline
        for dx, dy, r in puffs:
            d.ellipse([cx + (dx - r - 6) * S, cy + (dy - r - 6) * S, cx + (dx + r + 6) * S, cy + (dy + r + 6) * S], fill=INK)
        d.rectangle([cx - 72 * S, cy - 10 * S, cx + 74 * S, cy + 56 * S], fill=INK)
        # Inner cloud fill
        for dx, dy, r in puffs:
            d.ellipse([cx + (dx - r) * S, cy + (dy - r) * S, cx + (dx + r) * S, cy + (dy + r) * S], fill=fill)
        d.rectangle([cx - 68 * S, cy - 6 * S, cx + 70 * S, cy + 50 * S], fill=fill)
        # Face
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

def build_mountain_sprite(extra=""):
    w, h = 440, 300
    def draw(d, W2, H2, S):
        base_y = H2 - 20 * S
        peak = (W2 // 2, 24 * S)
        left = (24 * S, base_y)
        right = (W2 - 24 * S, base_y)
        d.polygon([peak, right, left], fill=(141, 153, 174), outline=INK, width=6 * S)
        # Jagged snow cap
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
        positions = [(75, 115, 0.85), (190, 95, 1.05), (305, 115, 0.85)]
        for tx, ty, sc in positions:
            cx, cy = tx * S, ty * S
            # Trunk
            d.rectangle([cx - 10 * sc * S, cy + 25 * sc * S, cx + 10 * sc * S, H2 - 12 * S],
                        fill=(127, 79, 36), outline=INK, width=5 * S)
            # Canopy puffs
            for dx, dy, r in [(0, -24, 34), (-26, 8, 28), (26, 8, 28)]:
                d.ellipse([cx + (dx - r) * sc * S, cy + (dy - r) * sc * S,
                           cx + (dx + r) * sc * S, cy + (dy + r) * sc * S], fill=INK)
            for dx, dy, r in [(0, -24, 30), (-26, 8, 24), (26, 8, 24)]:
                d.ellipse([cx + (dx - r) * sc * S, cy + (dy - r) * sc * S,
                           cx + (dx + r) * sc * S, cy + (dy + r) * sc * S], fill=(82, 183, 72))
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

def build_moon_sprite():
    w, h = 180, 180
    def draw(d, W2, H2, S):
        d.ellipse([14 * S, 14 * S, W2 - 14 * S, H2 - 14 * S], fill=(214, 222, 232), outline=INK, width=5 * S)
        for cx, cy, r in [(58, 62, 16), (118, 86, 20), (80, 126, 12)]:
            d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=(176, 186, 198), outline=INK, width=3 * S)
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
    w, h = 250, 250
    def draw(d, W2, H2, S):
        cx, cy = W2 // 2, H2 // 2
        d.ellipse([14 * S, 14 * S, W2 - 14 * S, H2 - 14 * S], fill=(255, 140, 26), outline=INK, width=5 * S)
        d.ellipse([36 * S, 36 * S, W2 - 36 * S, H2 - 36 * S], fill=(255, 200, 60))
        d.ellipse([60 * S, 60 * S, W2 - 60 * S, H2 - 60 * S], fill=(10, 12, 18), outline=INK, width=4 * S)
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
        # White foamy crest puffs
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
        # Flame
        d.polygon([(cx - 22 * S, 200 * S), (cx + 22 * S, 200 * S), (cx, 258 * S)], fill=YELLOW, outline=INK, width=4 * S)
        # Fins
        d.polygon([(cx - 38 * S, 155 * S), (cx - 72 * S, 205 * S), (cx - 32 * S, 196 * S)], fill=RED, outline=INK, width=5 * S)
        d.polygon([(cx + 38 * S, 155 * S), (cx + 72 * S, 205 * S), (cx + 32 * S, 196 * S)], fill=RED, outline=INK, width=5 * S)
        # Body
        d.ellipse([cx - 42 * S, 36 * S, cx + 42 * S, 215 * S], fill=WHITE, outline=INK, width=5 * S)
        d.chord([cx - 40 * S, 36 * S, cx + 40 * S, 108 * S], 180, 360, fill=RED, outline=INK, width=5 * S)
        # Window
        d.ellipse([cx - 20 * S, 96 * S, cx + 20 * S, 136 * S], fill=(96, 195, 255), outline=INK, width=5 * S)
    return make_sprite(w, h, draw)

def build_volcano_sprite():
    w, h = 380, 280
    def draw(d, W2, H2, S):
        base_y = H2 - 16 * S
        d.polygon([(W2 // 2 - 48 * S, 58 * S), (W2 // 2 + 48 * S, 58 * S), (W2 - 22 * S, base_y), (22 * S, base_y)],
                  fill=(121, 85, 72), outline=INK, width=6 * S)
        # Glowing lava stream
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

# ================================================================
# LAYOUT POSITIONS (adaptive 9:16 vs 16:9)
# ================================================================
def get_pos(slot):
    if IS_VERT:
        table = {
            "top_left":   (int(W * 0.21), int(H * 0.31)),
            "top_mid":    (int(W * 0.50), int(H * 0.32)),
            "top_right":  (int(W * 0.79), int(H * 0.31)),
            "upper_mid":  (int(W * 0.50), int(H * 0.38)),
            "left":       (int(W * 0.27), int(H * 0.49)),
            "center":     (int(W * 0.50), int(H * 0.47)),
            "right":      (int(W * 0.75), int(H * 0.49)),
            "bottom":     (int(W * 0.50), int(H * 0.62)),
        }
    else:
        table = {
            "top_left":   (int(W * 0.20), int(H * 0.26)),
            "top_mid":    (int(W * 0.50), int(H * 0.26)),
            "top_right":  (int(W * 0.80), int(H * 0.26)),
            "upper_mid":  (int(W * 0.50), int(H * 0.34)),
            "left":       (int(W * 0.24), int(H * 0.50)),
            "center":     (int(W * 0.50), int(H * 0.48)),
            "right":      (int(W * 0.76), int(H * 0.50)),
            "bottom":     (int(W * 0.50), int(H * 0.66)),
        }
    return table.get(slot, table["center"])

def get_pill_pos(slot):
    if IS_VERT:
        table = {
            "top_left":  (int(W * 0.27), int(H * 0.185)),
            "top_right": (int(W * 0.73), int(H * 0.185)),
            "upper_mid": (int(W * 0.50), int(H * 0.240)),
        }
    else:
        table = {
            "top_left":  (int(W * 0.20), int(H * 0.16)),
            "top_right": (int(W * 0.80), int(H * 0.16)),
            "upper_mid": (int(W * 0.50), int(H * 0.22)),
        }
    return table.get(slot, table["top_left"])

# Pre-build common sprites
SPRITE_CACHE = {
    "sun_happy": build_sun_sprite("happy"),
    "sun_angry": build_sun_sprite("angry"),
    "earth_happy": build_earth_sprite("happy"),
    "earth_shocked": build_earth_sprite("shocked"),
    "earth_worried": build_earth_sprite("worried"),
    "earth_dizzy": build_earth_sprite("dizzy"),
    "cloud_happy": build_cloud_sprite("happy"),
    "cloud_storm": build_cloud_sprite("storm"),
    "trees": build_trees_sprite(),
    "water_pool": build_water_pool_sprite(),
    "tsunami_wave": build_tsunami_wave_sprite(),
    "house": build_house_sprite(),
    "brain": build_brain_sprite(),
    "heart": build_heart_sprite(),
    "lungs": build_lungs_sprite(),
    "eye": build_eye_sprite(),
    "clock": build_clock_sprite(),
    "coffee": build_coffee_sprite(),
    "moon": build_moon_sprite(),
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

# ================================================================
# CAPTION CHUNKING (2-4 words per line, yellow active highlight!)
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
    active_chunk = None
    active_idx = -1
    for ch in chunks:
        if ch[0]["start"] - 0.04 <= t <= ch[-1]["end"] + 0.08:
            active_chunk = ch
            for k, wd in enumerate(ch):
                if wd["start"] - 0.02 <= t <= wd["end"] + 0.04:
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
    y = int(H * (0.74 if IS_VERT else 0.84))

    if total_w <= W - 90:
        x = (W - total_w) // 2
        for (txt, is_active), tw in zip(items, widths):
            col = YELLOW if is_active else WHITE
            d.text((x, y), txt, font=FONT_CAP, fill=col, stroke_width=10, stroke_fill=INK)
            x += tw + space_w
    else:
        # Auto-wrap cleanly onto 2 centered lines if a chunk has long words (e.g. EVAPOTRANSPIRATION)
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
# RENDER FULL VIDEO STREAMING STRAIGHT TO FFMPEG (ZERO PNG BLOAT!)
# ================================================================
raw_video_path = f"{WORK_DIR}/toon_video.mp4"
ff_cmd = [
    "ffmpeg", "-y",
    "-f", "rawvideo", "-vcodec", "rawvideo",
    "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
    "-i", "-",
    "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
    raw_video_path,
]
ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

# Pre-cache per-scene backgrounds, header pills, and callout pills
scene_caches = []
for s in scenes:
    bg_img, ground_y = build_backdrop(s["bg"])
    hb = build_pill_sprite(s["header_badge"], "yellow", FONT_HEADER) if s.get("header_badge") else None
    pills_sp = []
    for pl in s.get("pills", []):
        pills_sp.append((pl, build_pill_sprite(pl["text"].upper(), pl.get("color", "white"))))
    extra_sprites = {}
    for p in s.get("props", []):
        if p["type"] == "mountain":
            extra_sprites[id(p)] = build_mountain_sprite(p.get("extra", ""))
        elif p["type"] == "loop_arrow" and p.get("extra"):
            extra_sprites[id(p)] = build_pill_sprite(p["extra"].upper(), "white", FONT_METER_LBL)
    scene_caches.append((bg_img, ground_y, hb, pills_sp, extra_sprites))

preview_thumbs = []
total_frames = int(round(total_dur * FPS))
print(f"Rendering {total_frames} frames ({total_dur:.2f}s @ {FPS}fps, {W}x{H})...")

frame_idx = 0
for s_idx, (sc, (t0, t1), cache) in enumerate(zip(scenes, scene_windows, scene_caches)):
    bg_img, ground_y, hb_sp, pills_sp, extra_sprites = cache
    n_sc_frames = max(1, int(round((t1 - t0) * FPS)))
    mid_local = n_sc_frames // 2

    for lf in range(n_sc_frames):
        t = t0 + lf / FPS
        local_t = t - t0
        frame = bg_img.copy()
        draw = ImageDraw.Draw(frame)

        # 1. Top progress bar
        prog = clamp01(t / max(0.1, total_dur))
        draw.rectangle([0, 0, int(W * prog), 10], fill=YELLOW)

        # 2. Header milestone badge
        if hb_sp is not None:
            sc_pop = ease_out_back(local_t / 0.18)
            paste_centered(frame, hb_sp, W // 2, int(H * (0.115 if IS_VERT else 0.085)), scale=sc_pop)

        # 3. Animated props
        for p in sc.get("props", []):
            et = p.get("enter_time", t0)
            if t < et:
                continue
            pop = ease_out_back((t - et) / 0.22)
            cx, cy = get_pos(p.get("pos", "center"))
            ptype = p["type"]
            mood = p.get("mood", "happy")
            mot = p.get("motion", "bob")
            extra = p.get("extra", "") or ""

            dx, dy, ang, mul = 0.0, 0.0, 0.0, 1.0
            if mot == "bob":
                dy = math.sin(local_t * 3.8) * 10
            elif mot == "float":
                dy = math.sin(local_t * 2.5) * 16
            elif mot == "shake":
                dx = math.sin(local_t * 35.0) * 10
                dy = math.cos(local_t * 29.0) * 6
            elif mot == "rotate":
                # Keep faces (sun/earth) upright with gentle lively rock; spin non-face objects 360!
                ang = (math.sin(local_t * 3.0) * 8.0) if ptype in ("sun", "earth", "cloud") else ((local_t * 28.0) % 360)
            elif mot == "pulse":
                freq = 7.5 if extra == "fast" else 4.0
                mul = 1.0 + 0.08 * math.sin(local_t * freq)
            elif mot == "fly_right":
                dx = clamp01((t - et) / 2.2) * 160
                ang = 12.0
            elif mot == "tilt":
                ang = 14.0 * math.sin(local_t * 3.0)

            if ptype == "mascot":
                blink = ((local_t % 3.2) > 3.05)
                sp = build_mascot_sprite(mood, blink)
                base_y = (ground_y - sp.height // 2 + 18) if (p.get("pos", "center") in ("left", "center", "right") and sc["bg"] not in ("space_void", "body_interior") and mot != "fly_right") else cy
                paste_centered(frame, sp, cx + dx, base_y + dy, scale=pop * mul, angle=ang)
                if mood == "sleeping":
                    z_off = (local_t * 25) % 40
                    draw.text((cx + 55, base_y - 135 - z_off), "Z", font=FONT_PILL, fill=WHITE, stroke_width=5, stroke_fill=INK)
            elif ptype == "house":
                sp = SPRITE_CACHE["house"]
                base_y = (ground_y - sp.height // 2 + 12) if sc["bg"] not in ("space_void", "body_interior") else cy
                paste_centered(frame, sp, cx + dx, base_y + dy, scale=pop * mul, angle=ang)
            elif ptype == "wavy_rise":
                for wx in [-120, -40, 40, 120]:
                    rise = (local_t * 60) % 120
                    pts = []
                    for k in range(10):
                        yy = cy + 80 - k * 18 - rise * 0.5
                        xx = cx + wx + math.sin(k * 0.8 + local_t * 5) * 10
                        pts.append((xx, yy))
                    draw.line(pts, fill=WHITE, width=7, joint="curve")
            elif ptype == "mountain":
                sp = extra_sprites[id(p)]
                paste_centered(frame, sp, cx, ground_y - sp.height // 2 + 12, scale=pop)
            elif ptype == "volcano":
                sp = SPRITE_CACHE["volcano"]
                paste_centered(frame, sp, cx + dx, ground_y - sp.height // 2 + 12, scale=pop * mul)
            elif ptype == "tsunami_wave":
                sp = SPRITE_CACHE["tsunami_wave"]
                surge = math.sin(local_t * 2.5) * 18
                paste_centered(frame, sp, cx + surge, ground_y - sp.height // 2 + 12, scale=pop * mul)
            elif ptype == "trees":
                sp = SPRITE_CACHE["trees"]
                paste_centered(frame, sp, cx + dx, ground_y - sp.height // 2 + 10, scale=pop, angle=ang * 0.4)
            elif ptype == "water_pool":
                sp = SPRITE_CACHE["water_pool"]
                paste_centered(frame, sp, cx + dx, ground_y + 70 + dy * 0.3, scale=pop)
            elif ptype == "loop_arrow":
                paste_centered(frame, SPRITE_CACHE["loop_arrow"], cx, cy, scale=pop, angle=(local_t * 24) % 360)
                if id(p) in extra_sprites:
                    paste_centered(frame, extra_sprites[id(p)], cx, cy, scale=pop)
            elif ptype == "arrow_flow":
                sp = SPRITE_CACHE.get(f"arrow_{extra}", SPRITE_CACHE["arrow_right"])
                step = math.sin(local_t * 5.0) * 14
                ox = step if extra in ("right", "left", "") else 0
                oy = step if extra in ("up", "down") else 0
                paste_centered(frame, sp, cx + ox, cy + oy, scale=pop)
            elif ptype in ("sun", "earth", "cloud"):
                key = f"{ptype}_{mood}"
                sp = SPRITE_CACHE.get(key, SPRITE_CACHE.get(f"{ptype}_happy"))
                paste_centered(frame, sp, cx + dx, cy + dy, scale=pop * mul, angle=ang)
                if ptype == "cloud" and extra in ("rain", "snow"):
                    for dk in range(6):
                        rx = cx - 75 + dk * 30
                        ry = cy + 80 + ((local_t * 190 + dk * 47) % 160)
                        if extra == "rain":
                            draw.ellipse([rx - 5, ry - 9, rx + 5, ry + 9], fill=(56, 165, 245), outline=INK, width=2)
                        else:
                            draw.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], fill=WHITE, outline=INK, width=2)
            else:
                sp = SPRITE_CACHE.get(ptype)
                if sp is not None:
                    hero_boost = 1.50 if p.get("pos") == "center" else 1.25
                    paste_centered(frame, sp, cx + dx, cy + dy, scale=pop * mul * hero_boost, angle=ang)

        # 4. Word-synced pill callout badges
        for pl, sp in pills_sp:
            et = pl.get("enter_time", t0 + 0.3)
            if t >= et:
                sc_pop = ease_out_back((t - et) / 0.18)
                px, py = get_pill_pos(pl.get("pos", "top_left"))
                paste_centered(frame, sp, px, py, scale=sc_pop)

        # 5. Animated progress meter
        meter = sc.get("meter")
        if meter and t >= meter.get("enter_time", t0):
            mt_frac = clamp01((t - meter["enter_time"]) / 1.4)
            cur_val = int(round(meter["from"] + (meter["to"] - meter["from"]) * mt_frac))
            pct = clamp01(cur_val / max(1, max(abs(meter["from"]), abs(meter["to"]), 100)))
            bw = int(W * (0.64 if IS_VERT else 0.42))
            bh = 34
            bx = (W - bw) // 2
            by = int(H * (0.245 if IS_VERT else 0.21))
            lbl_txt = f"{meter['label']}: {cur_val}{meter.get('suffix', '')}"
            draw.text((W // 2, by - 24), lbl_txt, font=FONT_METER_LBL, fill=YELLOW, anchor="mm", stroke_width=5, stroke_fill=INK)
            draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=bh // 2, fill=WHITE, outline=INK, width=4)
            fill_w = max(bh, int(bw * pct))
            draw.rounded_rectangle([bx, by, bx + fill_w, by + bh], radius=bh // 2, fill=(56, 165, 245), outline=INK, width=4)

        # 6. Word-by-word captions
        draw_captions(frame, t)

        rgb = frame.convert("RGB")
        if lf == mid_local:
            preview_thumbs.append(rgb.copy())
        ff_proc.stdin.write(rgb.tobytes())
        frame_idx += 1

    print(f"  Rendered scene {s_idx + 1}/{len(scenes)} ({n_sc_frames} frames)")

ff_proc.stdin.close()
stderr_out = ff_proc.stderr.read().decode(errors="ignore")
if ff_proc.wait() != 0:
    raise RuntimeError(f"FFmpeg rawvideo encode failed:\n{stderr_out[-1200:]}")

# Export visual storyboard grid
out_dir = script_data.get("out_dir", "/tmp/video_out")
os.makedirs(out_dir, exist_ok=True)
cols = 4
rows = math.ceil(len(preview_thumbs) / cols)
tw, th = (270, 480) if IS_VERT else (480, 270)
grid = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (22, 24, 34))
for idx, im in enumerate(preview_thumbs):
    r, c = divmod(idx, cols)
    grid.paste(im.resize((tw, th), Image.LANCZOS), (c * tw + (c + 1) * 8, r * th + (r + 1) * 8))
grid_path = os.path.join(out_dir, "storyboard_preview.jpg")
grid.save(grid_path, quality=92)
print(f"Rendered {frame_idx} frames -> {raw_video_path}")
print(f"Preview grid -> {grid_path}")
