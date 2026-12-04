"""
ANB Films Hindi Stories — Dual-GPU 16:9 2D Storybook Keyframe & CLIP Farm
Runs on Kaggle 2x NVIDIA T4 GPUs (~3-4 min for ~36-40 scenes @ 1344x768):
  1) Pre-warms SDXL-VAE-fp16-fix + DreamShaper-XL-v2-Turbo + CLIP ViT-B/32
  2) Generates crisp 1344x768 16:9 storybook frames across 2 T4 GPUs
     - Adaptive best-of-2: hero & first 4 scenes + any scene < threshold get Candidate B automatically
  3) Scores every candidate via CLIP alignment + Laplacian sharpness + chaos filter
  4) Packs keyframes_bundle.zip + keyframes_contact.jpg cleanly into /kaggle/working/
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

WORK_DIR = "/tmp/anb_kf_work"
RAW_DIR = f"{WORK_DIR}/raw"
os.makedirs(RAW_DIR, exist_ok=True)
OUT_DIR = "/kaggle/working" if os.path.exists("/kaggle/working") else os.path.abspath("output_kf")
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
    candidates = [
        "/kaggle/input/anbfilms-hindi-spec/episode_spec.json",
        "/kaggle/input/datasets/mohakagarwal15/anbfilms-hindi-spec/episode_spec.json",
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

W_GEN, H_GEN = 1344, 768
NEG_PROMPT = spec.get(
    "neg_prompt",
    "text, letters, typography, watermark, logo, signature, photorealistic, 3d, cgi, blurry, fuzzy, abstract swirl, vortex, paint splatter, deformed face, extra limbs, mutated hands, ugly, dark mud, scary horror",
)
scenes = spec["scenes"]
n_gpus = torch.cuda.device_count()
print("=" * 60, flush=True)
print(f"ANB Films Keyframe Farm | Hardware: {n_gpus} x {torch.cuda.get_device_name(0) if n_gpus else 'CPU'}", flush=True)
print(f"Episode : {spec.get('title')} ({len(spec.get('beats') or scenes)} visual shots @ {W_GEN}x{H_GEN})", flush=True)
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
    "deformed distorted face mutated extra limbs",
    "empty flat blank plain pastel vector background without scene detail",
    "large text letters words watermark banner overlay",
]
print(f"[{cfg['gpu_label']}] Pipelines ready in {time.time()-t0:.1f}s ({len(cfg['jobs'])} jobs)", flush=True)


def score_image(pil_img, pos_text):
    gray = np.asarray(pil_img.convert("L"), dtype=np.uint8)
    std_luma = float(np.std(gray))
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    hsv = np.asarray(pil_img.convert("HSV"), dtype=np.uint8)
    sat_mean = float(np.mean(hsv[:, :, 1]))

    texts = [pos_text[:280]] + BAD_PENALTIES
    inputs = clip_proc(text=texts, images=pil_img, return_tensors="pt", padding=True, truncation=True).to("cuda")
    with torch.no_grad():
        out = clip_model(**inputs)
        img_f = out.image_embeds / out.image_embeds.norm(dim=-1, keepdim=True)
        txt_f = out.text_embeds / out.text_embeds.norm(dim=-1, keepdim=True)
        sims = (img_f @ txt_f.T)[0].float().cpu().numpy()

    pos_sim = float(sims[0])
    bad_sim = float(np.max(sims[1:]))
    sharp_bonus = min(1.0, lap_var / 250.0) * 0.04
    luma_ok = (std_luma >= 20.0) and (lap_var >= 80.0) and (sat_mean >= 18.0)
    total = pos_sim - 0.35 * bad_sim + sharp_bonus - (0.15 if not luma_ok else 0.0)
    return {
        "total": round(total, 4),
        "pos_sim": round(pos_sim, 4),
        "bad_sim": round(bad_sim, 4),
        "std_luma": round(std_luma, 1),
        "lap_var": round(lap_var, 1),
        "ok": luma_ok and pos_sim >= 0.21,
    }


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
for job in cfg["jobs"]:
    key = job["key"]
    t_j = time.time()
    im_a = gen_one(job["sdxl_prompt"], cfg["neg_prompt"], job["base_seed"] + 11, steps=10, gs=2.4)
    sc_a = score_image(im_a, job["visual_prompt"])
    cands = [(sc_a["total"], "a", im_a, sc_a)]
    target_cands = max(1, int(job.get("force_cands", 2 if job.get("force_best_of_2", False) else 1)))

    # Generate candidate B for hero/retries or when candidate A is borderline
    need_b = target_cands >= 2 or (not sc_a["ok"]) or sc_a["pos_sim"] < 0.25
    if need_b:
        im_b = gen_one(job["sdxl_prompt"], cfg["neg_prompt"], job["base_seed"] + 59, steps=11, gs=2.6)
        sc_b = score_image(im_b, job["visual_prompt"])
        cands.append((sc_b["total"], "b", im_b, sc_b))

    best_score = max(c[0] for c in cands)
    best_ok = any(c[3]["ok"] for c in cands)
    if target_cands >= 3 or (not best_ok) or best_score < 0.18:
        im_c = gen_one(job["sdxl_prompt"], cfg["neg_prompt"], job["base_seed"] + 777, steps=12, gs=2.8)
        sc_c = score_image(im_c, job["visual_prompt"])
        cands.append((sc_c["total"], "c", im_c, sc_c))

    if target_cands >= 4:
        im_d = gen_one(job["sdxl_prompt"], cfg["neg_prompt"], job["base_seed"] + 1313, steps=13, gs=2.9)
        sc_d = score_image(im_d, job["visual_prompt"])
        cands.append((sc_d["total"], "d", im_d, sc_d))

    cands.sort(key=lambda x: x[0], reverse=True)
    saved_files = []
    for rank, (_, _, im, sc) in enumerate(cands[:2]):
        suffix = "a" if rank == 0 else "b"
        fname = f"{key}_{suffix}.jpg"
        im.save(os.path.join(cfg["raw_dir"], fname), quality=94, subsampling=0)
        saved_files.append({"file": fname, **sc})

    results.append({"key": key, "candidates": saved_files})
    top = saved_files[0]
    print(
        f"[{cfg['gpu_label']}] {key} ({len(cands)}c): clip={top['pos_sim']} (lap={top['lap_var']}) in {time.time()-t_j:.1f}s",
        flush=True,
    )

with open(cfg["manifest_out"], "w") as f:
    json.dump(results, f, indent=2)
'''

worker_script = f"{WORK_DIR}/kf_worker.py"
with open(worker_script, "w") as f:
    f.write(WORKER_CODE)

jobs = []
if not spec.get("skip_hero", False):
    jobs.append(
        {
            "key": "hero",
            "sdxl_prompt": spec.get("thumb_sdxl_prompt") or spec.get("thumb_prompt", ""),
            "visual_prompt": spec.get("thumb_prompt") or spec.get("title", ""),
            "base_seed": int(spec.get("seed", 5200)) + 9000,
            "force_best_of_2": True,
            "force_cands": 4,
        }
    )
# Support beat-level frames ("beats" list) cleanly, falling back to scene-level frames if absent
items_for_gpu = spec.get("beats") or scenes
for i, sc in enumerate(items_for_gpu):
    key = sc.get("key") or f"s{i:02d}"
    jobs.append(
        {
            "key": key,
            "sdxl_prompt": sc.get("sdxl_prompt") or sc.get("visual_prompt") or "",
            "visual_prompt": sc.get("visual_prompt") or "",
            "base_seed": int(spec.get("seed", 5200)) + i * 101,
            "force_best_of_2": bool(sc.get("force_best_of_2", i < 6)),
            "force_cands": int(sc.get("force_cands", 2 if i < 6 else 1)),
        }
    )

worker_count = max(1, min(2, n_gpus))
shards = [jobs[w::worker_count] for w in range(worker_count)]

print(f"\n[Stage 2/3] Generating {len(jobs)} 16:9 story scenes across {worker_count} GPU(s)...", flush=True)
t_gen = time.time()


def run_worker(gpu_idx, shard_jobs):
    cfg_path = f"{WORK_DIR}/cfg_gpu{gpu_idx}.json"
    mf_path = f"{WORK_DIR}/manifest_gpu{gpu_idx}.json"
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
with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as ex:
    futs = [ex.submit(run_worker, idx, shards[idx]) for idx in range(worker_count)]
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
            "aspect": "16:9",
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

winner_imgs = []
for item in all_manifests:
    top_f = os.path.join(RAW_DIR, item["candidates"][0]["file"])
    if os.path.exists(top_f):
        winner_imgs.append(Image.open(top_f).convert("RGB"))

if winner_imgs:
    sample = winner_imgs if len(winner_imgs) <= 24 else winner_imgs[::max(1, len(winner_imgs) // 24)][:24]
    cols = min(4, len(sample))
    rows = math.ceil(len(sample) / cols)
    tw, th = 480, 270
    grid = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (20, 22, 32))
    for i, im in enumerate(sample):
        r, c = divmod(i, cols)
        grid.paste(im.resize((tw, th), Image.LANCZOS), (c * tw + (c + 1) * 8, r * th + (r + 1) * 8))
    grid.save(os.path.join(OUT_DIR, "keyframes_contact.jpg"), quality=90)

print(f"DONE -> {zip_path} ({os.path.getsize(zip_path)/1e6:.2f} MB) | Total items: {len(all_manifests)}", flush=True)
