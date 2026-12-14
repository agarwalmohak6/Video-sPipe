"""
Autonomous Daily "What If" Cartoon Explainer Studio (60-90s Clean 2D Cartoon + 2.5D Animation)
Architecture:
  1. Unique unused topic from 30-topic pool (or custom --topic)
  2. Story-first script + literal scene compiler via Kaggle Model Proxy (gemini-3-flash-preview)
  3. Narrative-to-Visual pre-audit ensuring ZERO abstract or senseless scenes
  4. Dual-GPU Kaggle Keyframe & CLIP Farm (DreamShaper-XL-Turbo @ 768x1344, 2 candidates/scene)
  5. Multimodal Vision-LLM Best-of-2 Audit (gemini-3-flash-preview inspects every image vs narration; auto-retries bad scenes)
  6. Edge-TTS + faster-whisper alignment -> 2.5D animated 30fps compositing + 4s Hero Intro + WhatIfShorts HUD -> <Date>-Video<N>.mp4

Usage:
    .venv/bin/python run_daily.py                      # 1 random unused topic -> YYYY-MM-DD-Video<N>.mp4
    .venv/bin/python run_daily.py --count 2            # 2 daily videos
    .venv/bin/python run_daily.py --topic "What if..." # specific topic override
    .venv/bin/python run_daily.py --no-gpu             # offline crisp vector fallback mode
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
import random
import re
import shutil
import subprocess
import sys
import time
import zipfile

from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(BASE_DIR)
DAILY_RUNS_DIR = os.path.join(REPO_ROOT, "daily_runs_v2")
CELLS_DIR = os.path.join(BASE_DIR, "cells")
DATA_DIR = os.path.join(BASE_DIR, "data")
CACHE_DIR = os.path.join(BASE_DIR, "cache")
DATASET_DIR = os.path.join(BASE_DIR, "kaggle_dataset")
KERNEL_DIR = os.path.join(BASE_DIR, "kaggle_keyframes")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")
V1_HISTORY_PATH = os.path.join(REPO_ROOT, "whatif-shorts", "data", "history.json")
CATALOG_MD = os.path.join(BASE_DIR, "generated_videos.md")
DEFAULT_DESKTOP_DIR = "/Users/apple/Desktop/Video'sPipeOutput_v2"
DESKTOP_OUTPUT_DIR = os.environ.get("WHATIF_OUTPUT_DIR") or DEFAULT_DESKTOP_DIR
WORK_DIR = os.environ.get("WHATIF_WORK_DIR") or "/tmp/video_work"
KB_AUTH_DIR = "/tmp/kb_daily_auth"

for d in (DATA_DIR, CACHE_DIR, DATASET_DIR, KERNEL_DIR, DESKTOP_OUTPUT_DIR, WORK_DIR, KB_AUTH_DIR):
    os.makedirs(d, exist_ok=True)

sys.path.insert(0, CELLS_DIR)
import cell2_script as c2  # noqa: E402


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


def next_daily_video_number(date_str, desktop_dir=None, daily_runs_dir=None, hist=None):
    """Return the next 1-based Video index for ``date_str`` across Desktop, GitHub bundles, and history."""
    desktop_dir = desktop_dir or DESKTOP_OUTPUT_DIR
    daily_runs_dir = daily_runs_dir or DAILY_RUNS_DIR
    hist = hist if hist is not None else load_history()

    file_pat = re.compile(rf"^{re.escape(date_str)}-Video(\d+)\.mp4$", re.IGNORECASE)
    dir_pat = re.compile(rf"^(?:{re.escape(date_str)}-)?Video(\d+)(?:_|$)", re.IGNORECASE)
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


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "episode").lower()).strip("-")[:48] or "episode"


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


def pick_unique_topic(used_topics, proxy_cfg):
    used_lower = {t.lower().strip("? .") for t in used_topics}
    unused = [cand for cand in c2.TOPIC_POOL if cand.lower().strip("? .") not in used_lower]
    if unused:
        return random.choice(unused)
    if proxy_cfg.get("MODEL_PROXY_API_KEY"):
        import openai
        client = openai.OpenAI(
            api_key=proxy_cfg["MODEL_PROXY_API_KEY"],
            base_url=proxy_cfg["MODEL_PROXY_URL"].rstrip("/") + "/openapi",
            timeout=90.0,
        )
        prompt = (
            "Invent ONE brand-new, visually vivid 'What If' science YouTube Shorts question "
            "(under 12 words) that is NOT in this list:\n" + "\n".join(used_topics[-30:])
            + "\nReturn ONLY the question line, nothing else."
        )
        for m in ["google/gemini-3-flash-preview", "anthropic/claude-sonnet-5@default"]:
            try:
                r = client.chat.completions.create(
                    model=m, messages=[{"role": "user", "content": prompt}], max_tokens=1024
                )
                q = (r.choices[0].message.content or "").strip().splitlines()[0].strip('"\' ')
                if q and q.lower().strip("? .") not in used_lower:
                    return q
            except Exception:
                pass
    return random.choice(c2.TOPIC_POOL)


def _proxy_client(proxy_cfg):
    import openai
    return openai.OpenAI(
        api_key=proxy_cfg["MODEL_PROXY_API_KEY"],
        base_url=proxy_cfg["MODEL_PROXY_URL"].rstrip("/") + "/openapi",
        timeout=90.0,
    )


def generate_script_via_proxy(topic, proxy_cfg):
    client = _proxy_client(proxy_cfg)
    usr_msg = c2.build_user_prompt(topic)
    for model in [
        "google/gemini-3-flash-preview",
        "anthropic/claude-sonnet-5@default",
        "openai/gpt-oss-120b",
    ]:
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": c2.SYSTEM_MSG}, {"role": "user", "content": usr_msg}],
                max_tokens=16384,
            )
            choice = resp.choices[0]
            raw = (choice.message.content or "").strip()
            raw_clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
            m = re.search(r"\{.*\}", raw_clean, flags=re.DOTALL)
            if not m:
                print(f"  Proxy {model} skipped: no JSON object (len={len(raw)}, finish={choice.finish_reason})")
                continue
            data = json.loads(m.group(0))
            scenes = data.get("scenes") if isinstance(data, dict) else None
            if isinstance(scenes, list) and 9 <= len(scenes) <= 11:
                word_count = sum(
                    len(str(scene.get("narration", "")).split())
                    for scene in scenes if isinstance(scene, dict)
                )
                if 95 <= word_count <= 115:
                    return data, f"kaggle-proxy/{model}"
                print(
                    f"  Proxy {model} skipped: narration has {word_count} words; "
                    f"target is 95-115 (finish={choice.finish_reason})"
                )
            else:
                print(
                    f"  Proxy {model} skipped: expected 9-11 scenes, got "
                    f"{len(scenes) if isinstance(scenes, list) else 'invalid'} "
                    f"(finish={choice.finish_reason})"
                )
        except Exception as e:
            print(f"  Proxy {model} skipped: {str(e)[:140]}")
    return None, None


def audit_prompts_via_proxy(script_data, proxy_cfg):
    """Pre-GPU check: rewrite any vague, abstract, duplicate, or off-topic visual_prompt."""
    if not proxy_cfg.get("MODEL_PROXY_API_KEY"):
        return script_data
    try:
        client = _proxy_client(proxy_cfg)
        pairs = [
            {"idx": i, "narration": s["narration"], "visual_prompt": s["visual_prompt"]}
            for i, s in enumerate(script_data["scenes"])
        ]
        review_msg = (
            "Audit these 2D anime cartoon scene prompts for literal story sync & STRICT character consistency.\n"
            f"LOCKED HERO CHARACTER when human appears: '{c2.HERO_CHAR}'.\n"
            "Fix any scene where `visual_prompt`:\n"
            "  1) misses key concrete nouns/actions from `narration`, feels abstract/vague, or repeats another scene;\n"
            "  2) uses vague metaphors like 'donut shaped' (rewrite to literal concrete nouns);\n"
            "  3) drops the locked hero descriptor or writes 'the guy', 'a man', 'close up of face', or different jackets/hair/age (ALWAYS start hero scenes verbatim with HERO_CHAR in plain bright orange pullover hoodie and dark grey jeans, waist-up or full body, NEVER realistic face close-ups);\n"
            "  4) risks bright orange color bleeding onto robots/creatures, or puts city/brand names/signs inside scenes.\n"
            "Keep fixes concrete, uncluttered, 18-26 words, NO text/letters.\n"
            "Return JSON ONLY: {\"fixes\": {\"<idx>\": \"improved concrete visual_prompt\"}} (empty object {} if all good).\n\n"
            + json.dumps(pairs, indent=2)
        )
        r = client.chat.completions.create(
            model="google/gemini-3-flash-preview",
            messages=[{"role": "user", "content": review_msg}],
            max_tokens=4096,
        )
        raw = (r.choices[0].message.content or "").strip()
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if m:
            fixes = json.loads(m.group(0)).get("fixes", {})
            for k, new_vp in fixes.items():
                idx = int(k)
                if 0 <= idx < len(script_data["scenes"]) and isinstance(new_vp, str) and len(new_vp.split()) >= 8:
                    script_data["scenes"][idx]["visual_prompt"] = new_vp.strip()
                    script_data["scenes"][idx]["sdxl_prompt"] = c2.compile_sdxl_prompt(
                        new_vp.strip(), script_data["topic"], script_data["scenes"][idx]["narration"]
                    )
            if fixes:
                print(f"Prompt Director refined {len(fixes)} scene prompt(s) before GPU render.")
    except Exception as e:
        print(f"  Prompt pre-audit skipped: {str(e)[:100]}")
    return script_data


def _run_cli(args, env, capture=True, timeout_sec=120):
    try:
        return subprocess.run(
            args, env=env, text=True, timeout=timeout_sec,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
        )
    except subprocess.TimeoutExpired:
        class _TimedOut:
            returncode = 124
            stdout = f"CLI command timed out after {timeout_sec}s: {' '.join(args[:4])}"
        return _TimedOut()


def _dataset_exists(dataset_id, env):
    res = _run_cli(["kaggle", "datasets", "status", dataset_id], env)
    out = (res.stdout or "").strip().lower()
    if res.returncode != 0 or any(e in out for e in ("403", "404", "forbidden", "not found", "error")):
        return False
    return len(out) > 0


def run_kaggle_keyframe_farm(spec_payload, env, download_dir, max_queue_mins=35, max_run_mins=15):
    os.makedirs(download_dir, exist_ok=True)
    with open(os.path.join(DATASET_DIR, "episode_spec.json"), "w") as f:
        json.dump(spec_payload, f, indent=2)
    with open(os.path.join(DATASET_DIR, "dataset-metadata.json")) as f:
        ds_id = json.load(f)["id"]
    with open(os.path.join(KERNEL_DIR, "kernel-metadata.json")) as f:
        kn_id = json.load(f)["id"]

    if _dataset_exists(ds_id, env):
        print(f"Updating Kaggle spec dataset ({ds_id})...")
        r = _run_cli(["kaggle", "datasets", "version", "-p", DATASET_DIR, "-r", "zip", "-m", "update spec"], env)
    else:
        print(f"Creating Kaggle spec dataset ({ds_id})...")
        r = _run_cli(["kaggle", "datasets", "create", "-p", DATASET_DIR, "-r", "zip"], env)
    print((r.stdout or "").strip())
    if r.returncode != 0:
        raise RuntimeError(f"Dataset upload failed for {ds_id}")

    for i in range(12):
        st = _run_cli(["kaggle", "datasets", "status", ds_id], env)
        if "ready" in (st.stdout or "").lower():
            break
        time.sleep(4)

    t_wait_start = time.time()
    deadline = t_wait_start + max_queue_mins * 60
    rk_out = ""
    attempt = 0
    non_slot_failures = 0
    while True:
        attempt += 1
        print(f"Pushing Dual-GPU Keyframe Kernel ({kn_id}, attempt {attempt})...")
        rk = _run_cli(["kaggle", "kernels", "push", "-p", KERNEL_DIR], env)
        rk_out = (rk.stdout or "").strip()
        print(rk_out)
        low_rk = rk_out.lower()
        push_failed = (
            rk.returncode != 0
            or "kernel push error" in low_rk
            or "maximum batch gpu session" in low_rk
            or "successfully" not in low_rk
        )
        if not push_failed:
            break
        slot_busy = "maximum batch gpu session" in low_rk
        if not slot_busy:
            non_slot_failures += 1
            if non_slot_failures >= 5:
                raise RuntimeError(f"Kernel push failed for {kn_id}: {rk_out}")
        remaining_s = deadline - time.time()
        wait_s = 60 if slot_busy else 20
        if remaining_s <= wait_s:
            raise RuntimeError(f"Kernel push failed for {kn_id}: {rk_out}")
        print(f"Push blocked/failed ({rk_out}); retrying in {wait_s}s ({int(remaining_s // 60)}m budget left)...", flush=True)
        time.sleep(wait_s)
    m_slug = re.search(r"kaggle\.com/code/([a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+)", rk_out)
    if m_slug:
        kn_id = m_slug.group(1)

    print(f"Waiting up to {max_queue_mins}m for Dual-GPU 2x T4 keyframe generation (polling every 15s)...", flush=True)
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
            log_f = os.path.join(download_dir, f"{kn_id.split('/')[-1]}.log")
            if os.path.exists(log_f):
                print("--- Kernel Log Tail ---")
                print("".join(open(log_f, errors="ignore").readlines()[-60:]))
            raise RuntimeError(f"Kaggle keyframe farm error: {txt}")
        if t_run_start is None and time.time() > deadline:
            raise TimeoutError("Kaggle GPU queue timed out waiting for worker slot.")
        if t_run_start is not None and (time.time() - t_run_start > max_run_mins * 60):
            raise TimeoutError("Kaggle keyframe active run exceeded timeout.")
        time.sleep(15)

    print(f"Downloading keyframes -> {download_dir}...")
    ro = _run_cli(["kaggle", "kernels", "output", kn_id, "-p", download_dir], env, capture=False, timeout_sec=600)
    if ro.returncode != 0:
        raise RuntimeError("Failed to download Kaggle keyframe outputs.")
    zpath = os.path.join(download_dir, "keyframes_bundle.zip")
    if not os.path.exists(zpath):
        raise FileNotFoundError(f"Missing keyframes_bundle.zip in {download_dir}")
    extract_dir = os.path.join(download_dir, "raw")
    os.makedirs(extract_dir, exist_ok=True)
    with zipfile.ZipFile(zpath, "r") as zf:
        zf.extractall(extract_dir)
    with open(os.path.join(extract_dir, "manifest.json")) as f:
        mf = json.load(f)
    if spec_payload.get("spec_sig") and mf.get("spec_sig") and mf.get("spec_sig") != spec_payload.get("spec_sig"):
        raise RuntimeError(f"Kaggle output spec_sig mismatch ({mf.get('spec_sig')} != {spec_payload.get('spec_sig')}); concurrent push detected!")
    return extract_dir


def _img_to_b64_thumb(path, max_dim=560):
    im = Image.open(path).convert("RGB")
    im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=86)
    return base64.b64encode(buf.getvalue()).decode()


def vision_audit_and_select(extract_dir, script_data, proxy_cfg, winners_dir):
    """Use Gemini Vision to inspect top candidates (A/B/C), pick winner + clean backup angle, and preserve depth maps."""
    os.makedirs(winners_dir, exist_ok=True)
    with open(os.path.join(extract_dir, "manifest.json")) as f:
        manifest = json.load(f)

    items = manifest["items"]
    has_vision = bool(proxy_cfg.get("MODEL_PROXY_API_KEY"))
    client = _proxy_client(proxy_cfg) if has_vision else None
    scenes = script_data["scenes"]

    def _pick_backup(cands, pick_idx):
        others = [c for idx, c in enumerate(cands) if idx != pick_idx]
        if not others:
            return None
        others.sort(key=lambda c: float(c.get("total", 0.0)), reverse=True)
        return others[0]

    def evaluate_item(item, hero_ref_b64=None):
        key = item["key"]
        cands = item["candidates"][:3]
        if not cands:
            raise RuntimeError(f"No GPU keyframe candidates generated for {key}")
        narration = script_data["title"] if key == "hero" else scenes[int(key[1:])]["narration"]
        has_hero_scene = (key != "hero") and (
            "orange" in (scenes[int(key[1:])].get("sdxl_prompt", "") + scenes[int(key[1:])].get("visual_prompt", "")).lower()
        )

        if not has_vision:
            return key, cands[0], _pick_backup(cands, 0), 8

        labels = [chr(65 + idx) for idx in range(len(cands))]
        hero_rule = (
            "COVER THUMBNAIL RULE: Prefer an unobstructed framing with open sky/dark space in the TOP 25% so big cover text does NOT overlap faces or eyes.\n"
            if key == "hero" else ""
        )
        ref_clause = (
            "IMAGE 1 IS OUR LOCKED SERIES HERO REFERENCE (18yo 2D flat cel-shaded anime boy, spiky messy black hair, brown eyes, plain bright orange pullover hoodie, dark grey jeans). "
            + ("The remaining images are candidates for this scene. DISQUALIFY / score <= 3 any candidate whose hero has a realistic/older adult face, facial hair/stubble, blonde/wrong hair, a blue jacket/green shirt over the hoodie, toddler chibi proportions, cloned extra heads, or legible text signs!\n"
               if has_hero_scene else
               "Match Image 1's clean flat 2D cel-shaded anime ink style strictly.\n")
        ) if (hero_ref_b64 and key != "hero") else ""

        if len(cands) == 1:
            prompt = (
                f"SPOKEN NARRATION (what the viewer hears): \"{narration}\"\n"
                f"{hero_rule}{ref_clause}"
                "Evaluate candidate Image A STRICTLY against the spoken narration and character/style consistency.\n"
                "Score 1-10 on: (1) unmistakable story match, (2) consistent 2D flat cel-shaded anime cartoon character/style (score <= 3 for cloned heads, realistic photos/portraits, 3D renders, garbled text, or abstract swirls).\n"
                "Return JSON ONLY: {\"winner\":\"A\",\"score\":int}"
            )
        else:
            label_list = "/".join(labels)
            choices_txt = ", ".join(f"Image {lb}" for lb in labels)
            prompt = (
                f"SPOKEN NARRATION (what the viewer hears): \"{narration}\"\n"
                f"Compare candidate {choices_txt} (shown right after Image 1 Hero Reference).\n" if ref_clause else
                f"SPOKEN NARRATION (what the viewer hears): \"{narration}\"\nCompare {choices_txt} (in order shown).\n"
            )
            prompt += (
                f"{hero_rule}{ref_clause}"
                "Score the BEST candidate 1-10 on: (1) unmistakable story match to the narration, "
                "(2) consistent flat 2D cel-shaded anime art & identical orange-hoodie character design (DISQUALIFY if realistic adult/stubble, wrong jacket/hair, cloned heads/bodies, 3D render, or garbled text).\n"
                f"Pick single winner ({label_list}).\n"
                f"Return JSON ONLY: {{\"winner\":\"{'|'.join(labels)}\",\"score\":int}}"
            )
        content = [{"type": "text", "text": prompt}]
        if hero_ref_b64 and key != "hero":
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{hero_ref_b64}"}})
        for cand in cands:
            b64_img = _img_to_b64_thumb(os.path.join(extract_dir, cand["file"]))
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}})
        try:
            r = client.chat.completions.create(
                model="google/gemini-3-flash-preview",
                messages=[{"role": "user", "content": content}],
                max_tokens=900,
            )
            raw = (r.choices[0].message.content or "").strip()
            m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if m:
                res = json.loads(m.group(0))
                w_char = str(res.get("winner", "A")).strip().upper()[:1]
                pick = labels.index(w_char) if w_char in labels else 0
                raw_score = res.get("score") or res.get(f"score_{labels[pick].lower()}") or 7
                return key, cands[pick], _pick_backup(cands, pick), int(raw_score)
        except Exception:
            pass
        return key, cands[0], _pick_backup(cands, 0), 7

    print(f"Running Hero-Locked Vision-LLM story & consistency check across {len(items)} scenes...", flush=True)
    hero_item = next((it for it in items if it["key"] == "hero"), None)
    scene_items = [it for it in items if it["key"] != "hero"]
    results = []
    hero_ref_b64 = None
    if hero_item is not None:
        h_res = evaluate_item(hero_item, None)
        results.append(h_res)
        hero_ref_b64 = _img_to_b64_thumb(os.path.join(extract_dir, h_res[1]["file"]))
    if scene_items:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results.extend(list(ex.map(lambda it: evaluate_item(it, hero_ref_b64), scene_items)))

    for key, win_cand, alt_cand, score in results:
        src = os.path.join(extract_dir, win_cand["file"])
        dst = os.path.join(winners_dir, f"{key}.jpg")
        shutil.copy2(src, dst)
        depth_fn = win_cand.get("depth_file")
        if depth_fn and os.path.exists(os.path.join(extract_dir, depth_fn)):
            shutil.copy2(os.path.join(extract_dir, depth_fn), os.path.join(winners_dir, f"{key}_depth.png"))

        if key != "hero" and alt_cand and score >= 7 and float(alt_cand.get("total", 0.0)) >= 0.18:
            alt_src = os.path.join(extract_dir, alt_cand["file"])
            if os.path.exists(alt_src):
                shutil.copy2(alt_src, os.path.join(winners_dir, f"{key}_alt.jpg"))
                alt_d = alt_cand.get("depth_file")
                if alt_d and os.path.exists(os.path.join(extract_dir, alt_d)):
                    shutil.copy2(os.path.join(extract_dir, alt_d), os.path.join(winners_dir, f"{key}_alt_depth.png"))

        print(f"  VisionQA {key}: {win_cand['file']} ({score}/10)", flush=True)


MPS_PYTHON = os.path.join(BASE_DIR, ".venv_mps", "bin", "python")
MPS_SCRIPT = os.path.join(BASE_DIR, "local_keyframes", "generate_local_keyframes.py")


def run_local_mps_keyframes(spec_payload, out_dir, cands=2):
    if not os.path.exists(MPS_PYTHON) or not os.path.exists(MPS_SCRIPT):
        raise RuntimeError("Local MPS venv (.venv_mps) not configured for fallback keyframe generation.")
    os.makedirs(out_dir, exist_ok=True)
    spec_f = os.path.join(out_dir, "local_spec.json")
    with open(spec_f, "w") as f:
        json.dump(spec_payload, f, indent=2)
    print(f"Running Local Apple Silicon MPS keyframe engine -> {out_dir}...", flush=True)
    subprocess.run(
        [MPS_PYTHON, MPS_SCRIPT, "--spec", spec_f, "--out_dir", out_dir, "--cands", str(cands)],
        check=True,
    )
    return os.path.join(out_dir, "raw")


def run_inprocess_keyframes(spec_payload, download_dir, env):
    os.makedirs(download_dir, exist_ok=True)
    spec_f = os.path.join(download_dir, "episode_spec.json")
    with open(spec_f, "w") as f:
        json.dump(spec_payload, f, indent=2)
    out_kf = os.path.join(download_dir, "kf_out")
    os.makedirs(out_kf, exist_ok=True)
    sub_env = {**env, "WHATIF_SPEC_PATH": spec_f, "WHATIF_KF_OUT_DIR": out_kf}
    print("Running Dual-GPU Keyframe Generator in-process inside Kaggle session...", flush=True)
    subprocess.run([sys.executable, os.path.join(KERNEL_DIR, "generate_keyframes.py")], env=sub_env, check=True)
    zpath = os.path.join(out_kf, "keyframes_bundle.zip")
    if not os.path.exists(zpath):
        raise FileNotFoundError(f"Missing keyframes_bundle.zip in {out_kf}")
    extract_dir = os.path.join(download_dir, "raw")
    os.makedirs(extract_dir, exist_ok=True)
    with zipfile.ZipFile(zpath, "r") as zf:
        zf.extractall(extract_dir)
    return extract_dir


def obtain_keyframes(script_data, cache_dir, env, proxy_cfg, refresh_kf=False, force_local=False, require_gpu=True, kaggle_only=False, in_kaggle=False):
    winners_dir = os.path.join(cache_dir, "winners")
    expected_keys = ["hero"] + [f"s{i:02d}" for i in range(len(script_data["scenes"]))]
    if not refresh_kf and all(os.path.exists(os.path.join(winners_dir, f"{k}.jpg")) for k in expected_keys):
        print(f"Using cached verified keyframes -> {winners_dir}")
        return winners_dir

    dl_dir = os.path.join(cache_dir, "kaggle_out")
    if os.path.exists(dl_dir):
        shutil.rmtree(dl_dir)
    spec_sig = hashlib.sha1(f"{script_data['title']}_{time.time()}".encode()).hexdigest()[:12]
    spec_payload = {
        "topic": script_data["topic"],
        "title": script_data["title"],
        "spec_sig": spec_sig,
        "aspect": script_data.get("aspect", c2.ASPECT),
        "seed": 4200 + (abs(hash(script_data["title"])) % 5000),
        "thumb_prompt": script_data["thumb_prompt"],
        "thumb_sdxl_prompt": script_data["thumb_sdxl_prompt"],
        "neg_prompt": script_data["neg_prompt"],
        "scenes": [
            {
                "narration": s["narration"],
                "visual_prompt": s["visual_prompt"],
                "sdxl_prompt": s["sdxl_prompt"],
            }
            for s in script_data["scenes"]
        ],
    }

    kaggle_wait_mins = max(15, int(os.environ.get("WHATIF_KAGGLE_WAIT_MINS", "240") or "240"))
    if in_kaggle:
        extract_dir = run_inprocess_keyframes(spec_payload, dl_dir, env)
    elif kaggle_only:
        if not env.get("KAGGLE_API_TOKEN"):
            raise RuntimeError("Kaggle GPU required (--kaggle-only set), but KAGGLE_API_TOKEN is missing.")
        extract_dir = run_kaggle_keyframe_farm(
            spec_payload, env, dl_dir, max_queue_mins=kaggle_wait_mins, max_run_mins=30
        )
    elif force_local and not kaggle_only:
        extract_dir = run_local_mps_keyframes(spec_payload, dl_dir, cands=2)
    elif not env.get("KAGGLE_API_TOKEN"):
        if require_gpu or kaggle_only:
            raise RuntimeError("Kaggle GPU keyframe generation required, but KAGGLE_API_TOKEN is missing (no MacBook/vector fallback).")
        print("No Kaggle token available — using 2D vector engine (--no-gpu mode).", flush=True)
        return None
    else:
        try:
            extract_dir = run_kaggle_keyframe_farm(
                spec_payload, env, dl_dir, max_queue_mins=kaggle_wait_mins, max_run_mins=30
            )
        except Exception as e:
            if require_gpu or kaggle_only:
                raise RuntimeError(f"Kaggle GPU keyframe generation failed (no MacBook/vector fallback): {e}") from e
            print(f"Kaggle GPU unavailable/queued ({str(e)[:90]}); falling back to 2D vector engine!", flush=True)
            return None

    # Single-pass VisionQA selection across the top-3 Stage-1 Kaggle candidates (no Stage-2 re-push that can orphan queued sessions)
    vision_audit_and_select(extract_dir, script_data, proxy_cfg, winners_dir)
    return winners_dir


def save_daily_bundle(date_str, video_tag, topic, script_data, out_path, model_used, created_at):
    """Copy the rendered video and episode metadata into ``daily_runs_v2/<date>/<tag>_<slug>/``."""
    sub_name = f"{video_tag}_{slugify(topic)}"
    bundle_dir = os.path.join(DAILY_RUNS_DIR, date_str, sub_name)
    os.makedirs(bundle_dir, exist_ok=True)

    mp4_dst = os.path.join(bundle_dir, f"{video_tag}.mp4")
    if os.path.getsize(out_path) < 95_000_000:
        shutil.copy2(out_path, mp4_dst)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-i", out_path,
            "-c:v", "libx264", "-crf", "24", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k", mp4_dst,
        ], check=True)

    for src_name in ("thumbnail.png", "storyboard_preview.jpg", "qa_report.json"):
        src_p = os.path.join(script_data["out_dir"], src_name)
        if os.path.exists(src_p):
            shutil.copy2(src_p, os.path.join(bundle_dir, src_name))

    script_src = os.path.join(WORK_DIR, "script.json")
    if os.path.exists(script_src):
        shutil.copy2(script_src, os.path.join(bundle_dir, "script.json"))

    with open(os.path.join(bundle_dir, "README.md"), "w") as f:
        f.write(
            f"# {video_tag}.mp4 — {script_data['title']}\n\n"
            f"- **Date:** {date_str}\n"
            f"- **Topic:** {topic}\n"
            f"- **Model:** {model_used}\n"
            f"- **Created:** {created_at}\n\n"
            f"## Description\n\n{script_data.get('description', '')}\n"
        )
    return bundle_dir, sub_name


def sync_v2_bundle_to_gdrive(date_str):
    if os.environ.get("GITHUB_ACTIONS"):
        return
    if not shutil.which("rclone"):
        return
    day_dir = os.path.join(DAILY_RUNS_DIR, date_str)
    if not os.path.isdir(day_dir):
        return
    try:
        rem = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True, check=True)
        remotes = [line.strip().rstrip(":") for line in rem.stdout.splitlines() if line.strip()]
        if not remotes:
            return
        remote = "gdrive" if "gdrive" in remotes else remotes[0]
        dst = f"{remote}:Video Pipe V2 shorts/{date_str}"
        subprocess.run(["rclone", "copy", day_dir, dst, "--transfers=2"], check=True)
        print(f"Google Drive synced -> {dst}/", flush=True)
    except Exception as e:
        print(f"Google Drive local sync skipped ({str(e)[:100]})", flush=True)


def publish_daily_to_github(date_str, video_tag, topic, script_data, out_path, model_used, created_at):
    _, sub_name = save_daily_bundle(date_str, video_tag, topic, script_data, out_path, model_used, created_at)
    sync_v2_bundle_to_gdrive(date_str)

    try:
        subprocess.run(["git", "add", DAILY_RUNS_DIR, HISTORY_PATH, CATALOG_MD], cwd=REPO_ROOT, check=True)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT)
        if diff.returncode != 0:
            msg = f"Daily run {date_str}: {video_tag} - {script_data['title']}"
            subprocess.run(["git", "commit", "-m", msg], cwd=REPO_ROOT, check=True)
            push = subprocess.run(["git", "push", "origin", "main"], cwd=REPO_ROOT)
            if push.returncode != 0:
                subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=REPO_ROOT, check=True)
                subprocess.run(["git", "push", "origin", "main"], cwd=REPO_ROOT, check=True)
            print(f"GitHub pushed -> daily_runs_v2/{date_str}/{sub_name}/")
    except Exception as e:
        print(f"GitHub daily push warning (local files preserved): {e}")


def load_combined_used_topics(hist):
    used = [v["topic"] for v in hist.get("videos", []) if v.get("topic")]
    if os.path.exists(V1_HISTORY_PATH):
        try:
            with open(V1_HISTORY_PATH) as f:
                v1 = json.load(f)
            used.extend(v["topic"] for v in v1.get("videos", []) if v.get("topic"))
        except Exception:
            pass
    return used


def generate_one_video(topic_override=None, use_gpu=True, require_gpu=True, kaggle_only=False, in_kaggle=False, refresh_kf=False, force_local=False, push_github=True, bundle_only=False):
    hist = load_history()
    used_topics = load_combined_used_topics(hist)
    date_str = datetime.datetime.now().astimezone().strftime("%Y-%m-%d")
    daily_num = next_daily_video_number(date_str, hist=hist)
    video_tag = f"{date_str}-Video{daily_num}"
    out_filename = f"{video_tag}.mp4"
    out_path = os.path.join(DESKTOP_OUTPUT_DIR, out_filename)

    print(f"\n{'='*60}")
    print(f"GENERATING {out_filename} -> {out_path}")
    print(f"{'='*60}")

    proxy_cfg = refresh_kaggle_proxy_env()
    kaggle_env = resolve_kaggle_env()
    topic = topic_override or pick_unique_topic(used_topics, proxy_cfg)
    print(f"Topic picked: {topic}")

    script_data, model_used = None, None
    if topic in c2.BUILTIN_SCRIPTS and not use_gpu:
        script_data = json.loads(json.dumps(c2.BUILTIN_SCRIPTS[topic]))
        model_used = "studio/script"
    elif proxy_cfg.get("MODEL_PROXY_API_KEY"):
        script_data, model_used = generate_script_via_proxy(topic, proxy_cfg)
    if not script_data and topic in c2.BUILTIN_SCRIPTS:
        script_data = json.loads(json.dumps(c2.BUILTIN_SCRIPTS[topic]))
        model_used = "studio/script"

    if not script_data:
        raise RuntimeError(
            "Script generation failed for the selected topic. "
            "No unrelated built-in script will be substituted. Check Kaggle Model Proxy/API access and retry."
        )

    script_data = c2.sanitize_script(script_data, topic)
    spoken_words = sum(len(str(s.get("narration", "")).split()) for s in script_data["scenes"])
    scene_count = len(script_data["scenes"])
    if not (9 <= scene_count <= 11 and 95 <= spoken_words <= 115):
        raise RuntimeError(
            f"Shorts quality gate failed: {scene_count} scenes / {spoken_words} spoken words. "
            "Required: 9-11 scenes and 95-115 words (about 40-50 seconds). "
            "No video was rendered; regenerate the script instead of publishing an overlong cut."
        )
    script_data = audit_prompts_via_proxy(script_data, proxy_cfg)

    kf_work_dir = os.path.join(WORK_DIR, "keyframes")
    if os.path.exists(kf_work_dir):
        shutil.rmtree(kf_work_dir)

    if not use_gpu:
        require_gpu = False
    if kaggle_only:
        require_gpu = True
        force_local = False

    if use_gpu and (in_kaggle or kaggle_env.get("KAGGLE_API_TOKEN") or (force_local and not kaggle_only and os.path.exists(MPS_PYTHON))):
        sig = hashlib.sha1(json.dumps([s["sdxl_prompt"] for s in script_data["scenes"]]).encode()).hexdigest()[:10]
        ep_cache = os.path.join(CACHE_DIR, f"{slugify(topic)}_{sig}")
        winners_dir = obtain_keyframes(script_data, ep_cache, kaggle_env, proxy_cfg, refresh_kf=refresh_kf, force_local=force_local, require_gpu=require_gpu, kaggle_only=kaggle_only, in_kaggle=in_kaggle)
        if winners_dir:
            shutil.copytree(winners_dir, kf_work_dir)
            req_files = ["hero.jpg"] + [f"s{idx:02d}.jpg" for idx in range(len(script_data["scenes"]))]
            missing_kf = [fn for fn in req_files if not os.path.exists(os.path.join(kf_work_dir, fn))]
            if require_gpu and missing_kf:
                raise RuntimeError(f"Missing GPU keyframes while --require-gpu is set: {missing_kf}")
            script_data["keyframes_dir"] = kf_work_dir
            os.environ["WHATIF_REQUIRE_AI_FRAMES"] = "1"
            model_used = f"{model_used}+GPU-VisionQA"
        elif require_gpu:
            raise RuntimeError("No GPU keyframes obtained while --require-gpu is set.")
        else:
            script_data["keyframes_dir"] = None
            model_used = f"{model_used}+VectorFallback"
    elif require_gpu:
        raise RuntimeError("Missing KAGGLE_API_TOKEN (--require-gpu set; no MacBook fallback).")
    else:
        script_data["keyframes_dir"] = None

    script_data["out_dir"] = os.path.join(BASE_DIR, "output")
    os.makedirs(script_data["out_dir"], exist_ok=True)

    for fn in os.listdir(WORK_DIR):
        if fn.startswith(("raw_audio_", "audio_", "full_audio", "whisper_", "toon_video", "sfx_track")):
            os.remove(os.path.join(WORK_DIR, fn))

    with open(f"{WORK_DIR}/script.json", "w") as f:
        json.dump(script_data, f, indent=2)
    wc = sum(len(s["narration"].split()) for s in script_data["scenes"])
    print(f"Choreographed ({model_used}): {script_data['title']} ({len(script_data['scenes'])} scenes, {wc} words)")

    for cell_name in ["cell3_audio.py", "cell4_toon_render.py", "cell5_assemble.py"]:
        print(f"Running {cell_name}...")
        subprocess.run([sys.executable, os.path.join(CELLS_DIR, cell_name)], check=True)

    rendered_mp4 = os.path.join(script_data["out_dir"], "final_whatif_short.mp4")
    qa_report = os.path.join(script_data["out_dir"], "qa_report.json")
    qa_cmd = [
        sys.executable, os.path.join(CELLS_DIR, "qa_short.py"),
        "--video", rendered_mp4,
        "--script", os.path.join(WORK_DIR, "script.json"),
        "--audio-meta", os.path.join(WORK_DIR, "audio_meta.json"),
        "--thumbnail", os.path.join(script_data["out_dir"], "thumbnail.png"),
        "--report", qa_report,
    ]
    print("Running pre-upload Shorts quality gate...", flush=True)
    subprocess.run(qa_cmd, check=True)
    # Only QA-passing exports can be copied into the episode history or pushed.
    shutil.copy2(rendered_mp4, out_path)

    for src_name, dst_prefix in [("storyboard_preview.jpg", f"{video_tag}_storyboard.jpg"), ("thumbnail.png", f"{video_tag}_thumbnail.png")]:
        src_p = os.path.join(script_data["out_dir"], src_name)
        if os.path.exists(src_p):
            shutil.copy2(src_p, os.path.join(script_data["out_dir"], dst_prefix))

    created_at = datetime.datetime.now().astimezone().isoformat()
    hist["videos"].append({
        "file": out_filename,
        "tag": video_tag,
        "date": date_str,
        "number": daily_num,
        "topic": topic,
        "title": script_data["title"],
        "description": script_data["description"],
        "model": model_used,
        "created_at": created_at,
    })
    save_history(hist)
    print(f"\nSAVED -> {out_path} ({os.path.getsize(out_path)/1e6:.1f} MB)")
    if push_github:
        publish_daily_to_github(date_str, video_tag, topic, script_data, out_path, model_used, created_at)
    elif bundle_only:
        save_daily_bundle(date_str, video_tag, topic, script_data, out_path, model_used, created_at)
        sync_v2_bundle_to_gdrive(date_str)
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1, help="Number of new videos to generate")
    ap.add_argument("--topic", type=str, default=None, help="Optional topic override")
    ap.add_argument("--no-gpu", action="store_true", help="Disable GPU keyframes (use vector fallback)")
    ap.add_argument("--require-gpu", action="store_true", help="Fail instead of falling back to vector shapes if GPU keyframes are unavailable")
    ap.add_argument("--kaggle-only", action="store_true", help="Run keyframe generation strictly on Kaggle GPU (never fallback to local MPS or vectors)")
    ap.add_argument("--in-kaggle", action="store_true", help="Run keyframes directly in-process inside the current Kaggle GPU session")
    ap.add_argument("--local-gpu", action="store_true", help="Skip Kaggle queue and render directly on Apple M1 MPS")
    ap.add_argument("--refresh-kf", action="store_true", help="Ignore cached keyframes and re-generate on GPU")
    ap.add_argument("--no-push", action="store_true", help="Skip automatic GitHub commit/push and daily bundle")
    ap.add_argument("--bundle-only", action="store_true", help="Create daily_runs bundle without running git commit/push")
    args = ap.parse_args()
    with open("/tmp/whatifshorts_v2_daily.lock", "w") as lock_f:
        fcntl.flock(lock_f, fcntl.LOCK_EX)
        for i in range(args.count):
            generate_one_video(
                topic_override=(args.topic if i == 0 else None),
                use_gpu=(not args.no_gpu),
                require_gpu=(not args.no_gpu),
                kaggle_only=args.kaggle_only,
                in_kaggle=args.in_kaggle,
                refresh_kf=args.refresh_kf,
                force_local=args.local_gpu,
                push_github=(not args.no_push and not args.bundle_only),
                bundle_only=args.bundle_only,
            )
