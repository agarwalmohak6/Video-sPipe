"""
WhatIfShorts — Dual-GPU Clean 2D Cartoon Keyframe & CLIP Verification Farm
Runs on Kaggle 2x NVIDIA T4 GPUs (~3.5-4.5 min total):
  1) Pre-warms SDXL-VAE-fp16-fix + DreamShaper-XL-v2-Turbo + CLIP ViT-B/32 in /tmp/hf_cache
  2) Generates 3 diverse crisp 768x1344 cartoon candidates per scene (8-9 steps) across 2 T4 GPUs
  3) Scores every candidate via CLIP semantic text-image alignment + Laplacian sharpness + anti-chaos filter
  4) Auto-retries low-scoring/blurry scenes immediately in-VRAM with 4th backup seed & stronger CFG
  5) Packs top-3 keyframes per scene into keyframes_bundle.zip + keyframes_contact.jpg cleanly into /kaggle/working/
"""
import concurrent.futures
import json
import math
import os
import subprocess
import sys
import time
import zipfile

os.environ["HF_HOME"] = "/tmp/hf_cache"
os.environ["TMPDIR"] = "/tmp"
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

WORK_DIR = "/tmp/kf_work"
RAW_DIR = f"{WORK_DIR}/raw"
os.makedirs(RAW_DIR, exist_ok=True)
OUT_DIR = os.environ.get("WHATIF_KF_OUT_DIR") or ("/kaggle/working" if os.path.exists("/kaggle/working") else os.path.abspath("output_kf"))
os.makedirs(OUT_DIR, exist_ok=True)

for pkg, mod in [
    ("diffusers", "diffusers"),
    ("transformers", "transformers"),
    ("accelerate", "accelerate"),
    ("safetensors", "safetensors"),
    ("huggingface-hub", "huggingface_hub"),
    ("opencv-python-headless", "cv2"),
    ("Pillow", "PIL"),
]:
    try:
        __import__(mod)
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", pkg], check=True)

import cv2
import numpy as np
import torch
from huggingface_hub import login as hf_login, snapshot_download
from huggingface_hub.utils import logging as hf_logging
from PIL import Image


def configure_hf_auth():
    tok = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if not tok:
        try:
            from kaggle_secrets import UserSecretsClient
            tok = (UserSecretsClient().get_secret("HF_TOKEN") or "").strip() or None
        except Exception:
            tok = None
    if tok:
        os.environ["HF_TOKEN"] = tok
        try:
            hf_login(token=tok, add_to_git_credential=False)
            print("HF Hub  : Authenticated via HF_TOKEN", flush=True)
            return
        except Exception as e:
            print(f"HF Hub  : Token login skipped ({e})", flush=True)
    os.environ["HF_HUB_VERBOSITY"] = "error"
    hf_logging.set_verbosity_error()
    print("HF Hub  : Public unauthenticated mode", flush=True)


configure_hf_auth()


def find_spec():
    candidates = []
    if os.environ.get("WHATIF_SPEC_PATH"):
        candidates.append(os.environ["WHATIF_SPEC_PATH"])
    candidates += [
        "/kaggle/input/whatif-shorts-v2-spec/episode_spec.json",
        "/kaggle/input/datasets/mohakagarwal15/whatif-shorts-v2-spec/episode_spec.json",
        "/kaggle/input/whatif-shorts-spec/episode_spec.json",
        "/kaggle/input/datasets/mohakagarwal15/whatif-shorts-spec/episode_spec.json",
        "episode_spec.json",
        "../kaggle_dataset/episode_spec.json",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    raise FileNotFoundError("episode_spec.json not found in /kaggle/input or local workspace")


spec_path = find_spec()
with open(spec_path) as f:
    spec = json.load(f)

ASPECT = spec.get("aspect", "9:16")
W_GEN, H_GEN = (768, 1344) if ASPECT == "9:16" else (1344, 768)
NEG_PROMPT = spec.get(
    "neg_prompt",
    "text, letters, typography, watermark, logo, signature, photorealistic, 3d, cgi, blurry, fuzzy, abstract swirl, vortex, paint splatter, deformed face, extra limbs, ugly, lowres",
)
scenes = spec["scenes"]
n_gpus = torch.cuda.device_count()
print("=" * 60, flush=True)
print(f"Hardware: {n_gpus} x {torch.cuda.get_device_name(0) if n_gpus else 'CPU'}", flush=True)
print(f"Episode : {spec.get('title')} ({len(scenes)} scenes @ {W_GEN}x{H_GEN})", flush=True)
print("=" * 60, flush=True)

t_dl = time.time()
print("\n[Stage 1/3] Pre-warming DreamShaper-XL-Turbo + VAE + CLIP cache...", flush=True)
VAE_DIR = snapshot_download("madebyollin/sdxl-vae-fp16-fix", allow_patterns=["*.json", "*.safetensors"])
DSXL_DIR = snapshot_download(
    "Lykon/dreamshaper-xl-v2-turbo",
    allow_patterns=["model_index.json", "*/*.json", "*/*.txt", "*/*.fp16.safetensors"],
)
CLIP_DIR = snapshot_download(
    "openai/clip-vit-base-patch32",
    ignore_patterns=["*.h5", "*.ot", "*.msgpack", "*flax*"],
)
print(f"Models cached cleanly in {time.time() - t_dl:.1f}s.", flush=True)

WORKER_CODE = r'''
import json, os, sys, time
os.environ["HF_HOME"] = "/tmp/hf_cache"
if not os.environ.get("HF_TOKEN"):
    os.environ["HF_HUB_VERBOSITY"] = "error"

import cv2
import numpy as np
import torch
from diffusers import AutoencoderKL, AutoPipelineForText2Image, DPMSolverMultistepScheduler
from transformers import CLIPModel, CLIPProcessor
from huggingface_hub.utils import logging as hf_logging
if not os.environ.get("HF_TOKEN"):
    hf_logging.set_verbosity_error()

with open(sys.argv[1]) as f:
    cfg = json.load(f)

t0 = time.time()
vae = AutoencoderKL.from_pretrained(cfg["vae_dir"], torch_dtype=torch.float16)
try:
    pipe = AutoPipelineForText2Image.from_pretrained(
        cfg["dsxl_dir"], vae=vae, torch_dtype=torch.float16, variant="fp16", use_safetensors=True
    )
except Exception:
    pipe = AutoPipelineForText2Image.from_pretrained(
        cfg["dsxl_dir"], vae=vae, torch_dtype=torch.float16, use_safetensors=True
    )
pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config)
pipe = pipe.to("cuda")
if hasattr(pipe, "enable_vae_slicing"):
    pipe.enable_vae_slicing()
if hasattr(pipe, "enable_attention_slicing"):
    pipe.enable_attention_slicing("max")
pipe.set_progress_bar_config(disable=True)

clip_model = CLIPModel.from_pretrained(cfg["clip_dir"]).to("cuda").eval()
clip_proc = CLIPProcessor.from_pretrained(cfg["clip_dir"])
BAD_PENALTIES = [
    "abstract swirling paint texture without recognizable objects",
    "deformed distorted face mutated extra limbs cloned duplicate boy",
    "photorealistic realistic human face skin pores beard stubble adult man",
    "chibi toddler child wrong outfit blue jacket blonde hair text label",
]
HERO_EMBED_T = None
if cfg.get("hero_embed"):
    t_he = torch.tensor(cfg["hero_embed"], dtype=torch.float32, device="cuda")
    HERO_EMBED_T = (t_he / t_he.norm().clamp(min=1e-6)).unsqueeze(1)
print(f"[{cfg['gpu_label']}] Pipelines ready in {time.time()-t0:.1f}s ({len(cfg['jobs'])} jobs, hero_lock={'ON' if HERO_EMBED_T is not None else 'OFF'})", flush=True)


def score_image(pil_img, pos_text, has_hero=False):
    gray = np.asarray(pil_img.convert("L"), dtype=np.uint8)
    std_luma = float(np.std(gray))
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    hsv = np.asarray(pil_img.convert("HSV"), dtype=np.uint8)
    sat_mean = float(np.mean(hsv[:, :, 1]))

    texts = [pos_text[:280]] + BAD_PENALTIES
    inputs = clip_proc(text=texts, images=pil_img, return_tensors="pt", padding=True, truncation=True).to("cuda")
    with torch.no_grad():
        out = clip_model(**inputs)
        # Cosine similarity on [-1, 1] scaled reasonably
        img_f = out.image_embeds / out.image_embeds.norm(dim=-1, keepdim=True)
        txt_f = out.text_embeds / out.text_embeds.norm(dim=-1, keepdim=True)
        sims = (img_f @ txt_f.T)[0].float().cpu().numpy()
        img_vec = img_f[0].float().cpu().tolist()
        hero_sim = float((img_f.float() @ HERO_EMBED_T)[0, 0].item()) if (HERO_EMBED_T is not None and has_hero) else 0.0

    pos_sim = float(sims[0])
    bad_sim = float(np.max(sims[1:]))
    sharp_bonus = min(1.0, lap_var / 250.0) * 0.04
    hero_bonus = (0.42 * hero_sim) if (HERO_EMBED_T is not None and has_hero) else 0.0
    luma_ok = (std_luma >= 20.0) and (lap_var >= 85.0) and (sat_mean >= 18.0)
    total = pos_sim - 0.35 * bad_sim + sharp_bonus + hero_bonus - (0.15 if not luma_ok else 0.0)
    return {
        "total": round(total, 4),
        "pos_sim": round(pos_sim, 4),
        "bad_sim": round(bad_sim, 4),
        "hero_sim": round(hero_sim, 4),
        "std_luma": round(std_luma, 1),
        "lap_var": round(lap_var, 1),
        "ok": luma_ok and pos_sim >= 0.21,
    }, img_vec


def gen_one(prompt, neg, seed, steps=8, gs=2.1):
    gen = torch.Generator("cuda").manual_seed(seed)
    return pipe(
        prompt=prompt,
        negative_prompt=neg,
        width=cfg["width"],
        height=cfg["height"],
        num_inference_steps=steps,
        guidance_scale=gs,
        generator=gen,
    ).images[0]


results = []
hero_emit_vec = None
for job in cfg["jobs"]:
    key = job["key"]
    has_hero = bool(job.get("has_hero", False))
    t_j = time.time()
    cands = []
    for tag, seed_off, steps, gs in [("a", 11, 8, 2.1), ("b", 59, 8, 2.3), ("c", 173, 9, 2.4)]:
        im = gen_one(job["sdxl_prompt"], cfg["neg_prompt"], job["base_seed"] + seed_off, steps=steps, gs=gs)
        sc, ivec = score_image(im, job["visual_prompt"], has_hero=has_hero)
        cands.append((sc["total"], tag, im, sc, ivec))

    best_score = max(c[0] for c in cands)
    best_ok = any(c[3]["ok"] for c in cands)
    low_hero = (HERO_EMBED_T is not None and has_hero and max(c[3]["hero_sim"] for c in cands) < 0.72)
    if (not best_ok) or best_score < 0.18 or low_hero:
        im_d = gen_one(job["sdxl_prompt"], cfg["neg_prompt"], job["base_seed"] + 777, steps=10, gs=2.6)
        sc_d, ivec_d = score_image(im_d, job["visual_prompt"], has_hero=has_hero)
        cands.append((sc_d["total"], "d", im_d, sc_d, ivec_d))

    cands.sort(key=lambda x: x[0], reverse=True)
    if key == "hero" and cfg.get("hero_embed_out"):
        hero_emit_vec = cands[0][4]
    saved_files = []
    suffixes = ("a", "b", "c")
    for rank, (_, _, im, sc, _) in enumerate(cands[:3]):
        suffix = suffixes[rank]
        fname = f"{key}_{suffix}.jpg"
        im.save(os.path.join(cfg["raw_dir"], fname), quality=95, subsampling=0)
        saved_files.append({"file": fname, **sc})

    results.append({"key": key, "candidates": saved_files})
    top = saved_files[0]
    print(
        f"[{cfg['gpu_label']}] {key}: top_clip={top['pos_sim']} (hero={top['hero_sim']}, bad={top['bad_sim']}, lap={top['lap_var']}) in {time.time()-t_j:.1f}s",
        flush=True,
    )

with open(cfg["manifest_out"], "w") as f:
    json.dump(results, f, indent=2)
if hero_emit_vec is not None and cfg.get("hero_embed_out"):
    with open(cfg["hero_embed_out"], "w") as f:
        json.dump(hero_emit_vec, f)
'''

worker_script = f"{WORK_DIR}/kf_worker.py"
with open(worker_script, "w") as f:
    f.write(WORKER_CODE)

jobs = []
hero_job = None
if not spec.get("skip_hero", False):
    hero_sdxl = spec.get("thumb_sdxl_prompt") or spec.get("thumb_prompt", "")
    hero_job = {
        "key": "hero",
        "sdxl_prompt": hero_sdxl,
        "visual_prompt": spec.get("thumb_prompt") or spec.get("title", ""),
        "base_seed": int(spec.get("seed", 4200)) + 9000,
        "has_hero": ("orange pullover hoodie" in hero_sdxl.lower() or "orange hoodie" in hero_sdxl.lower()),
    }
    jobs.append(hero_job)

scene_jobs = []
for i, sc in enumerate(scenes):
    sdxl_p = sc.get("sdxl_prompt") or sc.get("visual_prompt") or sc.get("narration", "")
    jb = {
        "key": f"s{i:02d}",
        "sdxl_prompt": sdxl_p,
        "visual_prompt": sc.get("visual_prompt") or sc.get("narration", ""),
        "base_seed": int(spec.get("seed", 4200)) + i * 101,
        "has_hero": ("orange pullover hoodie" in sdxl_p.lower() or "orange hoodie" in sdxl_p.lower()),
    }
    scene_jobs.append(jb)
    jobs.append(jb)

worker_count = max(1, min(2, n_gpus))
t_gen = time.time()


def run_worker(gpu_idx, shard_jobs, hero_embed=None, hero_embed_out=None, tag=None):
    suffix = tag or f"gpu{gpu_idx}"
    cfg_path = f"{WORK_DIR}/cfg_{suffix}.json"
    mf_path = f"{WORK_DIR}/manifest_{suffix}.json"
    with open(cfg_path, "w") as f:
        json.dump(
            {
                "gpu_label": f"GPU {gpu_idx}",
                "vae_dir": VAE_DIR,
                "dsxl_dir": DSXL_DIR,
                "clip_dir": CLIP_DIR,
                "width": W_GEN,
                "height": H_GEN,
                "neg_prompt": NEG_PROMPT,
                "raw_dir": RAW_DIR,
                "manifest_out": mf_path,
                "hero_embed": hero_embed,
                "hero_embed_out": hero_embed_out,
                "jobs": shard_jobs,
            },
            f,
        )
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = str(gpu_idx)
    subprocess.run([sys.executable, worker_script, cfg_path], env=env, check=True)
    with open(mf_path) as f:
        return json.load(f)


all_manifests = []
hero_embed_vec = None
if hero_job is not None:
    print("\n[Stage 2a/3] Generating Hero Character Reference Anchor first...", flush=True)
    hero_embed_path = f"{WORK_DIR}/hero_embed.json"
    all_manifests.extend(run_worker(0, [hero_job], hero_embed_out=hero_embed_path, tag="hero_ref"))
    if os.path.exists(hero_embed_path):
        with open(hero_embed_path) as f:
            hero_embed_vec = json.load(f)

shards = [scene_jobs[w::worker_count] for w in range(worker_count)]
print(f"\n[Stage 2b/3] Generating {len(scene_jobs)} hero-locked scenes across {worker_count} GPU(s)...", flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as ex:
    futs = [ex.submit(run_worker, idx, shards[idx], hero_embed_vec) for idx in range(worker_count) if shards[idx]]
    for fut in futs:
        all_manifests.extend(fut.result())

order = {j["key"]: idx for idx, j in enumerate(jobs)}
all_manifests.sort(key=lambda r: order.get(r["key"], 999))

print(f"\n[Stage 3/3] Packing keyframes_bundle.zip & contact preview (GPU took {time.time() - t_gen:.1f}s)...", flush=True)
zip_path = os.path.join(OUT_DIR, "keyframes_bundle.zip")
manifest_path = os.path.join(RAW_DIR, "manifest.json")
with open(manifest_path, "w") as f:
    json.dump(
        {
            "topic": spec.get("topic"),
            "title": spec.get("title"),
            "spec_sig": spec.get("spec_sig"),
            "aspect": ASPECT,
            "items": all_manifests,
        },
        f,
        indent=2,
    )

with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
    zf.write(manifest_path, arcname="manifest.json")
    for item in all_manifests:
        for cand in item["candidates"]:
            p = os.path.join(RAW_DIR, cand["file"])
            if os.path.exists(p):
                zf.write(p, arcname=cand["file"])

# Build preview contact sheet of winning Rank-1 images
winner_imgs = []
for item in all_manifests:
    top_f = os.path.join(RAW_DIR, item["candidates"][0]["file"])
    if os.path.exists(top_f):
        winner_imgs.append(Image.open(top_f).convert("RGB"))

if winner_imgs:
    cols = min(4, len(winner_imgs))
    rows = math.ceil(len(winner_imgs) / cols)
    tw, th = (270, 480) if ASPECT == "9:16" else (480, 270)
    grid = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (20, 22, 32))
    for i, im in enumerate(winner_imgs):
        r, c = divmod(i, cols)
        grid.paste(im.resize((tw, th), Image.LANCZOS), (c * tw + (c + 1) * 8, r * th + (r + 1) * 8))
    grid.save(os.path.join(OUT_DIR, "keyframes_contact.jpg"), quality=92)

print(f"DONE -> {zip_path} ({os.path.getsize(zip_path)/1e6:.2f} MB) | Total items: {len(all_manifests)}", flush=True)
