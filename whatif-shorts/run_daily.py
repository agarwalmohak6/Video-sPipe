"""
Autonomous Daily "What If" & Science Explainer Video Factory.
Generates unique, non-repeating 2D cartoon explainer shorts using Kaggle's
Model Proxy ($10/day free quota) -> Edge-TTS -> faster-whisper -> 30fps Vector
Renderer -> FFmpeg, saving sequentially as V2.mp4, V3.mp4, ... in:
    /Users/apple/Desktop/Video'sPipeOutput

Usage:
    .venv/bin/python run_daily.py            # generates 1 new video (next Vn.mp4)
    .venv/bin/python run_daily.py --count 2  # generates 2 new videos (daily target)
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CELLS_DIR = os.path.join(BASE_DIR, "cells")
DATA_DIR = os.path.join(BASE_DIR, "data")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")
CATALOG_MD = os.path.join(BASE_DIR, "generated_videos.md")
DESKTOP_OUTPUT_DIR = "/Users/apple/Desktop/Video'sPipeOutput"
WORK_DIR = "/tmp/video_work"
KB_AUTH_DIR = "/tmp/kb_daily_auth"

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(DESKTOP_OUTPUT_DIR, exist_ok=True)
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(KB_AUTH_DIR, exist_ok=True)

# Import schema constants & flagship scripts from cell2_script
ALLOWED_BGS = {
    "sky_sand", "sky_grass", "sky_ocean", "soil_layers",
    "night_city", "space_void", "body_interior", "lab_clean",
}
ALLOWED_PROPS = {
    "mascot", "sun", "earth", "moon", "black_hole", "cloud",
    "mountain", "trees", "water_pool", "wavy_rise", "tsunami_wave", "house",
    "brain", "heart", "lungs", "eye", "clock", "coffee",
    "magnet", "rocket", "volcano", "fire", "ice", "shield", "lightning", "atom",
    "bacteria", "loop_arrow", "arrow_flow",
}
ALLOWED_MOODS = {"happy", "shocked", "worried", "tired", "shiver", "sleeping", "angry", "storm", "dizzy"}
ALLOWED_MOTIONS = {"bob", "shake", "float", "rotate", "pulse", "fly_right", "tilt", "none"}

TOPIC_POOL = [
    "What if you never slept again?",
    "What if oxygen doubled on Earth for one day?",
    "What if you fell into a black hole?",
    "What if you swallowed a powerful magnet?",
    "What if the Sun vanished for eight minutes?",
    "What if gravity doubled on Earth?",
    "What if you stopped drinking water for seven days?",
    "What if all volcanoes erupted at the same time?",
    "What if you lived at the bottom of the ocean?",
    "What if Earth lost its moon forever?",
    "What if you froze your body for one hundred years?",
    "What if lightning struck you right now?",
    "What if you only ate sugar for thirty days?",
    "What if Earth had two suns instead of one?",
    "What if all bees disappeared tomorrow?",
    "What if you jumped straight through the center of Earth?",
    "What if the Amazon rainforest vanished overnight?",
    "What if you never blinked again?",
]


def load_history():
    if os.path.exists(HISTORY_PATH):
        with open(HISTORY_PATH) as f:
            return json.load(f)
    return {"videos": []}


def save_history(hist):
    with open(HISTORY_PATH, "w") as f:
        json.dump(hist, f, indent=2)
    lines = ["# Generated Videos Log\n\n"]
    for v in hist["videos"]:
        lines.append(f"## {v['file']} — {v['title']}\n")
        lines.append(f"- **Topic:** {v['topic']}\n")
        lines.append(f"- **Created:** {v['created_at']}\n")
        lines.append(f"- **Description:** {v.get('description', '').replace(chr(10), ' ')}\n\n")
    with open(CATALOG_MD, "w") as f:
        f.writelines(lines)


def next_video_number():
    max_n = 0
    for name in os.listdir(DESKTOP_OUTPUT_DIR):
        m = re.match(r"^V(\d+)\.mp4$", name, re.IGNORECASE)
        if m:
            max_n = max(max_n, int(m.group(1)))
    return max_n + 1


def refresh_kaggle_proxy_env():
    token_file = os.path.expanduser("~/.kaggle/access_token")
    env = dict(os.environ)
    if os.path.exists(token_file) and not env.get("KAGGLE_API_TOKEN"):
        with open(token_file) as f:
            env["KAGGLE_API_TOKEN"] = f.read().strip()
    env_file = os.path.join(KB_AUTH_DIR, ".env")
    if os.path.exists(env_file):
        os.remove(env_file)
    try:
        subprocess.run(
            ["kaggle", "benchmarks", "auth", "-y"],
            cwd=KB_AUTH_DIR, env=env, check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        parsed = {}
        with open(env_file) as f:
            for line in f:
                if "=" in line and not line.startswith("#"):
                    k, v = line.strip().split("=", 1)
                    parsed[k] = v
        return parsed
    except Exception as e:
        print(f"Kaggle Model Proxy auth unavailable ({e})")
        return {}


def pick_unique_topic(used_topics, proxy_cfg):
    used_lower = {t.lower().strip("? .") for t in used_topics}
    for cand in TOPIC_POOL:
        if cand.lower().strip("? .") not in used_lower:
            return cand
    # Pool exhausted -> ask Kaggle AI Model to invent a brand-new viral topic!
    if proxy_cfg.get("MODEL_PROXY_API_KEY"):
        import openai
        client = openai.OpenAI(
            api_key=proxy_cfg["MODEL_PROXY_API_KEY"],
            base_url=proxy_cfg["MODEL_PROXY_URL"].rstrip("/") + "/openapi",
        )
        prompt = (
            "Invent ONE brand-new, super visual viral 'What If' science YouTube Shorts question "
            "(under 12 words) that is NOT in this list:\n" + "\n".join(used_topics[-25:])
            + "\nReturn ONLY the question line, nothing else."
        )
        for m in ["google/gemini-3-flash-preview", "anthropic/claude-sonnet-5@default"]:
            try:
                r = client.chat.completions.create(
                    model=m, messages=[{"role": "user", "content": prompt}], max_tokens=200
                )
                q = (r.choices[0].message.content or "").strip().splitlines()[0].strip('"\' ')
                if q and q.lower().strip("? .") not in used_lower:
                    return q
            except Exception:
                pass
    return f"What if Earth had a secret twin planet? ({len(used_topics) + 1})"


def generate_script_via_proxy(topic, proxy_cfg):
    import openai
    client = openai.OpenAI(
        api_key=proxy_cfg["MODEL_PROXY_API_KEY"],
        base_url=proxy_cfg["MODEL_PROXY_URL"].rstrip("/") + "/openapi",
    )
    sys_msg = (
        "You are a viral 2D cartoon science explainer director (like Knowledge Toon and Kurzgesagt-lite). "
        "Every visual prop and pill label MUST directly match what the narrator is saying at that moment so the story makes 100% logical sense. "
        "Write all spoken numbers as plain English words for text-to-speech (e.g., 'eight minutes', 'two hundred percent')."
    )
    usr_msg = f"""Create an 8-scene animated 2D explainer video script on: {topic!r}

STORY RULES:
- Exactly 8 purposeful scenes (12 to 18 words per narration sentence, ~50 seconds total).
- Scene 1 hooks immediately with zero greeting.
- Each scene explains the real science logically step-by-step.
- Scene 8 concludes crisply or loops cleanly.

VISUAL CHOREOGRAPHY RULES (ONLY use these exact names):
- bg: one of {sorted(ALLOWED_BGS)}
- header_badge: short uppercase pill (2 words max, e.g., "MINUTE 1", "DAY 3", "STAGE 2", "FACT")
- props: 2 to 4 minimal props from {sorted(ALLOWED_PROPS)}, each an object:
    {{
      "type": "...",
      "pos": "left" | "center" | "right" | "top_left" | "top_mid" | "top_right" | "bottom",
      "mood": "happy" | "shocked" | "worried" | "tired" | "shiver" | "sleeping" | "angry" | "storm" | "dizzy",
      "motion": "bob" | "shake" | "float" | "rotate" | "pulse" | "fly_right" | "tilt" | "none",
      "enter_word": null (use null for base scene objects so screen is populated from second 0; use a single spoken lowercase word ONLY for reactive arrows/effects),
      "extra": optional ("rain", "snow", "snowmelt", "steam", "right", "left", "up", "down", "fast")
    }}
  IMPORTANT: Never put two large props in the exact same "pos"! Spread them cleanly across "left", "center", "right", "top_left", "top_right".
- pills: 1 or 2 crisp short pill callouts (1-2 uppercase words):
    {{"text": "SHORT LABEL", "color": "white" | "yellow" | "red" | "blue", "pos": "top_left" | "top_right", "enter_word": "lowercase_spoken_word"}}
- meter: optional animated stat bar {{"label": "OXYGEN LEVEL", "from": 21, "to": 42, "suffix": "%", "enter_word": "lowercase_spoken_word"}} or null (use on 2-3 scenes max)
- sfx: "boom" | "chime" | "whoosh"

Return ONLY valid raw JSON (no markdown fences):
{{
  "title": "Short Viral Title under 55 chars",
  "description": "2 punchy sentences + 5 hashtags",
  "scenes": [ ... ]
}}"""

    for model in [
        "google/gemini-3-flash-preview",
        "anthropic/claude-sonnet-5@default",
        "openai/gpt-oss-120b",
    ]:
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": sys_msg}, {"role": "user", "content": usr_msg}],
                max_tokens=4096,
            )
            raw = (resp.choices[0].message.content or "").strip()
            m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if not m:
                continue
            data = json.loads(m.group(0))
            if data.get("scenes") and len(data["scenes"]) >= 6:
                return data, f"kaggle-proxy/{model}"
        except Exception as e:
            print(f"  Proxy {model} skipped: {str(e)[:120]}")
    return None, None


def sanitize_script(data, topic):
    scenes = data["scenes"][:9]
    for s in scenes:
        if s.get("narration"):
            s["narration"] = re.sub(r"(\d+)\s*%", r"\1 percent", s["narration"]).replace("%", " percent")
        if s.get("bg") not in ALLOWED_BGS:
            s["bg"] = "sky_grass"
        used_pos = set()
        clean_props = []
        for p in s.get("props", [])[:4]:
            if p.get("type") not in ALLOWED_PROPS:
                continue
            pos = p.get("pos", "center")
            if pos in used_pos and p["type"] != "loop_arrow":
                for alt in ["left", "right", "top_left", "top_right", "center", "top_mid", "bottom"]:
                    if alt not in used_pos:
                        pos = alt
                        break
            used_pos.add(pos)
            p["pos"] = pos
            if p.get("mood") not in ALLOWED_MOODS:
                p["mood"] = "happy"
            if p.get("motion") not in ALLOWED_MOTIONS:
                p["motion"] = "bob"
            if len(clean_props) < 2:
                p["enter_word"] = None
            clean_props.append(p)
        if not clean_props:
            clean_props = [{"type": "mascot", "pos": "center", "mood": "happy", "motion": "bob", "enter_word": None}]
        s["props"] = clean_props
        s["pills"] = s.get("pills", [])[:2]
    data["scenes"] = scenes
    data["topic"] = topic
    data["aspect"] = "9:16"
    data["out_dir"] = os.path.join(BASE_DIR, "output")
    return data


def generate_one_video():
    hist = load_history()
    used_topics = [v["topic"] for v in hist["videos"]]
    vid_num = next_video_number()
    out_filename = f"V{vid_num}.mp4"
    out_path = os.path.join(DESKTOP_OUTPUT_DIR, out_filename)

    print(f"\n{'='*60}")
    print(f"GENERATING {out_filename} -> {out_path}")
    print(f"{'='*60}")

    proxy_cfg = refresh_kaggle_proxy_env()
    topic = pick_unique_topic(used_topics, proxy_cfg)
    print(f"Topic picked: {topic}")

    script_data, model_used = None, None
    # Prefer Kaggle AI Model Proxy for fresh dynamic scripts; fall back cleanly to built-in curated scripts
    if proxy_cfg.get("MODEL_PROXY_API_KEY"):
        script_data, model_used = generate_script_via_proxy(topic, proxy_cfg)

    if not script_data:
        # Check built-in scripts from cell2_script.py
        ns = {}
        with open(os.path.join(CELLS_DIR, "cell2_script.py")) as f:
            code = f.read().split("def get_secret_optional")[0]
        exec(code, ns)
        builtin = ns.get("BUILTIN_SCRIPTS", {})
        if topic in builtin:
            script_data = json.loads(json.dumps(builtin[topic]))
            model_used = "builtin/studio-script"
        else:
            for k, v in builtin.items():
                if k not in used_topics:
                    topic = k
                    script_data = json.loads(json.dumps(v))
                    model_used = "builtin/studio-script"
                    break

    if not script_data:
        raise RuntimeError("Could not generate script from Kaggle Model Proxy or built-in fallback.")

    script_data = sanitize_script(script_data, topic)
    os.makedirs(script_data["out_dir"], exist_ok=True)

    # Clear previous scene work files so fresh topic doesn't collide
    for fn in os.listdir(WORK_DIR):
        if fn.startswith(("raw_audio_", "audio_", "full_audio", "whisper_", "toon_video", "sfx_track")):
            os.remove(os.path.join(WORK_DIR, fn))

    with open(f"{WORK_DIR}/script.json", "w") as f:
        json.dump(script_data, f, indent=2)
    print(f"Choreographed ({model_used}): {script_data['title']} ({len(script_data['scenes'])} scenes)")

    # Run Cell 3 (Audio & Whisper), Cell 4 (Cartoon 30fps Render), Cell 5 (FFmpeg Mux)
    for cell_name in ["cell3_audio.py", "cell4_toon_render.py", "cell5_assemble.py"]:
        print(f"Running {cell_name}...")
        subprocess.run([sys.executable, os.path.join(CELLS_DIR, cell_name)], check=True)

    rendered_mp4 = os.path.join(script_data["out_dir"], "final_whatif_short.mp4")
    shutil.copy2(rendered_mp4, out_path)

    # Save preview thumb next to catalog for visual check
    preview_src = os.path.join(script_data["out_dir"], "storyboard_preview.jpg")
    preview_copy = os.path.join(script_data["out_dir"], f"V{vid_num}_storyboard.jpg")
    if os.path.exists(preview_src):
        shutil.copy2(preview_src, preview_copy)

    hist["videos"].append({
        "file": out_filename,
        "number": vid_num,
        "topic": topic,
        "title": script_data["title"],
        "description": script_data["description"],
        "model": model_used,
        "created_at": datetime.datetime.now().astimezone().isoformat(),
    })
    save_history(hist)
    print(f"\nSAVED -> {out_path} ({os.path.getsize(out_path)/1e6:.1f} MB)")
    return out_path, preview_copy


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1, help="Number of new videos to generate")
    args = ap.parse_args()
    for _ in range(args.count):
        generate_one_video()
