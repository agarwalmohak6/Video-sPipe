"""
ANB Films — Fast 16:9 Cartoon Story Video Renderer & Branding Composer.

Combines:
  1. Single-session headless Chrome/Playwright rendering for crisp Devanagari captions,
     YouTube Thumbnail, Intro, and Outro cards using bundled Baloo2-ExtraBold.ttf
  2. Pre-rendered seamless weather overlays (monsoon rain streaks & golden sparkles)
  3. Parallel C-native FFmpeg zoompan motion + overlay composition -> zero-copy concat + audio mux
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
from PIL import Image, ImageDraw, ImageFilter

FPS = 24
SPEAKER_ACCENTS = {
    "narrator":     {"label": "", "border": "#FFC93C", "badge_bg": "#FFD447", "badge_fg": "#241608"},
    "kid_hero":     {"label": "चिंटू", "border": "#38B6FF", "badge_bg": "#38B6FF", "badge_fg": "#071E30"},
    "kid_funny":    {"label": "बब्लू", "border": "#FF6B6B", "badge_bg": "#FF6B6B", "badge_fg": "#2C0707"},
    "uncle":        {"label": "चाचा", "border": "#FF9F1C", "badge_bg": "#FF9F1C", "badge_fg": "#2B1402"},
    "elder_female": {"label": "दादी माँ", "border": "#C792EA", "badge_bg": "#C792EA", "badge_fg": "#210B33"},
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
    raise RuntimeError(f"Could not launch headless Chrome/Chromium for Hindi UI rendering: {last_err}")


def _make_fallback_scene_image(sc, out_path, width=1344, height=768):
    amb = sc.get("ambience", "village_day")
    c_top, c_bot = AMBIENCE_PALETTES.get(amb, AMBIENCE_PALETTES["village_day"])
    im = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(im)
    for y in range(height):
        frac = y / max(1, height - 1)
        col = tuple(int(c_top[k] * (1 - frac) + c_bot[k] * frac) for k in range(3))
        draw.line([(0, y), (width, y)], fill=col)
    # Soft rolling hills silhouette
    draw.ellipse([-200, int(height * 0.62), int(width * 0.65), int(height * 1.15)], fill=(54, 122, 68))
    draw.ellipse([int(width * 0.35), int(height * 0.58), width + 220, int(height * 1.15)], fill=(38, 98, 52))
    im.save(out_path, quality=92)


def _render_ui_pack_via_chrome(story_data, subtitles, assets_dir, render_dir, hero_bg_path, width, height):
    """Render all Devanagari captions, thumbnail, intro card, and outro card in 1 Chrome launch."""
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

    # 1) Render thumbnail, intro card, and outro card
    thumb_path = os.path.join(render_dir, "thumbnail.png")
    intro_path = os.path.join(render_dir, "intro_card.png")
    outro_path = os.path.join(render_dir, "outro_card.png")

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

        # Thumbnail HTML (Kahaniya-style unobstructed full art + bright white feather top-right black+red Hindi headline)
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

        # Studio Intro Card (3.5s)
        page.set_content(f"""<!DOCTYPE html><html><head><style>{base_css}
        .wrap {{ position: relative; width: {width}px; height: {height}px;
                 background: radial-gradient(circle at 50% 42%, #243C78 0%, #0E1733 78%);
                 display: flex; flex-direction: column; align-items: center; justify-content: center; gap: {int(20*scale_f)}px; }}
        .logo {{ width: {int(260*scale_f)}px; height: {int(260*scale_f)}px; filter: drop-shadow(0 12px 24px rgba(0,0,0,0.5)); }}
        .pres {{ color: #AEE2FF; font-weight: 700; font-size: {int(26*scale_f)}px; letter-spacing: 2px; text-transform: uppercase; }}
        .title {{ max-width: {int(width*0.84)}px; text-align: center; color: #FFD94A; font-weight: 800;
                  font-size: {int(48*scale_f)}px; line-height: 1.3;
                  text-shadow: 0 {int(4*scale_f)}px 0 #1B0F02; }}
        </style></head><body><div class="wrap">
        <img class="logo" src="{logo_uri}" />
        <div class="pres">ANB Films Presents</div>
        <div class="title">{ep_title}</div>
        </div></body></html>""")
        page.screenshot(path=intro_path)

        # Studio Outro Card (4.0s)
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

        # Batch render all subtitle pill PNGs cleanly inside one HTML session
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

    return thumb_path, intro_path, outro_path, cap_paths


def _make_rain_loop_clip(out_mov, width, height):
    """Pre-render a dual-layer 2-second monsoon rain streak loop clip once."""
    tmp_dir = os.path.join(os.path.dirname(out_mov), "rain_frames")
    os.makedirs(tmp_dir, exist_ok=True)
    n_frames = FPS * 2
    rng = random.Random(101)
    fg_drops = [
        (rng.randint(0, width), rng.randint(0, height), rng.randint(24, 42), rng.randint(28, 42))
        for _ in range(135)
    ]
    bg_drops = [
        (rng.randint(0, width), rng.randint(0, height), rng.randint(12, 22), rng.randint(18, 28))
        for _ in range(95)
    ]
    for f_i in range(n_frames):
        im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for drops, alpha, w_px in ((bg_drops, 75, 1), (fg_drops, 145, 2)):
            for x0, y0, ln, spd in drops:
                y = (y0 + f_i * spd) % (height + 48) - 24
                x = (x0 - f_i * int(spd * 0.20)) % width
                d.line([(x, y), (x - int(ln * 0.22), y + ln)], fill=(220, 240, 255, alpha), width=w_px)
        im.save(os.path.join(tmp_dir, f"r_{f_i:03d}.png"), "PNG")

    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(FPS),
        "-i", os.path.join(tmp_dir, "r_%03d.png"),
        "-c:v", "png", "-pix_fmt", "rgba", out_mov,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.rmtree(tmp_dir, ignore_errors=True)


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


def _render_scene_clip(job):
    (
        idx, sc, src_img, win_start, win_end, n_frames, scene_subs,
        badge_path, rain_mov, width, height, out_mp4,
    ) = job

    n_frames = max(1, int(n_frames))
    exact_dur = n_frames / FPS
    cam = sc.get("camera", "zoom_in")

    if cam == "zoom_out":
        zp = f"zoompan=z='max(1.0,1.10-0.10*on/{n_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif cam == "pan_right":
        zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*on/{n_frames}':y='ih/2-(ih/zoom/2)'"
    elif cam == "pan_left":
        zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*(1-on/{n_frames})':y='ih/2-(ih/zoom/2)'"
    else:
        zp = f"zoompan=z='min(1.10,1.0+0.10*on/{n_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"

    inputs = ["-loop", "1", "-i", src_img, "-i", badge_path]
    filter_parts = [
        f"[0:v]scale={width * 2}:{height * 2}:flags=lanczos,{zp}:d={n_frames}:s={width}x{height}:fps={FPS}[base0]"
    ]
    cur = "base0"
    in_idx = 2

    if rain_mov and sc.get("weather") == "rain":
        inputs += ["-stream_loop", "-1", "-i", rain_mov]
        filter_parts.append(f"[{cur}][{in_idx}:v]overlay=0:0:shortest=1[rainv]")
        cur = "rainv"
        in_idx += 1

    # Top-right persistent ANB Films badge
    margin = max(14, int(18 * (width / 1280.0)))
    filter_parts.append(f"[{cur}][1:v]overlay=W-w-{margin}:{margin}[withlogo]")
    cur = "withlogo"

    bottom_pad = max(18, int(24 * (height / 720.0)))
    for s_idx, (c0, c1, cp_path) in enumerate(scene_subs):
        rel0 = max(0.0, c0 - win_start)
        rel1 = min(exact_dur, c1 - win_start)
        if rel1 <= rel0:
            continue
        inputs += ["-i", cp_path]
        nxt = f"cap{s_idx}"
        filter_parts.append(
            f"[{cur}][{in_idx}:v]overlay=(W-w)/2:H-h-{bottom_pad}:enable='between(t,{rel0:.3f},{rel1:.3f})'[{nxt}]"
        )
        cur = nxt
        in_idx += 1

    filter_parts.append(f"[{cur}]format=yuv420p[vout]")
    subprocess.run([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-t", f"{exact_dur:.4f}",
        "-r", str(FPS), "-video_track_timescale", "24000",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", "23",
        out_mp4,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return idx, out_mp4


def render_story_video(story_data, audio_meta, keyframes_dir, assets_dir, work_dir, out_dir, out_mp4_path, res="720p"):
    """Render full 16:9 cartoon video (intro + all scenes + outro) + storyboard & thumbnail."""
    width, height = (1920, 1080) if res == "1080p" else (1280, 720)
    render_dir = os.path.join(work_dir, "render")
    clips_dir = os.path.join(render_dir, "clips")
    os.makedirs(clips_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    scenes = story_data["scenes"]
    src_images = []
    for i, sc in enumerate(scenes):
        key = sc.get("key") or f"s{i:02d}"
        cand = os.path.join(keyframes_dir, f"{key}.jpg") if keyframes_dir else None
        if cand and os.path.exists(cand):
            src_images.append(cand)
        else:
            fb = os.path.join(render_dir, f"fallback_{key}.jpg")
            _make_fallback_scene_image(sc, fb, width=1344, height=768)
            src_images.append(fb)

    hero_bg = (
        os.path.join(keyframes_dir, "hero.jpg")
        if (keyframes_dir and os.path.exists(os.path.join(keyframes_dir, "hero.jpg")))
        else src_images[0]
    )

    # Small circular ANB Films corner watermark badge
    badge_size = max(72, int(round(88 * (width / 1280.0))))
    badge_path = os.path.join(render_dir, "anb_badge.png")
    logo_im = Image.open(os.path.join(assets_dir, "logo.png")).convert("RGBA")
    logo_im.resize((badge_size, badge_size), Image.Resampling.LANCZOS).save(badge_path, "PNG")

    subtitles = audio_meta["subtitles"]
    thumb_path, intro_img, outro_img, cap_paths = _render_ui_pack_via_chrome(
        story_data, subtitles, assets_dir, render_dir, hero_bg, width, height
    )

    rain_mov = None
    if any(sc.get("weather") == "rain" for sc in scenes):
        rain_mov = os.path.join(render_dir, "rain_loop.mov")
        _make_rain_loop_clip(rain_mov, width, height)

    # Render intro & outro cards
    intro_mp4 = os.path.join(clips_dir, "000_intro.mp4")
    outro_mp4 = os.path.join(clips_dir, "999_outro.mp4")
    _make_still_card_video(intro_img, audio_meta["intro_dur"], intro_mp4, width, height)
    _make_still_card_video(outro_img, audio_meta["outro_dur"], outro_mp4, width, height)

    # Assign cumulative frame-quantized durations & subtitle overlays per scene (0 drift over 10m!)
    scene_windows = audio_meta["scene_windows"]
    scene_jobs = []
    for i, sc in enumerate(scenes):
        w0, w1 = scene_windows[i]
        sc_frames = max(1, int(round(w1 * FPS)) - int(round(w0 * FPS)))
        sc_subs = [
            (sub["start"], sub["end"], cap_paths[s_idx])
            for s_idx, sub in enumerate(subtitles)
            if sub["end"] > w0 and sub["start"] < w1
        ]
        scene_jobs.append((
            i, sc, src_images[i], w0, w1, sc_frames, sc_subs,
            badge_path, rain_mov, width, height,
            os.path.join(clips_dir, f"scene_{i:03d}.mp4"),
        ))

    print(f"Rendering {len(scene_jobs)} animated 16:9 cartoon scenes @ {width}x{height} ({FPS}fps)...", flush=True)
    rendered_clips = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for idx_done, clip_p in pool.map(_render_scene_clip, scene_jobs):
            rendered_clips[idx_done] = clip_p
            if (idx_done + 1) % 6 == 0 or (idx_done + 1) == len(scene_jobs):
                print(f"  Rendered clip {idx_done + 1:02d}/{len(scene_jobs)}", flush=True)

    concat_list = os.path.join(clips_dir, "all_clips.txt")
    with open(concat_list, "w") as f:
        f.write(f"file '{intro_mp4}'\n")
        for i in range(len(scenes)):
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

    # Save thumbnail & storyboard contact sheet alongside out_dir
    shutil.copy2(thumb_path, os.path.join(out_dir, "thumbnail.png"))
    step = max(1, len(src_images) // 16)
    thumbs = [Image.open(p).convert("RGB") for p in src_images[::step][:16]]
    cols = min(4, len(thumbs))
    rows = math.ceil(len(thumbs) / cols)
    tw, th = 400, 225
    grid = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (18, 22, 34))
    for i, im in enumerate(thumbs):
        r, c = divmod(i, cols)
        grid.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw + (c + 1) * 8, r * th + (r + 1) * 8))
    grid.save(os.path.join(out_dir, "storyboard_preview.jpg"), quality=90)
    print(f"Final Episode -> {out_mp4_path} ({os.path.getsize(out_mp4_path)/1e6:.1f} MB)")
