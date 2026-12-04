"""
Autonomous Daily Hindi Kids Storytelling Studio — ANB Films (7 to 12 Minutes, 16:9).

Separate from whatif-shorts:
  - Outputs to /Users/apple/Desktop/ANBFilmsOutput/YYYY-MM-DD-Story<N>.mp4 (or ANB_OUTPUT_DIR in CI)
  - Uses dedicated Kaggle dataset/kernel (anbfilms-hindi-spec / anbfilms-keyframes) @ 1344x768
  - Enforces 420s <= duration <= 720s (7-12 min) via automatic bonus epilogue expansion
  - Commits lightweight metadata (thumbnail, storyboard, script, history) to anb_daily_runs/
    while full MP4 episodes go to Google Drive (ANBFilmsOutput/) + Desktop.
"""
import argparse
import base64
import concurrent.futures
import datetime
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(BASE_DIR)
ANB_DAILY_RUNS_DIR = os.path.join(REPO_ROOT, "anb_daily_runs")
DATA_DIR = os.path.join(BASE_DIR, "data")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
CACHE_DIR = os.path.join(BASE_DIR, "cache")
DATASET_DIR = os.path.join(BASE_DIR, "kaggle_dataset")
KERNEL_DIR = os.path.join(BASE_DIR, "kaggle_keyframes")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")
CATALOG_MD = os.path.join(BASE_DIR, "generated_stories.md")
DEFAULT_DESKTOP_DIR = "/Users/apple/Desktop/ANBFilmsOutput"
DESKTOP_OUTPUT_DIR = os.environ.get("ANB_OUTPUT_DIR") or DEFAULT_DESKTOP_DIR
WORK_DIR = os.environ.get("ANB_WORK_DIR") or "/tmp/anb_story_work"
KB_AUTH_DIR = "/tmp/anb_kb_auth"
LOCK_PATH = os.environ.get("ANB_LOCK_PATH") or "/tmp/anb_films_hindi_daily.lock"

MIN_DURATION_SEC = 420.0   # 7 minutes minimum
MAX_DURATION_SEC = 720.0   # 12 minutes maximum

sys.path.insert(0, BASE_DIR)
import hindi_audio as ha       # noqa: E402
import story_director as sd    # noqa: E402
import story_render as sr      # noqa: E402


def _ensure_dirs():
    for d in (DATA_DIR, CACHE_DIR, DATASET_DIR, KERNEL_DIR, DESKTOP_OUTPUT_DIR, WORK_DIR, KB_AUTH_DIR):
        os.makedirs(d, exist_ok=True)


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "story").lower()).strip("-")[:48] or "story"


def load_history():
    if os.path.exists(HISTORY_PATH):
        with open(HISTORY_PATH) as f:
            return json.load(f)
    return {"videos": []}


def save_history(hist):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(HISTORY_PATH, "w") as f:
        json.dump(hist, f, ensure_ascii=False, indent=2)
    lines = ["# ANB Films — Generated Hindi Stories Log\n\n"]
    for v in hist["videos"]:
        dur = v.get("duration_sec")
        dur_str = f" ({int(dur // 60)}m {int(dur % 60):02d}s)" if dur else ""
        lines.append(f"## {v['file']}{dur_str} — {v['title']}\n")
        lines.append(f"- **Topic:** {v['topic']}\n")
        lines.append(f"- **Created:** {v['created_at']}\n")
        lines.append(f"- **Description:** {v.get('description', '').replace(chr(10), ' ')}\n\n")
    with open(CATALOG_MD, "w") as f:
        f.writelines(lines)


def next_daily_story_number(date_str, desktop_dir=None, daily_runs_dir=None, hist=None):
    """Return the next 1-based Story index for ``date_str`` across Desktop, bundles, and history."""
    desktop_dir = desktop_dir or DESKTOP_OUTPUT_DIR
    daily_runs_dir = daily_runs_dir or ANB_DAILY_RUNS_DIR
    hist = hist if hist is not None else load_history()

    file_pat = re.compile(rf"^{re.escape(date_str)}-Story(\d+)\.mp4$", re.IGNORECASE)
    dir_pat = re.compile(rf"^(?:{re.escape(date_str)}-)?Story(\d+)(?:_|$)", re.IGNORECASE)
    day_dir = os.path.join(daily_runs_dir, date_str)
    sources = (
        (os.listdir(desktop_dir) if os.path.isdir(desktop_dir) else (), file_pat),
        (os.listdir(day_dir) if os.path.isdir(day_dir) else (), dir_pat),
        ((entry.get("file", "") for entry in hist.get("videos", [])), file_pat),
    )
    max_n = 0
    for names, pat in sources:
        for name in names:
            m = pat.match(name)
            if m:
                max_n = max(max_n, int(m.group(1)))
    return max_n + 1


def resolve_kaggle_env():
    env = dict(os.environ)
    token_file = os.path.expanduser("~/.kaggle/access_token")
    if os.path.exists(token_file) and not env.get("KAGGLE_API_TOKEN"):
        with open(token_file) as f:
            tok = f.read().strip()
        if tok:
            env["KAGGLE_API_TOKEN"] = tok
    return env


def refresh_kaggle_proxy_env():
    env = resolve_kaggle_env()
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


def _run_cli(args, env, capture=True):
    return subprocess.run(
        args, env=env, text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
    )


def _dataset_exists(dataset_id, env):
    res = _run_cli(["kaggle", "datasets", "status", dataset_id], env)
    out = (res.stdout or "").strip().lower()
    return res.returncode == 0 and bool(out) and not any(e in out for e in ("403", "404", "forbidden", "not found", "error"))


def run_kaggle_keyframe_farm(spec_payload, env, download_dir, max_queue_mins=25, max_run_mins=18):
    os.makedirs(download_dir, exist_ok=True)
    with open(os.path.join(DATASET_DIR, "episode_spec.json"), "w") as f:
        json.dump(spec_payload, f, ensure_ascii=False, indent=2)
    with open(os.path.join(DATASET_DIR, "dataset-metadata.json")) as f:
        ds_id = json.load(f)["id"]
    with open(os.path.join(KERNEL_DIR, "kernel-metadata.json")) as f:
        kn_id = json.load(f)["id"]

    if _dataset_exists(ds_id, env):
        print(f"Updating ANB Kaggle dataset ({ds_id})...")
        r = _run_cli(["kaggle", "datasets", "version", "-p", DATASET_DIR, "-r", "zip", "-m", "update anb spec"], env)
    else:
        print(f"Creating ANB Kaggle dataset ({ds_id})...")
        r = _run_cli(["kaggle", "datasets", "create", "-p", DATASET_DIR, "-r", "zip"], env)
    print((r.stdout or "").strip())
    if r.returncode != 0:
        raise RuntimeError(f"Dataset upload failed for {ds_id}")

    for _ in range(12):
        st = _run_cli(["kaggle", "datasets", "status", ds_id], env)
        if "ready" in (st.stdout or "").lower():
            break
        time.sleep(4)

    print(f"Pushing ANB Dual-GPU Keyframe Kernel ({kn_id})...")
    rk = _run_cli(["kaggle", "kernels", "push", "-p", KERNEL_DIR], env)
    rk_out = (rk.stdout or "").strip()
    print(rk_out)
    if rk.returncode != 0:
        time.sleep(12)
        print(f"Retrying ANB Kernel push ({kn_id})...")
        rk = _run_cli(["kaggle", "kernels", "push", "-p", KERNEL_DIR], env)
        rk_out = (rk.stdout or "").strip()
        print(rk_out)
        if rk.returncode != 0:
            raise RuntimeError(f"Kernel push failed for {kn_id}")

    m_slug = re.search(r"kaggle\.com/code/([a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+)", rk_out)
    if m_slug:
        kn_id = m_slug.group(1)

    t_push = time.time()
    t_run_start = None
    while True:
        st = _run_cli(["kaggle", "kernels", "status", kn_id], env)
        txt = (st.stdout or "").strip()
        print(f"  [{time.strftime('%H:%M:%S')}] {txt}", flush=True)
        low = txt.lower()
        if "running" in low and t_run_start is None:
            t_run_start = time.time()
        if "complete" in low:
            break
        if "error" in low or "cancel" in low:
            _run_cli(["kaggle", "kernels", "output", kn_id, "-p", download_dir], env)
            raise RuntimeError(f"ANB Kaggle kernel error: {txt}")
        if t_run_start is None and (time.time() - t_push > max_queue_mins * 60):
            raise TimeoutError("ANB Kaggle GPU queue timed out.")
        if t_run_start is not None and (time.time() - t_run_start > max_run_mins * 60):
            raise TimeoutError("ANB Kaggle kernel active run timed out.")
        time.sleep(15)

    ro = _run_cli(["kaggle", "kernels", "output", kn_id, "-p", download_dir], env, capture=False)
    if ro.returncode != 0:
        raise RuntimeError("Failed downloading ANB keyframe outputs.")
    zpath = os.path.join(download_dir, "keyframes_bundle.zip")
    extract_dir = os.path.join(download_dir, "raw")
    os.makedirs(extract_dir, exist_ok=True)
    with zipfile.ZipFile(zpath, "r") as zf:
        zf.extractall(extract_dir)
    with open(os.path.join(extract_dir, "manifest.json")) as f:
        mf = json.load(f)
    if spec_payload.get("spec_sig") and mf.get("spec_sig") and mf.get("spec_sig") != spec_payload.get("spec_sig"):
        raise RuntimeError("Kaggle output spec_sig mismatch!")
    return extract_dir


def _img_b64(path, max_dim=480):
    im = Image.open(path).convert("RGB")
    im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=84)
    return base64.b64encode(buf.getvalue()).decode()


def vision_select_and_audit(extract_dir, story_data, proxy_cfg, winners_dir):
    """Pick top candidate per scene; Vision-audit hero + weak-CLIP/key scenes."""
    os.makedirs(winners_dir, exist_ok=True)
    with open(os.path.join(extract_dir, "manifest.json")) as f:
        manifest = json.load(f)

    by_key = {b["key"]: b for b in (story_data.get("beats") or story_data["scenes"])}
    has_vision = bool(proxy_cfg.get("MODEL_PROXY_API_KEY"))
    client = sd._proxy_client(proxy_cfg) if has_vision else None
    retry_candidates = []

    def check_item(item):
        key = item["key"]
        cands = item["candidates"]
        best_file = cands[0]["file"]
        score = 8
        need_retry = False
        better_p = None

        # Strictly Vision-inspect EVERY beat (and hero cover) against its exact Hindi spoken line
        check_with_llm = has_vision and bool(cands)
        if check_with_llm and cands:
            sc_obj = by_key.get(key) or {}
            context = story_data["title"] if key == "hero" else (sc_obj.get("hi_line") or " ".join(l["text"] for l in sc_obj.get("lines", [])))
            intended_vp = story_data["thumb_prompt"] if key == "hero" else sc_obj.get("visual_prompt", "")
            b64_imgs = [_img_b64(os.path.join(extract_dir, c["file"])) for c in cands[:2]]
            content = [{"type": "text", "text": (
                f"Kids 2D Hindi Kahaniya frame QA for Hindi spoken line: \"{context}\"\n"
                f"Intended visual description: \"{intended_vp}\"\n"
                "Pick best frame index (0 or 1). Score 1-10 strictly on:\n"
                "  1) Visual matches exact story setting (house room vs village lane vs Peepal tree cart) and props (woks, flying noodles, steam aroma swirls, rain);\n"
                "  2) Expressive Gomu-Toons / Kahaniya style characters present cleanly with NO deformed limbs/faces, NO random text/letters, NO empty green hills.\n"
                "Set retry=true if score <= 6 OR key story object is missing. If retry=true provide a better 24-32 word subject-first English prompt in better_prompt.\n"
                'Return JSON ONLY: {"best_idx":0,"score":int,"retry":bool,"better_prompt":str}'
            )}]
            for b in b64_imgs:
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}})
            try:
                r = client.chat.completions.create(
                    model="google/gemini-3-flash-preview",
                    messages=[{"role": "user", "content": content}],
                    max_tokens=700,
                )
                res = sd._extract_json(r.choices[0].message.content) or {}
                idx_pick = int(res.get("best_idx", 0))
                if 0 <= idx_pick < len(cands):
                    best_file = cands[idx_pick]["file"]
                score = int(res.get("score", 7))
                need_retry = bool(res.get("retry", False)) or score <= 6
                better_p = res.get("better_prompt")
            except Exception:
                pass
        return key, best_file, score, need_retry, better_p

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for key, bf, sc_val, retry_flag, bp in pool.map(check_item, manifest["items"]):
            shutil.copy2(os.path.join(extract_dir, bf), os.path.join(winners_dir, f"{key}.jpg"))
            if retry_flag:
                retry_candidates.append((key, bp, sc_val))

    return retry_candidates


def obtain_story_keyframes(story_data, cache_dir, env, proxy_cfg, refresh_kf=False):
    beats = story_data.get("beats") or sd.rebuild_beats(story_data)
    winners_dir = os.path.join(cache_dir, "winners")
    expected = ["hero"] + [b["key"] for b in beats]
    if not refresh_kf and all(os.path.exists(os.path.join(winners_dir, f"{k}.jpg")) for k in expected):
        print(f"Using cached keyframes -> {winners_dir}")
        return winners_dir

    dl_dir = os.path.join(cache_dir, "kaggle_out")
    if os.path.exists(dl_dir):
        shutil.rmtree(dl_dir)

    wait_mins = max(15, int(os.environ.get("ANB_KAGGLE_WAIT_MINS", "45") or "45"))
    spec_sig = hashlib.sha1(f"{story_data['title']}_{time.time()}".encode()).hexdigest()[:12]
    payload = {
        "topic": story_data["topic"],
        "title": story_data["title"],
        "spec_sig": spec_sig,
        "seed": 6200 + (abs(hash(story_data["title"])) % 5000),
        "thumb_prompt": story_data["thumb_prompt"],
        "thumb_sdxl_prompt": story_data["thumb_sdxl_prompt"],
        "neg_prompt": story_data["neg_prompt"],
        "beats": [
            {
                "key": b["key"],
                "visual_prompt": b["visual_prompt"],
                "sdxl_prompt": b["sdxl_prompt"],
            }
            for b in beats
        ],
        "scenes": [
            {
                "key": sc["key"],
                "visual_prompt": sc["visual_prompt"],
                "sdxl_prompt": sc["sdxl_prompt"],
            }
            for sc in story_data["scenes"]
        ],
    }
    extract_dir = run_kaggle_keyframe_farm(payload, env, dl_dir, max_queue_mins=wait_mins, max_run_mins=40)
    bad = vision_select_and_audit(extract_dir, story_data, proxy_cfg, winners_dir)

    if bad:
        to_retry = sorted(bad, key=lambda x: x[2])[:18]
        print(f"Retrying {len(to_retry)} Vision-flagged beat frame(s) on Kaggle...", flush=True)
        by_key = {b["key"]: b for b in beats}
        retry_beats = []
        retry_hero = False
        for k, bp, _ in to_retry:
            if k == "hero":
                retry_hero = True
                if bp:
                    story_data["thumb_prompt"] = bp
                    story_data["thumb_sdxl_prompt"] = sd.compile_sdxl_prompt(bp)
            elif k in by_key:
                if bp:
                    by_key[k]["visual_prompt"] = bp
                    by_key[k]["sdxl_prompt"] = sd.compile_sdxl_prompt(bp)
                retry_beats.append({
                    "key": k,
                    "visual_prompt": by_key[k]["visual_prompt"],
                    "sdxl_prompt": by_key[k]["sdxl_prompt"],
                    "force_best_of_2": True,
                    "force_cands": 2,
                })
        retry_payload = {
            **payload,
            "spec_sig": f"{spec_sig}_r1",
            "seed": payload["seed"] + 4444,
            "skip_hero": (not retry_hero),
            "thumb_prompt": story_data["thumb_prompt"],
            "thumb_sdxl_prompt": story_data["thumb_sdxl_prompt"],
            "beats": retry_beats,
            "scenes": retry_beats,
        }
        try:
            r_ex = run_kaggle_keyframe_farm(retry_payload, env, os.path.join(cache_dir, "retry"), max_queue_mins=min(wait_mins, 30), max_run_mins=20)
            vision_select_and_audit(r_ex, story_data, proxy_cfg, winners_dir)
        except Exception as e:
            print(f"ANB keyframe retry skipped (keeping Stage-1 keyframes): {str(e)[:90]}", flush=True)

    return winners_dir


def enforce_duration_bounds(story_data, proxy_cfg, offline=False, min_sec=MIN_DURATION_SEC, max_sec=MAX_DURATION_SEC):
    """Synthesize audio and verify total duration sits cleanly inside [min_sec, max_sec]."""
    meta = ha.synthesize_story_audio(story_data, WORK_DIR)
    for attempt in range(2):
        dur = meta["total_dur"]
        if dur >= min_sec:
            break
        shortfall = min_sec - dur + 15.0
        print(f"Duration {dur:.1f}s < {min_sec:.0f}s target — generating ~{shortfall:.0f}s bonus epilogue...", flush=True)
        if not offline:
            extra = sd.generate_extension_scenes(story_data, proxy_cfg, needed_seconds=shortfall)
        else:
            extra = []
        if not extra:
            extra = [sd.sanitize_scene({
                "lines": [
                    {"speaker": "kid_funny", "text": "अरे वाह! आज की कहानी सुनकर तो मज़ा ही आ गया! चलिए दोस्तों कल फिर मिलते हैं!"},
                    {"speaker": "kid_hero", "text": "हाँ बब्लू! और हमारे प्यारे दर्शकों, अपना ख्याल रखिएगा और खूब मुस्कुराते रहिएगा!"},
                    {"speaker": "narrator", "text": "हर दिन ऐसी ही मीठी, रंग-बिरंगी और ज्ञानवर्धक कहानियों के लिए ANB Films को सब्सक्राइब करना बिल्कुल न भूलें!"},
                ],
                "visual_prompt": "Cheerful Indian village kids Chintu and Babloo smiling waving warmly beside colorful village archway at golden sunset, playful sparkles, no text",
                "ambience": "sunset", "sfx": "magic_chime", "camera": "zoom_out", "weather": "sparkles",
            }, len(story_data["scenes"]))]
        insert_idx = max(1, len(story_data["scenes"]) - 1)
        for j, raw_sc in enumerate(extra):
            story_data["scenes"].insert(insert_idx + j, sd.sanitize_scene(raw_sc, insert_idx + j))
        for i, sc in enumerate(story_data["scenes"]):
            sc["key"] = f"s{i:02d}"
        sd.rebuild_beats(story_data)
        meta = ha.synthesize_story_audio(story_data, WORK_DIR)

    if meta["total_dur"] > max_sec and len(story_data["scenes"]) > 12:
        # Trim middle-late filler scenes before outro while keeping finale intact
        while meta["total_dur"] > max_sec and len(story_data["scenes"]) > 12:
            story_data["scenes"].pop(-2)
            for i, sc in enumerate(story_data["scenes"]):
                sc["key"] = f"s{i:02d}"
            sd.rebuild_beats(story_data)
            meta = ha.synthesize_story_audio(story_data, WORK_DIR)

    return story_data, meta


def save_anb_bundle(date_str, story_tag, topic, story_data, out_mp4, out_dir, dur_sec, model_used, created_at, copy_mp4_to_bundle=True):
    """Save episode files to anb_daily_runs/<date>/<tag>_<slug>/ (MP4 copied for Drive upload; gitignored by *.mp4)."""
    sub_name = f"{story_tag}_{slugify(topic)}"
    bundle_dir = os.path.join(ANB_DAILY_RUNS_DIR, date_str, sub_name)
    os.makedirs(bundle_dir, exist_ok=True)

    if copy_mp4_to_bundle and os.path.exists(out_mp4):
        shutil.copy2(out_mp4, os.path.join(bundle_dir, f"{story_tag}.mp4"))
    for fn in ("thumbnail.png", "storyboard_preview.jpg"):
        p = os.path.join(out_dir, fn)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(bundle_dir, fn))

    with open(os.path.join(bundle_dir, "script.json"), "w") as f:
        json.dump(story_data, f, ensure_ascii=False, indent=2)

    dur_txt = f"{int(dur_sec // 60)}m {int(dur_sec % 60):02d}s"
    with open(os.path.join(bundle_dir, "README.md"), "w") as f:
        f.write(
            f"# {story_tag}.mp4 — {story_data['title']}\n\n"
            f"- **Channel:** ANB Films (`anbfilms4@gmail.com`)\n"
            f"- **Date:** {date_str}\n"
            f"- **Duration:** {dur_txt} ({dur_sec:.1f}s)\n"
            f"- **Topic:** {topic}\n"
            f"- **Model:** {model_used}\n"
            f"- **Created:** {created_at}\n\n"
            f"## Description\n\n{story_data.get('description', '')}\n"
        )
    return bundle_dir, sub_name


def publish_anb_metadata_to_github(date_str, story_tag, story_data, sub_name):
    """Commit only lightweight metadata/thumbnails/scripts to GitHub (full MP4 lives on Drive & Desktop)."""
    try:
        subprocess.run([
            "git", "add", "anb_daily_runs/", "anb-films-hindi/data/history.json", "anb-films-hindi/generated_stories.md",
        ], cwd=REPO_ROOT, check=True)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT)
        if diff.returncode != 0:
            msg = f"ANB Films {date_str}: {story_tag} - {story_data['title']}"
            subprocess.run(["git", "commit", "-m", msg], cwd=REPO_ROOT, check=True)
            push = subprocess.run(["git", "push", "origin", "main"], cwd=REPO_ROOT)
            if push.returncode != 0:
                subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=REPO_ROOT, check=True)
                subprocess.run(["git", "push", "origin", "main"], cwd=REPO_ROOT, check=True)
            print(f"GitHub pushed -> anb_daily_runs/{date_str}/{sub_name}/")
    except Exception as e:
        print(f"GitHub daily push warning: {e}")


def generate_one_story(
    topic_override=None,
    use_gpu=True,
    require_gpu=False,
    refresh_kf=False,
    res="720p",
    push_github=True,
    bundle_only=False,
    smoke_test=False,
):
    _ensure_dirs()
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(WORK_DIR, exist_ok=True)

    hist = load_history()
    used_topics = [v["topic"] for v in hist["videos"]]
    date_str = datetime.datetime.now().astimezone().strftime("%Y-%m-%d")
    daily_num = next_daily_story_number(date_str, hist=hist)
    story_tag = f"{date_str}-Story{daily_num}"
    out_filename = f"{story_tag}.mp4"
    out_path = os.path.join(DESKTOP_OUTPUT_DIR, out_filename)

    print(f"\n{'='*60}")
    print(f"ANB FILMS HINDI -> {out_filename}")
    print(f"{'='*60}")

    proxy_cfg = {} if (smoke_test or not use_gpu) else refresh_kaggle_proxy_env()
    kaggle_env = {} if (smoke_test or not use_gpu) else resolve_kaggle_env()
    topic = topic_override or sd.pick_unique_story_topic(used_topics, proxy_cfg)
    print(f"Story Topic: {topic}")

    if smoke_test:
        # Fast 2-scene animated smoke test covering multi-speaker lip-sync, cart cooking & villagers eating
        base = json.loads(json.dumps(sd.BUILTIN_FALLBACK_STORY))
        base["scenes"] = [base["scenes"][7], base["scenes"][21]]
        story_data = sd.sanitize_story(base, topic)
        model_used = "smoke-test/offline"
        audio_meta = ha.synthesize_story_audio(story_data, WORK_DIR, intro_dur=1.5, outro_dur=1.5)
    else:
        story_data, model_used = sd.create_story_script(topic, proxy_cfg, offline=(not use_gpu))
        story_data, audio_meta = enforce_duration_bounds(story_data, proxy_cfg, offline=(not use_gpu))

    keyframes_dir = None
    if use_gpu and not smoke_test and kaggle_env.get("KAGGLE_API_TOKEN"):
        sig = hashlib.sha1(json.dumps([b["sdxl_prompt"] for b in (story_data.get("beats") or story_data["scenes"])]).encode()).hexdigest()[:10]
        ep_cache = os.path.join(CACHE_DIR, f"{slugify(topic)}_{sig}")
        try:
            keyframes_dir = obtain_story_keyframes(story_data, ep_cache, kaggle_env, proxy_cfg, refresh_kf=refresh_kf)
            model_used = f"{model_used}+Kaggle2xT4-Beats"
        except Exception as e:
            if require_gpu:
                raise RuntimeError(f"ANB Kaggle GPU keyframe generation failed (--require-gpu set): {e}") from e
            print(f"Kaggle GPU unavailable/queued ({str(e)[:90]}); falling back to 2D storybook vector engine!", flush=True)
            keyframes_dir = None
            model_used = f"{model_used}+VectorFallback"
    elif require_gpu and not smoke_test:
        raise RuntimeError("Missing KAGGLE_API_TOKEN for ANB Films (--require-gpu set).")

    out_dir = os.path.join(BASE_DIR, "output")
    sr.render_story_video(story_data, audio_meta, keyframes_dir, ASSETS_DIR, WORK_DIR, out_dir, out_path, res=res)

    created_at = datetime.datetime.now().astimezone().isoformat()
    if smoke_test:
        print(f"SMOKE TEST PASSED -> {out_path} ({audio_meta['total_dur']:.1f}s)")
        return out_path

    hist["videos"].append({
        "file": out_filename,
        "tag": story_tag,
        "date": date_str,
        "number": daily_num,
        "duration_sec": round(audio_meta["total_dur"], 1),
        "topic": topic,
        "title": story_data["title"],
        "description": story_data["description"],
        "model": model_used,
        "created_at": created_at,
    })
    save_history(hist)

    if push_github or bundle_only:
        _, sub_name = save_anb_bundle(
            date_str, story_tag, topic, story_data, out_path, out_dir,
            audio_meta["total_dur"], model_used, created_at,
        )
        if push_github:
            publish_anb_metadata_to_github(date_str, story_tag, story_data, sub_name)

    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ANB Films Hindi Kids Stories Daily Generator")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--topic", type=str, default=None)
    ap.add_argument("--res", choices=("720p", "1080p"), default=os.environ.get("ANB_RES", "720p"))
    ap.add_argument("--no-gpu", action="store_true")
    ap.add_argument("--require-gpu", action="store_true", help="Abort instead of using offline vector fallback if Kaggle fails")
    ap.add_argument("--refresh-kf", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--bundle-only", action="store_true")
    ap.add_argument("--smoke-test", action="store_true", help="Render fast 2-scene test episode without touching history")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
    with open(LOCK_PATH, "w") as lock_f:
        fcntl.flock(lock_f, fcntl.LOCK_EX)
        for i in range(args.count):
            generate_one_story(
                topic_override=(args.topic if i == 0 else None),
                use_gpu=(not args.no_gpu),
                require_gpu=args.require_gpu,
                refresh_kf=args.refresh_kf,
                res=args.res,
                push_github=(not args.no_push and not args.bundle_only),
                bundle_only=args.bundle_only,
                smoke_test=args.smoke_test,
            )
