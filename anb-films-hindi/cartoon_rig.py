"""
ANB Films — 2x Supersampled 2D Articulated Cartoon Character & Animated Prop Rig.

Designed for warm Indian rural Kahaniya aesthetics (almond cartoon eyes, dhotis & sarees,
red/blue village turbans, curved short-sleeve silhouettes, audio-synced mouth & blinking,
Chowmein Thela stall with clear chef window, rotating wheels, flames & rising steam).
"""
import math
from PIL import Image, ImageDraw

INK = (26, 20, 18, 255)

CHARACTER_PALETTES = {
    "uncle": {
        "skin": (236, 180, 138, 255),
        "skin_shadow": (212, 152, 112, 255),
        "shirt": (218, 46, 46, 255),
        "shirt_shade": (178, 30, 32, 255),
        "pants": (244, 240, 232, 255),
        "pants_shade": (210, 204, 194, 255),
        "sash": (38, 152, 68, 255),
        "turban": (212, 38, 44, 255),
        "hair": (30, 26, 28, 255),
        "mustache": True,
        "dhoti": True,
        "height_scale": 1.04,
        "width_scale": 1.04,
    },
    "kid_hero": {
        "skin": (240, 188, 146, 255),
        "skin_shadow": (218, 162, 122, 255),
        "shirt": (248, 198, 44, 255),
        "shirt_shade": (216, 162, 24, 255),
        "pants": (46, 116, 208, 255),
        "pants_shade": (32, 88, 168, 255),
        "sash": None,
        "turban": None,
        "hair": (26, 24, 28, 255),
        "mustache": False,
        "blush": True,
        "height_scale": 0.78,
        "width_scale": 0.86,
    },
    "kid_funny": {
        "skin": (242, 192, 152, 255),
        "skin_shadow": (220, 166, 126, 255),
        "shirt": (228, 66, 66, 255),
        "shirt_shade": (188, 44, 44, 255),
        "pants": (106, 74, 52, 255),
        "pants_shade": (80, 52, 36, 255),
        "sash": None,
        "turban": None,
        "hair": (28, 25, 30, 255),
        "mustache": False,
        "blush": True,
        "height_scale": 0.72,
        "width_scale": 1.08,
    },
    "elder_female": {
        "skin": (228, 178, 142, 255),
        "skin_shadow": (202, 150, 116, 255),
        "shirt": (236, 208, 174, 255),
        "shirt_shade": (206, 174, 140, 255),
        "pants": (184, 46, 68, 255),
        "pants_shade": (146, 30, 48, 255),
        "sash": (184, 46, 68, 255),
        "turban": None,
        "hair": (212, 214, 222, 255),
        "mustache": False,
        "saree": True,
        "bun": True,
        "height_scale": 0.94,
        "width_scale": 0.96,
    },
    "villager_a": {
        "skin": (232, 176, 134, 255),
        "skin_shadow": (208, 150, 110, 255),
        "shirt": (104, 46, 152, 255),
        "shirt_shade": (78, 32, 118, 255),
        "pants": (244, 240, 232, 255),
        "pants_shade": (212, 206, 196, 255),
        "sash": None,
        "turban": (32, 152, 212, 255),
        "hair": (26, 24, 28, 255),
        "mustache": True,
        "dhoti": True,
        "height_scale": 1.0,
        "width_scale": 0.98,
    },
    "villager_b": {
        "skin": (236, 182, 142, 255),
        "skin_shadow": (212, 156, 116, 255),
        "shirt": (46, 108, 212, 255),
        "shirt_shade": (32, 82, 176, 255),
        "pants": (118, 122, 132, 255),
        "pants_shade": (88, 92, 102, 255),
        "sash": None,
        "turban": None,
        "hair": (28, 26, 30, 255),
        "mustache": True,
        "height_scale": 0.96,
        "width_scale": 1.14,
    },
}


def _rot_pt(ox, oy, dx, dy, deg):
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (ox + dx * c - dy * s, oy + dx * s + dy * c)


def _draw_capsule(draw, p1, p2, radius, fill, outline=INK, width=4):
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * radius, dx / ln * radius
    poly = [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]
    draw.ellipse([x1 - radius, y1 - radius, x1 + radius, y1 + radius], fill=fill, outline=outline, width=width)
    draw.ellipse([x2 - radius, y2 - radius, x2 + radius, y2 + radius], fill=fill, outline=outline, width=width)
    draw.polygon(poly, fill=fill)
    draw.line([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny)], fill=outline, width=width)
    draw.line([(x1 - nx, y1 - ny), (x2 - nx, y2 - ny)], fill=outline, width=width)


def _draw_mouth(draw, mx, my, mouth_level, mood="happy"):
    if mood == "sleeping":
        draw.arc([mx - 12, my - 5, mx + 12, my + 7], start=15, end=165, fill=INK, width=4)
        return
    if mouth_level < 0.14:
        if mood in ("worried", "sad"):
            draw.arc([mx - 14, my + 1, mx + 14, my + 14], start=195, end=345, fill=INK, width=4)
        else:
            draw.arc([mx - 16, my - 8, mx + 16, my + 10], start=15, end=165, fill=INK, width=4)
        return

    open_h = int(7 + 16 * min(1.0, mouth_level))
    open_w = int(14 + 8 * min(1.0, mouth_level))
    draw.ellipse([mx - open_w, my - open_h // 2, mx + open_w, my + open_h], fill=(138, 24, 34, 255), outline=INK, width=4)
    draw.chord([mx - open_w + 4, my - open_h // 2 + 2, mx + open_w - 4, my + open_h // 2], start=180, end=360, fill=(255, 255, 255, 255))
    if open_h >= 14:
        draw.chord([mx - open_w + 5, my + 2, mx + open_w - 5, my + open_h - 1], start=0, end=180, fill=(238, 108, 122, 255))


def _draw_character_head(d, hx, hy, pal, mouth_level=0.0, is_blink=False, speaking=False, mood="happy"):
    """Draw shared Indian cartoon head, ears, hair/turban, eyes, mouth, and mustache."""
    d.ellipse([hx - 64, hy - 8, hx - 44, hy + 20], fill=pal["skin_shadow"], outline=INK, width=4)
    d.ellipse([hx + 44, hy - 8, hx + 64, hy + 20], fill=pal["skin_shadow"], outline=INK, width=4)
    if pal.get("bun"):
        d.ellipse([hx - 68, hy - 28, hx - 30, hy + 10], fill=pal["hair"], outline=INK, width=4)
    d.ellipse([hx - 54, hy - 56, hx + 54, hy + 54], fill=pal["skin"], outline=INK, width=5)

    if pal.get("blush"):
        d.ellipse([hx - 40, hy + 12, hx - 20, hy + 24], fill=(246, 146, 146, 140))
        d.ellipse([hx + 22, hy + 12, hx + 42, hy + 24], fill=(246, 146, 146, 140))

    if pal.get("turban"):
        tc = pal["turban"]
        d.chord([hx - 60, hy - 82, hx + 60, hy - 10], start=175, end=365, fill=tc, outline=INK, width=5)
        d.arc([hx - 48, hy - 66, hx + 46, hy - 22], start=190, end=350, fill=INK, width=3)
        d.arc([hx - 38, hy - 78, hx + 36, hy - 34], start=190, end=350, fill=INK, width=3)
    else:
        d.chord([hx - 56, hy - 68, hx + 56, hy - 10], start=180, end=360, fill=pal["hair"], outline=INK, width=5)

    brow_lift = -4 if (speaking or mood == "excited") else (3 if mood == "worried" else 0)
    look_off = 3.0
    d.arc([hx - 38 + look_off, hy - 26 + brow_lift, hx - 6 + look_off, hy - 12 + brow_lift], start=190, end=350, fill=pal["hair"], width=5)
    d.arc([hx + 6 + look_off, hy - 26 + brow_lift, hx + 38 + look_off, hy - 12 + brow_lift], start=190, end=350, fill=pal["hair"], width=5)

    _draw_eye(d, int(hx - 21 + look_off), hy - 4, blink=is_blink, look_x=2.5, mood=mood)
    _draw_eye(d, int(hx + 21 + look_off), hy - 4, blink=is_blink, look_x=2.5, mood=mood)
    d.arc([hx - 4 + look_off, hy + 5, hx + 8 + look_off, hy + 18], start=290, end=90, fill=INK, width=3)

    my = hy + 30
    _draw_mouth(d, int(hx + look_off), my, mouth_level, mood=mood)
    if pal.get("mustache"):
        mc = pal["hair"]
        mx = hx + look_off
        d.chord([mx - 24, my - 13, mx + 2, my - 1], start=175, end=365, fill=mc, outline=INK, width=3)
        d.chord([mx - 2, my - 13, mx + 24, my - 1], start=175, end=365, fill=mc, outline=INK, width=3)


def render_speaker_portrait(char_key, t, mouth_level=0.0, size=116, border_rgb=(255, 201, 60)):
    """Render an audio-synced talking/blinking circular portrait medallion for full-screen scenes."""
    pal = CHARACTER_PALETTES.get(char_key, CHARACTER_PALETTES["kid_hero"])
    cw, ch = 220, 220
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    cx, cy = cw // 2, ch // 2
    d.ellipse([6, 6, cw - 6, ch - 6], fill=(24, 30, 52, 235), outline=(*border_rgb, 255), width=8)
    d.ellipse([16, 16, cw - 16, ch - 16], fill=(42, 62, 108, 220))

    bob_y = math.sin(t * 5.2) * -3.0
    is_blink = ((t + (hash(char_key) % 7) * 0.41) % 3.4) < 0.14
    d.rounded_rectangle([cx - 50, 152 + bob_y, cx + 50, 212], radius=22, fill=pal["shirt"], outline=INK, width=4)
    if pal.get("sash"):
        d.rectangle([cx - 26, 152 + bob_y, cx - 10, 210], fill=pal["sash"], outline=INK, width=2)
    d.rounded_rectangle([cx - 14, 134 + bob_y, cx + 14, 164 + bob_y], radius=8, fill=pal["skin_shadow"], outline=INK, width=4)
    _draw_character_head(d, cx, int(104 + bob_y), pal, mouth_level=mouth_level, is_blink=is_blink, speaking=True)

    # Mask cleanly to circular outer badge
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).ellipse([6, 6, cw - 6, ch - 6], fill=255)
    im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", (cw, ch), 0), mask))
    return im.resize((size, size), Image.Resampling.LANCZOS)


def _draw_eye(draw, ex, ey, blink=False, look_x=2.0, mood="happy"):
    # Warm Indian-cartoon almond oval eye with smaller natural iris & soft upper eyelid
    if blink or mood == "sleeping":
        draw.arc([ex - 15, ey - 6, ex + 15, ey + 9], start=12, end=168, fill=INK, width=4)
        return
    draw.ellipse([ex - 16, ey - 11, ex + 16, ey + 11], fill=(255, 255, 255, 255), outline=INK, width=4)
    px = ex + look_x
    draw.ellipse([px - 7, ey - 7, px + 7, ey + 7], fill=(42, 26, 20, 255))
    draw.ellipse([px - 3, ey - 4, px + 1, ey], fill=(255, 255, 255, 255))


def render_character_sprite(
    char_key,
    t,
    mouth_level=0.0,
    pose="talk",
    facing=1,
    speaking=False,
    mood="happy",
    target_height=290,
):
    """Render an articulated, blinking, lip-synced 2D Indian character sprite as crisp RGBA."""
    pal = CHARACTER_PALETTES.get(char_key, CHARACTER_PALETTES["villager_a"])
    sc_h = int(round(target_height * pal["height_scale"]))
    cw, ch = 380, 560
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    cx = cw // 2
    stride_phase = math.sin(t * 7.5) if pose in ("walk", "push_cart") else 0.0
    bob_y = abs(stride_phase) * -7.0 if pose in ("walk", "push_cart") else (math.sin(t * 4.5) * -3.5 if speaking else math.sin(t * 2.0) * -2.0)

    blink_mod = (t + (hash(char_key) % 7) * 0.41) % 3.4
    is_blink = blink_mod < 0.14

    hip_y = int(342 + bob_y)
    sh_y = int(206 + bob_y)
    tw = int(50 * pal["width_scale"])

    # --- Legs / Flowing Dhoti / Saree Skirt ---
    l_leg_ang = -15 * stride_phase if pose in ("walk", "push_cart") else -3
    r_leg_ang = 15 * stride_phase if pose in ("walk", "push_cart") else 3
    if pal.get("saree"):
        # Flowing saree skirt + ankle feet
        sway_s = 6 * stride_phase
        d.polygon([
            (cx - tw + 4, hip_y),
            (cx + tw - 4, hip_y),
            (cx + tw + 18 + sway_s, hip_y + 132),
            (cx - tw - 16 + sway_s, hip_y + 132),
        ], fill=pal["pants"], outline=INK, width=5)
        for fx in (cx - 18, cx + 18):
            d.ellipse([fx - 12, hip_y + 128, fx + 18, hip_y + 146], fill=(82, 46, 26, 255), outline=INK, width=4)
    elif pal.get("dhoti"):
        # Draped dhoti folds over knees + bare calves & village chappals
        for lx_off, ang in ((-20, l_leg_ang), (20, r_leg_ang)):
            hip = (cx + lx_off, hip_y)
            knee = _rot_pt(hip[0], hip[1], 0, 82, ang)
            foot = _rot_pt(knee[0], knee[1], 0, 56, ang * 0.6)
            _draw_capsule(d, hip, knee, 22, pal["pants"], width=4)
            _draw_capsule(d, knee, foot, 12, pal["skin_shadow"], width=4)
            fx, fy = foot
            d.ellipse([fx - 12, fy - 4, fx + 20, fy + 14], fill=(84, 48, 26, 255), outline=INK, width=4)
    else:
        for lx_off, ang in ((-18, l_leg_ang), (18, r_leg_ang)):
            hip = (cx + lx_off, hip_y)
            knee = _rot_pt(hip[0], hip[1], 0, 62, ang)
            foot = _rot_pt(knee[0], knee[1], 0, 74, ang * 0.6)
            _draw_capsule(d, hip, knee, 16, pal["pants"], width=4)
            _draw_capsule(d, knee, foot, 12, pal["skin_shadow"], width=4)
            fx, fy = foot
            d.ellipse([fx - 12, fy - 4, fx + 20, fy + 14], fill=(76, 44, 24, 255), outline=INK, width=4)

    # Helper to draw an arm cleanly (+5 deg = left/back, -5 deg = right/forward relative to character facing +X)
    def draw_arm(sh_pt, upper_deg, fore_deg, sleeve_col, skin_col):
        el = _rot_pt(sh_pt[0], sh_pt[1], 0, 52, upper_deg)
        hd = _rot_pt(el[0], el[1], 0, 48, fore_deg)
        _draw_capsule(d, sh_pt, el, 14, sleeve_col, width=4)
        _draw_capsule(d, el, hd, 11, skin_col, width=4)
        d.ellipse([hd[0] - 12, hd[1] - 12, hd[0] + 12, hd[1] + 12], fill=skin_col, outline=INK, width=4)
        return hd

    # Back shoulder (viewer-left side when facing +X)
    l_sh = (cx - tw + 4, sh_y + 12)
    r_sh = (cx + tw - 4, sh_y + 12)

    if pose == "sleep":
        draw_arm(l_sh, 8, 4, pal["shirt_shade"], pal["skin_shadow"])
    elif pose in ("eat", "push_cart", "cook_stir"):
        draw_arm(l_sh, 24, 12, pal["shirt_shade"], pal["skin_shadow"])
    elif pose == "walk":
        draw_arm(l_sh, max(4, 24 * stride_phase), max(2, 16 * stride_phase), pal["shirt_shade"], pal["skin_shadow"])
    else:
        sw = 6 + (math.sin(t * 4.8) * 6 if speaking else math.sin(t * 1.8) * 3)
        draw_arm(l_sh, 22 + sw, 14 + sw * 0.5, pal["shirt_shade"], pal["skin_shadow"])

    # --- Torso (Rounded Indian Kurta/Blouse + Collar + Pallu/Sash) ---
    d.rounded_rectangle([cx - tw, sh_y, cx + tw, hip_y + 16], radius=24, fill=pal["shirt"], outline=INK, width=5)
    d.line([(cx + 8, sh_y + 8), (cx + 8, sh_y + 62)], fill=pal["shirt_shade"], width=4)
    if pal.get("saree"):
        d.polygon([
            (cx - tw + 6, sh_y + 2),
            (cx - tw + 34, sh_y + 2),
            (cx + tw - 4, hip_y + 10),
            (cx + tw - 32, hip_y + 10),
        ], fill=pal["pants"], outline=INK, width=4)
    if pal.get("sash"):
        d.rounded_rectangle([cx - tw - 2, hip_y - 24, cx + tw + 2, hip_y + 2], radius=8, fill=pal["sash"], outline=INK, width=4)

    # --- Forward-Facing Arms & Props ---
    if pose == "sleep":
        draw_arm(r_sh, -6, -2, pal["shirt"], pal["skin"])
    elif pose == "eat":
        # Extended forward arm holds steel plate out cleanly; other forearm gently lifts noodles to mouth
        plate_hand = draw_arm(r_sh, -48, -86, pal["shirt"], pal["skin"])
        px, py = plate_hand[0] + 32, plate_hand[1] - 4
        d.ellipse([px - 44, py - 10, px + 44, py + 15], fill=(214, 220, 228, 255), outline=INK, width=4)
        d.chord([px - 36, py - 24, px + 36, py + 6], start=180, end=360, fill=(238, 178, 52, 255), outline=INK, width=3)
        d.ellipse([px - 18, py - 18, px - 6, py - 10], fill=(42, 168, 62, 255))
        d.ellipse([px + 8, py - 17, px + 20, py - 9], fill=(224, 62, 42, 255))
        eat_cyc = 0.5 * (1.0 + math.sin(t * 4.6))
        draw_arm((cx - 8, sh_y + 22), -14 - 16 * eat_cyc, -138 - 22 * eat_cyc, pal["shirt"], pal["skin"])
    elif pose == "push_cart":
        draw_arm(r_sh, -64, -92, pal["shirt"], pal["skin"])
    elif pose == "cook_stir":
        stir_wobble = math.sin(t * 7.2) * 16
        r_hd = draw_arm(r_sh, -44 + stir_wobble * 0.35, -82 + stir_wobble, pal["shirt"], pal["skin"])
        sp_end = _rot_pt(r_hd[0], r_hd[1], 52, 18, stir_wobble)
        d.line([r_hd, sp_end], fill=(176, 182, 192, 255), width=6)
    elif pose == "wave":
        wave_a = math.sin(t * 8.0) * 22
        draw_arm(r_sh, -110, -148 + wave_a, pal["shirt"], pal["skin"])
    elif pose == "walk":
        draw_arm(r_sh, min(-4, -24 * stride_phase), min(-2, -16 * stride_phase), pal["shirt"], pal["skin"])
    else:
        talk_swing = math.sin(t * 6.4) * 18 if speaking else math.sin(t * 2.0) * 4
        draw_arm(r_sh, -24 + talk_swing * 0.4, -68 + talk_swing, pal["shirt"], pal["skin"])

    # --- Neck & Head ---
    head_tilt = math.sin(t * 5.0) * 3.5 if speaking else math.sin(t * 2.0) * 1.2
    hx, hy = cx, int(134 + bob_y + abs(head_tilt) * 0.4)
    d.rounded_rectangle([hx - 15, hy + 38, hx + 15, sh_y + 12], radius=8, fill=pal["skin_shadow"], outline=INK, width=4)
    _draw_character_head(d, hx, hy, pal, mouth_level=mouth_level, is_blink=is_blink, speaking=speaking, mood=mood)

    if pose == "sleep":
        im = im.rotate(90, resample=Image.Resampling.BICUBIC, expand=True)
    elif facing == -1:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    bbox = im.getbbox()
    if bbox:
        im = im.crop((max(0, bbox[0] - 4), max(0, bbox[1] - 4), min(im.width, bbox[2] + 4), min(im.height, bbox[3] + 4)))
    if pose == "sleep":
        out_w = sc_h
        out_h = max(2, int(round(im.height * (out_w / max(1, im.width)))))
        return im.resize((out_w, out_h), Image.Resampling.LANCZOS)
    out_w = max(2, int(round(im.width * (sc_h / max(1, im.height)))))
    return im.resize((out_w, sc_h), Image.Resampling.LANCZOS)


def render_chowmein_thela_sprite(t, wheel_angle_deg=0.0, cooking=True, sign_banner=None, target_width=520):
    """Render an animated Indian street Chowmein Thela stall with tall open chef window."""
    cw, ch = 760, 700
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # Tall canopy poles leaving a wide open frame for the vendor's head & turban above counter!
    d.line([(92, 410), (52, 134)], fill=(116, 68, 28, 255), width=16)
    d.line([(668, 410), (708, 134)], fill=(116, 68, 28, 255), width=16)
    d.line([(92, 410), (52, 134)], fill=INK, width=3)
    d.line([(668, 410), (708, 134)], fill=INK, width=3)

    # Two spinning spoked cart wheels
    wheel_r = 76
    for wx in (270, 500):
        wy = 604
        d.ellipse([wx - wheel_r, wy - wheel_r, wx + wheel_r, wy + wheel_r], outline=INK, width=14)
        d.ellipse([wx - wheel_r + 6, wy - wheel_r + 6, wx + wheel_r - 6, wy + wheel_r - 6], outline=(58, 62, 70, 255), width=6)
        for k in range(8):
            ang = wheel_angle_deg + k * 45
            pt = _rot_pt(wx, wy, wheel_r - 8, 0, ang)
            d.line([(wx, wy), pt], fill=(42, 46, 54, 255), width=5)
        d.ellipse([wx - 12, wy - 12, wx + 12, wy + 12], fill=(168, 174, 184, 255), outline=INK, width=4)

    # Counter deck & front chowmein signboard
    d.rounded_rectangle([62, 410, 698, 440], radius=8, fill=(176, 108, 42, 255), outline=INK, width=5)
    d.rectangle([88, 440, 672, 556], fill=(24, 98, 212, 255), outline=INK, width=5)
    if sign_banner is not None:
        sb = sign_banner.resize((570, 104), Image.Resampling.LANCZOS)
        im.paste(sb, (95, 446), sb)
    else:
        d.ellipse([315, 448, 445, 548], fill=(255, 255, 255, 255), outline=INK, width=4)
        d.ellipse([325, 456, 435, 538], fill=(238, 182, 52, 255), outline=INK, width=3)

    # Countertop props: Steel Patila, Sauce bottles, Steel plates, Blue stove, Black Wok & Rising Steam
    d.rounded_rectangle([142, 366, 256, 412], radius=10, fill=(214, 220, 228, 255), outline=INK, width=4)
    d.rectangle([136, 356, 262, 370], fill=(234, 238, 244, 255), outline=INK, width=4)
    d.rounded_rectangle([514, 340, 534, 410], radius=6, fill=(224, 42, 38, 255), outline=INK, width=3)
    d.rounded_rectangle([540, 342, 560, 410], radius=6, fill=(52, 168, 64, 255), outline=INK, width=3)
    for st_y in range(394, 410, 5):
        d.rectangle([576, st_y, 634, st_y + 4], fill=(212, 218, 226, 255), outline=INK, width=2)

    d.rectangle([346, 374, 494, 410], fill=(42, 114, 206, 255), outline=INK, width=4)
    if cooking:
        flick = math.sin(t * 22.0) * 5
        for fx in range(374, 470, 16):
            d.polygon([(fx - 7, 376), (fx + 7, 376), (fx, int(352 - flick))], fill=(46, 188, 255, 255))
            d.polygon([(fx - 4, 376), (fx + 4, 376), (fx, int(360 - flick * 0.6))], fill=(255, 232, 130, 255))
    d.chord([332, 304, 508, 384], start=0, end=180, fill=(38, 42, 48, 255), outline=INK, width=5)
    d.ellipse([334, 332, 506, 358], fill=(242, 186, 56, 255), outline=INK, width=4)

    if cooking:
        for s_k in range(5):
            phase = (t * 0.9 + s_k * 0.22) % 1.0
            sx = 368 + s_k * 24 + int(math.sin(t * 4.5 + s_k) * 10)
            sy = int(328 - phase * 95)
            alpha = int(165 * math.sin(math.pi * phase))
            d.ellipse([sx - 12, sy - 10, sx + 12, sy + 10], fill=(255, 255, 255, alpha))

    sway = math.sin(t * 2.5) * 3
    canopy_pts = [(32, int(146 + sway)), (380, int(24 + sway * 0.5)), (728, int(146 - sway)), (688, 164), (72, 164)]
    d.polygon(canopy_pts, fill=(38, 86, 184, 255), outline=INK, width=5)
    for rib_x in (176, 380, 584):
        d.line([(380, int(26 + sway * 0.5)), (rib_x, 164)], fill=(24, 62, 146, 255), width=4)

    out_h = max(2, int(round(ch * (target_width / cw))))
    return im.resize((target_width, out_h), Image.Resampling.LANCZOS)


def render_bicycle_sprite(wheel_angle_deg=0.0, tilted_deg=0.0, target_width=240):
    cw, ch = 360, 260
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = 46
    for wx in (86, 262):
        wy = 192
        d.ellipse([wx - r, wy - r, wx + r, wy + r], outline=INK, width=9)
        for k in range(6):
            pt = _rot_pt(wx, wy, r - 6, 0, wheel_angle_deg + k * 60)
            d.line([(wx, wy), pt], fill=(70, 74, 82, 255), width=3)
    d.line([(86, 192), (168, 192), (228, 128), (132, 128), (86, 192)], fill=(198, 42, 42, 255), width=7)
    d.line([(168, 192), (128, 108)], fill=(198, 42, 42, 255), width=7)
    d.line([(262, 192), (222, 100), (242, 92)], fill=(180, 186, 196, 255), width=7)
    d.rounded_rectangle([108, 96, 146, 112], radius=5, fill=(46, 36, 28, 255), outline=INK, width=3)
    d.rounded_rectangle([54, 112, 120, 152], radius=8, fill=(184, 134, 68, 255), outline=INK, width=4)
    for tx, ty in ((70, 108), (88, 104), (104, 108)):
        d.ellipse([tx - 10, ty - 8, tx + 10, ty + 8], fill=(224, 42, 38, 255), outline=INK, width=2)
    if tilted_deg:
        im = im.rotate(tilted_deg, resample=Image.Resampling.BICUBIC, expand=True)
    out_h = max(2, int(round(im.height * (target_width / max(1, im.width)))))
    return im.resize((target_width, out_h), Image.Resampling.LANCZOS)


def render_charpai_cot(target_width=460):
    cw, ch = 520, 220
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for lx in (44, 456):
        d.rounded_rectangle([lx, 116, lx + 20, 210], radius=5, fill=(96, 56, 28, 255), outline=INK, width=4)
    d.rounded_rectangle([24, 92, 496, 128], radius=10, fill=(142, 92, 46, 255), outline=INK, width=5)
    d.rounded_rectangle([38, 82, 482, 104], radius=12, fill=(176, 148, 104, 255), outline=INK, width=4)
    d.rounded_rectangle([42, 54, 136, 94], radius=16, fill=(146, 46, 58, 255), outline=INK, width=4)
    out_h = max(2, int(round(ch * (target_width / cw))))
    return im.resize((target_width, out_h), Image.Resampling.LANCZOS)
