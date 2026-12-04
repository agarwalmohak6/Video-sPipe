"""
ANB Films — Live Animated 16:9 2D Cartoon Renderer (24fps).

Features:
  - Parallel CPU scene workers rendering audio-synced character lip-sync, eye blinks,
    walking strides, rotating cart/bicycle wheels, flickering stove flames & rising steam
  - Single-session Chrome/Playwright rendering for Devanagari subtitles, Cart Signboard,
    Kahaniya-style Thumbnail, and ANB Films Intro / Outro cards
  - Ground shadows, dual-depth monsoon rain + sparkles overlays, and stream-copy concat
"""
import base64
import concurrent.futures
import html as html_lib
import json
import math
import os
import random
import shutil
import subprocess
from PIL import Image, ImageDraw

import cartoon_rig as rig

FPS = 24
SPEAKER_ACCENTS = {
    "narrator":     {"label": "", "border": "#FFC93C", "rgb": (255, 201, 60), "badge_bg": "#FFD447", "badge_fg": "#241608"},
    "kid_hero":     {"label": "चिंटू", "border": "#38B6FF", "rgb": (56, 182, 255), "badge_bg": "#38B6FF", "badge_fg": "#071E30"},
    "kid_funny":    {"label": "बब्लू", "border": "#FF6B6B", "rgb": (255, 107, 107), "badge_bg": "#FF6B6B", "badge_fg": "#2C0707"},
    "uncle":        {"label": "राजू चाचा", "border": "#FF9F1C", "rgb": (255, 159, 28), "badge_bg": "#FF9F1C", "badge_fg": "#2B1402"},
    "elder_female": {"label": "दादी माँ", "border": "#C792EA", "rgb": (199, 146, 234), "badge_bg": "#C792EA", "badge_fg": "#210B33"},
}

AMBIENCE_PALETTES = {
    "rain": ((34, 52, 86), (72, 102, 146)),
    "kitchen_sizzle": ((78, 42, 24), (176, 104, 48)),
    "sunset": ((124, 62, 102), (244, 168, 92)),
    "mela_night": ((22, 26, 68), (64, 52, 128)),
    "village_day": ((58, 152, 232), (168, 224, 255)),
}


def _data_uri(path, mime):
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _launch_chrome(pw):
    candidates = [
        {"channel": "chrome", "headless": True, "args": ["--no-sandbox", "--disable-gpu"]},
        {"executable_path": "/usr/bin/google-chrome", "headless": True, "args": ["--no-sandbox", "--disable-gpu"]},
        {"executable_path": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "headless": True, "args": ["--no-sandbox"]},
        {"headless": True, "args": ["--no-sandbox"]},
    ]
    last_err = None
    for kw in candidates:
        exe = kw.get("executable_path")
        if exe and not os.path.exists(exe):
            continue
        try:
            return pw.chromium.launch(**kw)
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Could not launch headless Chrome/Chromium: {last_err}")


def _make_fallback_scene_image(sc, out_path, width=1344, height=768):
    """Rich layered Indian village fallback (cottages, peepal tree, lantern, path) for offline/smoke tests."""
    amb = sc.get("ambience", "village_day")
    c_top, c_bot = AMBIENCE_PALETTES.get(amb, AMBIENCE_PALETTES["village_day"])
    im = Image.new("RGB", (width, height))
    d = ImageDraw.Draw(im)
    for y in range(height):
        frac = y / max(1, height - 1)
        col = tuple(int(c_top[k] * (1 - frac) + c_bot[k] * frac) for k in range(3))
        d.line([(0, y), (width, y)], fill=col)

    ink = (28, 22, 18)
    # Distant misty hills & trees
    d.ellipse([-180, int(height * 0.52), int(width * 0.62), int(height * 0.96)], fill=(54, 118, 64))
    d.ellipse([int(width * 0.35), int(height * 0.50), width + 200, int(height * 0.96)], fill=(42, 98, 52))

    # Spreading Peepal/Banyan tree behind village square
    tx, ty = int(width * 0.58), int(height * 0.42)
    d.rectangle([tx - 24, ty, tx + 24, int(height * 0.72)], fill=(96, 62, 34), outline=ink, width=3)
    for rx in (-60, -25, 32, 65):
        d.line([(tx + rx, ty + 20), (tx + rx + 4, int(height * 0.68))], fill=(82, 54, 30), width=4)
    for ox, oy, rad in ((-90, 0, 95), (0, -35, 115), (95, 5, 92), (-40, -60, 82), (48, -58, 80)):
        d.ellipse([tx + ox - rad, ty + oy - rad * 0.68, tx + ox + rad, ty + oy + rad * 0.68], fill=(38, 122, 54), outline=ink, width=3)

    # Village terracotta-roof mud-brick cottage with lit doorway/window
    hx0, hy0, hx1, hy1 = int(width * 0.06), int(height * 0.46), int(width * 0.36), int(height * 0.74)
    d.rectangle([hx0, hy0, hx1, hy1], fill=(208, 174, 126), outline=ink, width=4)
    d.polygon([(hx0 - 24, hy0 + 6), ((hx0 + hx1) // 2, hy0 - 92), (hx1 + 24, hy0 + 6)], fill=(178, 72, 46), outline=ink, width=4)
    d.rectangle([hx0 + 48, hy0 + 48, hx0 + 132, hy1], fill=(42, 118, 178), outline=ink, width=4)
    d.rectangle([hx1 - 128, hy0 + 52, hx1 - 54, hy0 + 124], fill=(255, 214, 112), outline=ink, width=4)

    # Dirt lane & grass verge
    d.rectangle([0, int(height * 0.72), width, height], fill=(116, 94, 68))
    d.rectangle([0, int(height * 0.72), width, int(height * 0.75)], fill=(78, 126, 62))
    if sc.get("weather") == "rain" or amb == "rain":
        for px, py, rx in ((320, 620, 76), (780, 650, 96), (1050, 608, 68)):
            d.ellipse([px - rx, py - 14, px + rx, py + 14], fill=(92, 134, 178), outline=(146, 184, 218), width=2)
    im.save(out_path, quality=92)


def _render_ui_pack_via_chrome(story_data, subtitles, assets_dir, render_dir, hero_bg_path, width, height):
    """Render Thumbnail, Intro, Outro, Cart Signboard & all Hindi Captions in 1 Chrome session."""
    from playwright.sync_api import sync_playwright

    font_path = os.path.join(assets_dir, "fonts", "Baloo2-ExtraBold.ttf")
    logo_path = os.path.join(assets_dir, "logo.png")
    font_uri = _data_uri(font_path, "font/ttf")
    logo_uri = _data_uri(logo_path, "image/png")
    hero_mime = "image/png" if hero_bg_path.lower().endswith(".png") else "image/jpeg"
    hero_uri = _data_uri(hero_bg_path, hero_mime)

    cap_dir = os.path.join(render_dir, "captions")
    os.makedirs(cap_dir, exist_ok=True)
    sp_names = story_data.get("speaker_names") or {}

    thumb_raw = (story_data.get("thumb_title_hi") or "प्यारी गाँव की कहानी!").strip()
    t_words = thumb_raw.split()
    split_at = 2 if len(t_words) >= 4 else (1 if len(t_words) >= 2 else len(t_words))
    hi_black = html_lib.escape(" ".join(t_words[:split_at]))
    hi_red = html_lib.escape(" ".join(t_words[split_at:]))
    ep_title = html_lib.escape(story_data.get("title", "ANB Films Hindi Story").split("|")[0].strip())

    thumb_path = os.path.join(render_dir, "thumbnail.png")
    intro_path = os.path.join(render_dir, "intro_card.png")
    outro_path = os.path.join(render_dir, "outro_card.png")
    banner_path = os.path.join(render_dir, "thela_banner.png")

    scale_f = width / 1280.0
    thumb_fs = int(round((58 if len(thumb_raw) > 24 else 66) * scale_f))
    cap_fs = int(round(32 * scale_f))

    base_css = f"""
    @font-face {{
      font-family: "Baloo2";
      src: url("{font_uri}") format("truetype");
      font-weight: 400 800;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: "Baloo2", "Noto Sans Devanagari", sans-serif; overflow: hidden; }}
    """

    with sync_playwright() as pw:
        browser = _launch_chrome(pw)
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)

        # 1. Kahaniya-style Thumbnail
        red_span = f' <span class="red">{hi_red}</span>' if hi_red else ""
        page.set_content(f"""<!DOCTYPE html><html><head><style>{base_css}
        .wrap {{ position: relative; width: {width}px; height: {height}px;
                 background: url("{hero_uri}") center/cover no-repeat; }}
        .topglow {{ position: absolute; top: 0; left: 0; width: 100%; height: {int(height*0.26)}px;
                    background: linear-gradient(180deg, rgba(255,255,255,0.95) 0%, rgba(255,255,255,0.82) 54%, rgba(255,255,255,0) 100%);
                    -webkit-mask-image: linear-gradient(90deg, transparent 22%, black 46%, black 100%);
                    mask-image: linear-gradient(90deg, transparent 22%, black 46%, black 100%);
                    pointer-events: none; }}
        .badge {{ position: absolute; top: {int(16*scale_f)}px; left: {int(18*scale_f)}px;
                  width: {int(108*scale_f)}px; height: {int(108*scale_f)}px;
                  filter: drop-shadow(0 6px 12px rgba(0,0,0,0.65)); }}
        .toptitle {{ position: absolute; top: {int(16*scale_f)}px; right: {int(24*scale_f)}px;
                     max-width: {int(width*0.76)}px; text-align: right; font-weight: 800;
                     font-size: {thumb_fs}px; line-height: 1.14; color: #111111;
                     text-shadow: 0 0 18px #FFF, 0 0 10px #FFF, 2px 2px 0 rgba(255,255,255,0.95), -2px -2px 0 rgba(255,255,255,0.95); }}
        .toptitle .red {{ color: #DC1414; }}
        </style></head><body><div class="wrap"><div class="topglow"></div>
        <img class="badge" src="{logo_uri}" />
        <div class="toptitle">{hi_black}{red_span}</div>
        </div></body></html>""")
        page.screenshot(path=thumb_path)

        # 2. Intro Card
        page.set_content(f"""<!DOCTYPE html><html><head><style>{base_css}
        .wrap {{ position: relative; width: {width}px; height: {height}px;
                 background: radial-gradient(circle at 50% 42%, #243C78 0%, #0E1733 78%);
                 display: flex; flex-direction: column; align-items: center; justify-content: center; gap: {int(20*scale_f)}px; }}
        .logo {{ width: {int(260*scale_f)}px; height: {int(260*scale_f)}px; filter: drop-shadow(0 12px 24px rgba(0,0,0,0.5)); }}
        .pres {{ color: #AEE2FF; font-weight: 700; font-size: {int(26*scale_f)}px; letter-spacing: 2px; text-transform: uppercase; }}
        .title {{ max-width: {int(width*0.84)}px; text-align: center; color: #FFD94A; font-weight: 800;
                  font-size: {int(48*scale_f)}px; line-height: 1.3; text-shadow: 0 {int(4*scale_f)}px 0 #1B0F02; }}
        </style></head><body><div class="wrap">
        <img class="logo" src="{logo_uri}" />
        <div class="pres">ANB Films Presents</div>
        <div class="title">{ep_title}</div>
        </div></body></html>""")
        page.screenshot(path=intro_path)

        # 3. Outro Card
        page.set_content(f"""<!DOCTYPE html><html><head><style>{base_css}
        .wrap {{ position: relative; width: {width}px; height: {height}px;
                 background: radial-gradient(circle at 50% 45%, #2B2464 0%, #10142D 80%);
                 display: flex; flex-direction: column; align-items: center; justify-content: center; gap: {int(18*scale_f)}px; }}
        .logo {{ width: {int(240*scale_f)}px; height: {int(240*scale_f)}px; filter: drop-shadow(0 10px 22px rgba(0,0,0,0.5)); }}
        .cta {{ max-width: {int(width*0.82)}px; text-align: center; color: #FFFFFF; font-weight: 800;
                font-size: {int(40*scale_f)}px; line-height: 1.35; text-shadow: 0 3px 0 #140D20; }}
        .pill {{ padding: {int(10*scale_f)}px {int(30*scale_f)}px; border-radius: 99px;
                 background: #FF4D4D; color: #FFFFFF; font-weight: 800; font-size: {int(28*scale_f)}px;
                 border: {max(2, int(3*scale_f))}px solid #FFFFFF; }}
        .mail {{ color: #9ED9FF; font-size: {int(20*scale_f)}px; font-weight: 700; margin-top: {int(4*scale_f)}px; }}
        </style></head><body><div class="wrap">
        <img class="logo" src="{logo_uri}" />
        <div class="cta">ऐसी ही मज़ेदार हिंदी कहानियों के लिए देखते रहें ANB Films!</div>
        <div class="pill">👍 लाइक • शेयर • सब्सक्राइब करें</div>
        <div class="mail">anbfilms4@gmail.com</div>
        </div></body></html>""")
        page.screenshot(path=outro_path)

        # 4. Cart Front Signboard ("गरमा गरम • [Noodles] • तीखी मज़ेदार")
        page.set_viewport_size({"width": 570, "height": 104})
        page.set_content(f"""<!DOCTYPE html><html><head><style>{base_css}
        body {{ width: 570px; height: 104px; background: linear-gradient(180deg, #1E75EC 0%, #1250B5 100%);
                display: flex; align-items: center; justify-content: space-between; padding: 0 24px; color: #FFF; }}
        .txt {{ font-size: 32px; font-weight: 800; line-height: 1.05; text-align: center;
                text-shadow: 0 3px 0 #0A2558; }}
        .plate {{ width: 112px; height: 82px; border-radius: 50%; background: #FFF; border: 4px solid #1E140B;
                  display: flex; align-items: center; justify-content: center; font-size: 46px; }}
        </style></head><body>
        <div class="txt" style="color:#FFF;">गरमा<br>गरम</div>
        <div class="plate">🍜</div>
        <div class="txt" style="color:#FFE047;">तीखी<br>मज़ेदार</div>
        </body></html>""")
        page.screenshot(path=banner_path)

        # 5. All Devanagari Subtitle Pills
        page.set_viewport_size({"width": width, "height": int(240 * scale_f)})
        cap_paths = []
        for idx, sub in enumerate(subtitles):
            spk = sub.get("speaker", "narrator")
            acc = SPEAKER_ACCENTS.get(spk, SPEAKER_ACCENTS["narrator"])
            lbl_txt = sp_names.get(spk, acc["label"]) if spk != "narrator" else ""
            lbl_html = (
                f'<div class="spk" style="background:{acc["badge_bg"]};color:{acc["badge_fg"]};">{html_lib.escape(lbl_txt)}</div>'
                if lbl_txt
                else ""
            )
            txt_html = html_lib.escape(sub["text"])
            page.set_content(f"""<!DOCTYPE html><html><head><style>{base_css}
            body {{ background: transparent; display: flex; justify-content: center; align-items: flex-end; padding: 8px; }}
            .card {{ display: inline-flex; flex-direction: column; align-items: center; max-width: {int(width*0.86)}px; }}
            .spk {{ padding: {int(3*scale_f)}px {int(14*scale_f)}px; border-radius: 12px 12px 4px 4px;
                    font-weight: 800; font-size: {int(20*scale_f)}px; border: 2px solid #1E140B; margin-bottom: -4px; z-index: 2; }}
            .pill {{ padding: {int(10*scale_f)}px {int(24*scale_f)}px; border-radius: {int(22*scale_f)}px;
                     background: rgba(18, 18, 34, 0.88); border: {max(2, int(3*scale_f))}px solid {acc["border"]};
                     color: #FFFFFF; font-weight: 800; font-size: {cap_fs}px; line-height: 1.28;
                     text-align: center; text-shadow: 0 {max(2, int(3*scale_f))}px 0 #120B04; }}
            </style></head><body><div class="card" id="cap">{lbl_html}<div class="pill">{txt_html}</div></div></body></html>""")
            cp = os.path.join(cap_dir, f"cap_{idx:04d}.png")
            page.locator("#cap").screenshot(path=cp, omit_background=True)
            cap_paths.append(cp)

        browser.close()

    return thumb_path, intro_path, outro_path, banner_path, cap_paths


def _make_still_card_video(img_path, dur_sec, out_mp4, width, height):
    n_frames = max(1, int(round(dur_sec * FPS)))
    vf = (
        f"scale={width * 2}:{height * 2}:flags=lanczos,"
        f"zoompan=z='min(1.06,1.0+0.06*on/{n_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={n_frames}:s={width}x{height}:fps={FPS},format=yuv420p"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", vf, "-t", f"{n_frames / FPS:.4f}",
        "-r", str(FPS), "-video_track_timescale", "24000",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", "21",
        out_mp4,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _active_speech_state(t, speech_segs):
    for seg in speech_segs:
        if seg["start"] <= t <= seg["end"]:
            env = seg.get("env") or [0.4]
            idx = min(len(env) - 1, max(0, int((t - seg["start"]) * FPS)))
            return seg["speaker"], float(env[idx])
    return None, 0.0


def _build_rain_tile(width, height):
    """Build 24 reusable seamless RGBA rain frames once per scene worker if raining."""
    rng = random.Random(101)
    fg = [(rng.randint(0, width), rng.randint(0, height), rng.randint(24, 42), rng.randint(28, 40)) for _ in range(120)]
    bg = [(rng.randint(0, width), rng.randint(0, height), rng.randint(12, 22), rng.randint(18, 28)) for _ in range(85)]
    tiles = []
    for f_i in range(FPS):
        im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for drops, alpha, wp in ((bg, 72, 1), (fg, 140, 2)):
            for x0, y0, ln, spd in drops:
                y = (y0 + f_i * spd) % (height + 44) - 22
                x = (x0 - f_i * int(spd * 0.20)) % width
                d.line([(x, y), (x - int(ln * 0.22), y + ln)], fill=(220, 240, 255, alpha), width=wp)
        tiles.append(im)
    return tiles


def _paste_shadow(frame, cx, gy, rad_x=44, rad_y=12):
    d = ImageDraw.Draw(frame, "RGBA")
    d.ellipse([cx - rad_x, gy - rad_y, cx + rad_x, gy + rad_y], fill=(16, 14, 12, 85))


def _draw_puddle_ripples(frame, t_abs, width, height):
    d = ImageDraw.Draw(frame, "RGBA")
    spots = ((0.22, 0.87), (0.48, 0.91), (0.74, 0.86), (0.62, 0.94))
    for i, (fx, fy) in enumerate(spots):
        phase = (t_abs * 1.45 + i * 0.27) % 1.0
        rx = int((10 + 36 * phase) * (width / 1280.0))
        ry = max(3, int(rx * 0.28))
        al = int(155 * (1.0 - phase))
        cx, cy = int(width * fx), int(height * fy)
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=(218, 240, 255, al), width=2)


def _draw_aroma_swirls(frame, t_abs, width, height):
    """Draw animated golden-white fragrant steam ribbons sweeping gently into scene."""
    d = ImageDraw.Draw(frame, "RGBA")
    sf_w = width / 1280.0
    for k in range(5):
        pts = []
        phase = t_abs * 2.1 + k * 0.9
        y_base = height * (0.28 + 0.10 * k)
        for s in range(18):
            frac = s / 17.0
            px = int((width * 0.08) + ((frac + (t_abs * 0.14 + k * 0.11)) % 1.0) * (width * 0.76))
            py = int(y_base + math.sin(frac * 9.0 - phase) * 24 * sf_w - frac * 42 * sf_w)
            pts.append((px, py))
        for p0, p1 in zip(pts, pts[1:]):
            if abs(p1[0] - p0[0]) < width * 0.2:
                d.line([p0, p1], fill=(255, 244, 186, 135), width=max(3, int(5 * sf_w)))
        mx, my = pts[len(pts) // 2]
        d.ellipse([mx - 8, my - 8, mx + 8, my + 8], fill=(255, 250, 210, 120))


def _draw_wok_flame_fx(frame, t_abs, width, height):
    """Overlay flickering stove warmth glow, billowing wok steam & sizzle sparks."""
    d = ImageDraw.Draw(frame, "RGBA")
    sf_w = width / 1280.0
    pulse = 0.5 + 0.5 * math.sin(t_abs * 18.0)
    gx, gy = int(width * 0.50), int(height * 0.72)
    d.ellipse([gx - int(160 * sf_w), gy - int(35 * sf_w), gx + int(160 * sf_w), gy + int(55 * sf_w)],
              fill=(255, 168, 52, int(45 + 35 * pulse)))
    for k in range(7):
        ph = (t_abs * 0.85 + k * 0.16) % 1.0
        sx = int(gx + (k - 3) * 32 * sf_w + math.sin(t_abs * 4.2 + k) * 18 * sf_w)
        sy = int(gy - 30 * sf_w - ph * 220 * sf_w)
        rad = int((14 + 22 * ph) * sf_w)
        al = int(140 * math.sin(math.pi * ph))
        d.ellipse([sx - rad, sy - rad * 0.7, sx + rad, sy + rad * 0.7], fill=(255, 255, 255, al))
        if k % 2 == 0:
            d.ellipse([sx - 4, sy + 18, sx + 4, sy + 26], fill=(255, 210, 92, min(220, al + 45)))


def _draw_sparkles_or_petals(frame, t_abs, width, height, mode):
    d = ImageDraw.Draw(frame, "RGBA")
    col = (255, 196, 224, 175) if mode == "petals" else (255, 242, 138, 175)
    for k in range(14):
        px = int(((k * 173 + t_abs * (44 if mode == "petals" else 28)) % (width + 40)) - 20)
        py = int(((k * 97 + (t_abs * 52 if mode == "petals" else math.sin(t_abs * 2.5 + k) * 35)) % (height * 0.78)) + 30)
        r = 6 if mode == "petals" else int(4 + 3 * (0.5 + 0.5 * math.sin(t_abs * 6.0 + k)))
        d.ellipse([px - r, py - r, px + r, py + r], fill=col)


def _render_scene_clip(job):
    (
        idx, sc, src_img_path, win_start, win_end, n_frames, scene_subs, speech_segs,
        badge_path, banner_path, width, height, out_mp4,
    ) = job

    n_frames = max(1, int(n_frames))
    scale_f = width / 1280.0
    ground_y = int(round(height * 0.925))

    # Load & slightly oversize stage background once for smooth 24fps camera pan/zoom
    bg_raw = Image.open(src_img_path).convert("RGB")
    bg_big = bg_raw.resize((int(width * 1.12), int(height * 1.12)), Image.Resampling.LANCZOS)
    max_dx = bg_big.width - width
    max_dy = bg_big.height - height
    cam = sc.get("camera", "zoom_in")
    fx_mode = sc.get("fx", "none")

    badge = Image.open(badge_path).convert("RGBA")
    sign_banner = Image.open(banner_path).convert("RGBA") if os.path.exists(banner_path) else None
    sub_cache = [(c0, c1, Image.open(cp).convert("RGBA")) for c0, c1, cp in scene_subs]
    rain_tiles = _build_rain_tile(width, height) if (sc.get("weather") == "rain" or fx_mode in ("rain", "thunder_flash")) else None

    use_cinematic_fx = sc.get("render_mode", "cinematic_fx") == "cinematic_fx"
    action = sc.get("action", "talk")
    chars = sc.get("characters") or []
    char_h = int(round(275 * scale_f))
    cart_w = int(round(460 * scale_f))
    margin = max(14, int(round(18 * scale_f)))
    bot_pad = max(18, int(round(22 * scale_f)))
    port_size = max(84, int(round(108 * scale_f)))

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(FPS), "-i", "pipe:0",
        "-r", str(FPS), "-video_track_timescale", "24000",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", "22",
        "-pix_fmt", "yuv420p", out_mp4,
    ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for lf in range(n_frames):
        frac = lf / max(1, n_frames - 1)
        t_abs = win_start + lf / FPS
        t_local = lf / FPS

        # Camera crop slice + subtle impact zoom punch on cooking/thunder action
        punch = 0.025 * math.exp(-3.2 * t_local) if fx_mode in ("wok_flame_toss", "thunder_flash") else 0.0
        if cam == "pan_right":
            cx0, cy0 = int(max_dx * frac), max_dy // 2
            frame = bg_big.crop((cx0, cy0, cx0 + width, cy0 + height)).convert("RGBA")
        elif cam == "pan_left":
            cx0, cy0 = int(max_dx * (1.0 - frac)), max_dy // 2
            frame = bg_big.crop((cx0, cy0, cx0 + width, cy0 + height)).convert("RGBA")
        elif cam == "zoom_out":
            zoom = 1.0 + 0.08 * (1.0 - frac) + punch
            cw, ch = int(bg_big.width / zoom), int(bg_big.height / zoom)
            cx0, cy0 = (bg_big.width - cw) // 2, (bg_big.height - ch) // 2
            frame = bg_big.crop((cx0, cy0, cx0 + cw, cy0 + ch)).resize((width, height), Image.Resampling.BILINEAR).convert("RGBA")
        else:
            zoom = 1.0 + 0.08 * frac + punch
            cw, ch = int(bg_big.width / zoom), int(bg_big.height / zoom)
            cx0, cy0 = (bg_big.width - cw) // 2, (bg_big.height - ch) // 2
            frame = bg_big.crop((cx0, cy0, cx0 + cw, cy0 + ch)).resize((width, height), Image.Resampling.BILINEAR).convert("RGBA")

        spk_now, mouth_lvl = _active_speech_state(t_abs, speech_segs)

        if not use_cinematic_fx:
            # Legacy stage blocking retained only if explicitly requested
            if action == "push_cart":
                travel_x = int(round((width * 0.22) + frac * (width * 0.24)))
                wheel_deg = frac * 540.0
                u_sp = rig.render_character_sprite("uncle", t_abs, mouth_level=(mouth_lvl if spk_now == "uncle" else 0.0), pose="push_cart", facing=1, speaking=(spk_now == "uncle"), target_height=char_h + 10)
                cart_sp = rig.render_chowmein_thela_sprite(t_abs, wheel_angle_deg=wheel_deg, cooking=False, sign_banner=sign_banner, target_width=cart_w)
                _paste_shadow(frame, travel_x + cart_w // 2, ground_y, int(190 * scale_f), 16)
                frame.paste(u_sp, (travel_x - int(125 * scale_f), ground_y - u_sp.height), u_sp)
                frame.paste(cart_sp, (travel_x, ground_y - cart_sp.height), cart_sp)
            elif action in ("walk", "talk", "wave"):
                cast_list = chars or ["kid_hero", "kid_funny"]
                n_c = len(cast_list)
                base_xs = [int(width * (0.24 + 0.52 * (ci / max(1, n_c - 1)))) for ci in range(n_c)] if n_c > 1 else [int(width * 0.45)]
                for ci, ck in enumerate(cast_list):
                    sp = rig.render_character_sprite(ck, t_abs + ci * 0.4, mouth_level=(mouth_lvl if spk_now == ck else 0.0), pose=("walk" if action == "walk" else "talk"), facing=(1 if ci < n_c / 2 else -1), speaking=(spk_now == ck), target_height=char_h)
                    px = base_xs[ci] - sp.width // 2
                    _paste_shadow(frame, px + sp.width // 2, ground_y)
                    frame.paste(sp, (px, ground_y - sp.height), sp)

        # Beat-synced 24fps FX layers on full Gomu-Toons illustration
        if fx_mode == "aroma_swirl":
            _draw_aroma_swirls(frame, t_abs, width, height)
        elif fx_mode == "wok_flame_toss":
            _draw_wok_flame_fx(frame, t_abs, width, height)
        elif fx_mode in ("sparkles", "petals", "sunbeams"):
            _draw_sparkles_or_petals(frame, t_abs, width, height, fx_mode)
        if fx_mode == "thunder_flash" and t_local < 0.45:
            flash_a = int(95 * (1.0 - t_local / 0.45))
            fl_im = Image.new("RGBA", (width, height), (235, 244, 255, flash_a))
            frame.alpha_composite(fl_im)

        # Rain streaks + animated ground puddle splash rings
        if rain_tiles is not None:
            rt = rain_tiles[lf % len(rain_tiles)]
            frame.paste(rt, (0, 0), rt)
            _draw_puddle_ripples(frame, t_abs, width, height)

        # Top-left persistent ANB Films logo badge
        frame.paste(badge, (margin, margin), badge)

        # Live audio-synced Speaker Lip-Sync & Blink Portrait Medallion (bottom-left)
        if use_cinematic_fx and spk_now and spk_now != "narrator":
            acc = SPEAKER_ACCENTS.get(spk_now, SPEAKER_ACCENTS["kid_hero"])
            port = rig.render_speaker_portrait(spk_now, t_abs, mouth_level=mouth_lvl, size=port_size, border_rgb=acc["rgb"])
            frame.paste(port, (margin, height - port_size - bot_pad), port)

        # Active Hindi subtitle card
        for c0, c1, cap_im in sub_cache:
            if c0 <= t_abs <= c1:
                frame.paste(cap_im, ((width - cap_im.width) // 2, height - cap_im.height - bot_pad), cap_im)
                break

        proc.stdin.write(frame.convert("RGB").tobytes())

    proc.stdin.close()
    err = proc.stderr.read().decode(errors="ignore")
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg encode failed scene {idx}:\n{err[-800:]}")
    return idx, out_mp4


def render_story_video(story_data, audio_meta, keyframes_dir, assets_dir, work_dir, out_dir, out_mp4_path, res="720p"):
    """Render live animated 16:9 cartoon video across all beat shots (75-100+ bespoke frames)."""
    width, height = (1920, 1080) if res == "1080p" else (1280, 720)
    render_dir = os.path.join(work_dir, "render")
    clips_dir = os.path.join(render_dir, "clips")
    os.makedirs(clips_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    beats = story_data.get("beats") or story_data["scenes"]
    beat_windows = audio_meta.get("beat_windows") or audio_meta["scene_windows"]
    r_mode = story_data.get("render_mode", "cinematic_fx")

    src_images = []
    for i, b in enumerate(beats):
        b_item = {**b, "render_mode": r_mode}
        key = b_item.get("key") or f"b{i:03d}"
        sc_idx = b_item.get("scene_idx", min(i, len(story_data["scenes"]) - 1))
        sc_key = story_data["scenes"][sc_idx].get("key", f"s{sc_idx:02d}")
        cand = None
        if keyframes_dir:
            for nm in (f"{key}.jpg", f"{sc_key}.jpg"):
                p = os.path.join(keyframes_dir, nm)
                if os.path.exists(p):
                    cand = p
                    break
        if cand:
            src_images.append(cand)
        else:
            fb = os.path.join(render_dir, f"fallback_{key}.jpg")
            _make_fallback_scene_image(b_item, fb, width=1344, height=768)
            src_images.append(fb)

    hero_bg = (
        os.path.join(keyframes_dir, "hero.jpg")
        if (keyframes_dir and os.path.exists(os.path.join(keyframes_dir, "hero.jpg")))
        else src_images[0]
    )

    badge_size = max(72, int(round(88 * (width / 1280.0))))
    badge_path = os.path.join(render_dir, "anb_badge.png")
    Image.open(os.path.join(assets_dir, "logo.png")).convert("RGBA").resize(
        (badge_size, badge_size), Image.Resampling.LANCZOS
    ).save(badge_path, "PNG")

    subtitles = audio_meta["subtitles"]
    thumb_path, intro_img, outro_img, banner_path, cap_paths = _render_ui_pack_via_chrome(
        story_data, subtitles, assets_dir, render_dir, hero_bg, width, height
    )

    intro_mp4 = os.path.join(clips_dir, "000_intro.mp4")
    outro_mp4 = os.path.join(clips_dir, "999_outro.mp4")
    _make_still_card_video(intro_img, audio_meta["intro_dur"], intro_mp4, width, height)
    _make_still_card_video(outro_img, audio_meta["outro_dur"], outro_mp4, width, height)

    speaker_timeline = audio_meta.get("speaker_timeline", [])
    beat_jobs = []
    for i, b in enumerate(beats):
        b_item = {**b, "render_mode": r_mode}
        w0, w1 = beat_windows[i]
        sc_frames = max(1, int(round(w1 * FPS)) - int(round(w0 * FPS)))
        sc_subs = [
            (sub["start"], sub["end"], cap_paths[s_idx])
            for s_idx, sub in enumerate(subtitles)
            if sub["end"] > w0 and sub["start"] < w1
        ]
        b_speech = [
            seg for seg in speaker_timeline
            if seg["end"] > w0 and seg["start"] < w1
        ]
        beat_jobs.append((
            i, b_item, src_images[i], w0, w1, sc_frames, sc_subs, b_speech,
            badge_path, banner_path, width, height,
            os.path.join(clips_dir, f"beat_{i:03d}.mp4"),
        ))

    max_workers = min(4, max(2, os.cpu_count() or 2), len(beat_jobs))
    print(f"Animating {len(beat_jobs)} beat-synced scenes @ {width}x{height} ({FPS}fps, {max_workers} workers)...", flush=True)
    rendered_clips = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as pool:
        for idx_done, clip_p in pool.map(_render_scene_clip, beat_jobs):
            rendered_clips[idx_done] = clip_p
            if (idx_done + 1) % 12 == 0 or (idx_done + 1) == len(beat_jobs):
                print(f"  Rendered beat clip {idx_done + 1:02d}/{len(beat_jobs)}", flush=True)

    concat_list = os.path.join(clips_dir, "all_clips.txt")
    with open(concat_list, "w") as f:
        f.write(f"file '{intro_mp4}'\n")
        for i in range(len(beats)):
            f.write(f"file '{rendered_clips[i]}'\n")
        f.write(f"file '{outro_mp4}'\n")

    raw_concat = os.path.join(render_dir, "video_concat.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", raw_concat],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    subprocess.run([
        "ffmpeg", "-y",
        "-i", raw_concat,
        "-i", audio_meta["master_audio"],
        "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "copy",
        "-shortest", "-movflags", "+faststart",
        out_mp4_path,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    shutil.copy2(thumb_path, os.path.join(out_dir, "thumbnail.png"))
    step = max(1, len(src_images) // 24)
    thumbs = [Image.open(p).convert("RGB") for p in src_images[::step][:24]]
    cols = min(4, len(thumbs))
    rows = math.ceil(len(thumbs) / cols)
    tw, th = 380, 214
    grid = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (18, 22, 34))
    for i, im in enumerate(thumbs):
        r, c = divmod(i, cols)
        grid.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw + (c + 1) * 8, r * th + (r + 1) * 8))
    grid.save(os.path.join(out_dir, "storyboard_preview.jpg"), quality=90)
    print(f"Final Episode -> {out_mp4_path} ({os.path.getsize(out_mp4_path)/1e6:.1f} MB)")
