"""
WhatIfShorts — Local Apple M1/Silicon MPS Keyframe Engine (Queue-Bypass Fallback)
Runs DreamShaper-XL-v2-Turbo + sdxl-vae-fp16-fix natively on Apple Metal GPU (MPS)
when Kaggle's free GPU queue is backed up (> max_queue_mins).
"""
import argparse
import json
import os
import sys
import time
import zipfile

import numpy as np
import torch
from diffusers import AutoencoderKL, AutoPipelineForText2Image, DPMSolverMultistepScheduler
from huggingface_hub import snapshot_download
from huggingface_hub.utils import logging as hf_logging
from PIL import Image, ImageFilter

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
hf_logging.set_verbosity_error()


def score_sharpness_and_contrast(pil_img):
    gray = np.asarray(pil_img.convert("L"), dtype=np.float32)
    std_luma = float(np.std(gray))
    # Laplacian energy estimate via Pillow + NumPy (no cv2 dependency needed)
    edges = np.asarray(pil_img.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    edge_var = float(np.var(edges))
    hsv = np.asarray(pil_img.convert("HSV"), dtype=np.uint8)
    sat_mean = float(np.mean(hsv[:, :, 1]))
    ok = (std_luma >= 20.0) and (edge_var >= 180.0) and (sat_mean >= 18.0)
    score = (min(std_luma, 70.0) / 70.0) * 0.4 + (min(edge_var, 1200.0) / 1200.0) * 0.4 + (min(sat_mean, 120.0) / 120.0) * 0.2
    return {
        "total": round(score, 4),
        "std_luma": round(std_luma, 1),
        "edge_var": round(edge_var, 1),
        "ok": ok,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out_dir", required=True)
    ap.add_argument("--smoke", action="store_true", help="Generate only hero image for quick benchmark")
    ap.add_argument("--steps", type=int, default=6)
    ap.add_argument("--cands", type=int, default=2, help="Candidates per scene (2 lets VisionQA pick best)")
    args = ap.parse_args()

    with open(args.spec) as f:
        spec = json.load(f)

    os.makedirs(args.out_dir, exist_ok=True)
    raw_dir = os.path.join(args.out_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)

    aspect = spec.get("aspect", "9:16")
    w_gen, h_gen = (576, 1024) if aspect == "9:16" else (1024, 576)
    neg_prompt = spec.get("neg_prompt", "text, watermark, photorealistic, blurry, deformed")
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    dtype = torch.float16 if device == "mps" else torch.float32

    print(f"[MPS Engine] Device={device} | Res={w_gen}x{h_gen} | Steps={args.steps} | Cands={args.cands}", flush=True)
    t0 = time.time()
    vae_dir = snapshot_download("madebyollin/sdxl-vae-fp16-fix", allow_patterns=["*.json", "*.safetensors"])
    dsxl_dir = snapshot_download(
        "Lykon/dreamshaper-xl-v2-turbo",
        allow_patterns=["model_index.json", "*/*.json", "*/*.txt", "*/*.fp16.safetensors"],
    )

    vae = AutoencoderKL.from_pretrained(vae_dir, torch_dtype=dtype)
    try:
        pipe = AutoPipelineForText2Image.from_pretrained(
            dsxl_dir, vae=vae, torch_dtype=dtype, variant="fp16", use_safetensors=True
        )
    except Exception:
        pipe = AutoPipelineForText2Image.from_pretrained(
            dsxl_dir, vae=vae, torch_dtype=dtype, use_safetensors=True
        )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config)
    pipe = pipe.to(device)
    if hasattr(pipe, "enable_vae_slicing"):
        pipe.enable_vae_slicing()
    if hasattr(pipe, "enable_attention_slicing"):
        pipe.enable_attention_slicing("max")
    pipe.set_progress_bar_config(disable=True)
    print(f"[MPS Engine] Loaded pipeline in {time.time() - t0:.1f}s", flush=True)

    jobs = []
    if not spec.get("skip_hero", False):
        jobs.append({
            "key": "hero",
            "sdxl_prompt": spec.get("thumb_sdxl_prompt") or spec.get("thumb_prompt", ""),
            "base_seed": int(spec.get("seed", 4200)) + 9000,
        })
    if not args.smoke:
        for i, sc in enumerate(spec.get("scenes", [])):
            jobs.append({
                "key": f"s{i:02d}",
                "sdxl_prompt": sc.get("sdxl_prompt") or sc.get("visual_prompt") or sc.get("narration", ""),
                "base_seed": int(spec.get("seed", 4200)) + i * 101,
            })

    manifest_items = []
    for job in jobs:
        key = job["key"]
        tj = time.time()
        cands = []
        for idx_c in range(args.cands):
            seed = job["base_seed"] + (11 if idx_c == 0 else 59 + idx_c * 37)
            gen = torch.Generator(device=device).manual_seed(seed)
            im = pipe(
                prompt=job["sdxl_prompt"],
                negative_prompt=neg_prompt,
                width=w_gen,
                height=h_gen,
                num_inference_steps=args.steps,
                guidance_scale=2.1 + idx_c * 0.2,
                generator=gen,
            ).images[0]
            if device == "mps":
                torch.mps.empty_cache()
            sc = score_sharpness_and_contrast(im)
            cands.append((sc["total"], idx_c, im, sc))

        cands.sort(key=lambda x: x[0], reverse=True)
        saved = []
        for rank, (_, _, im, sc) in enumerate(cands):
            fname = f"{key}_{chr(97 + rank)}.jpg"
            im.save(os.path.join(raw_dir, fname), quality=95, subsampling=0)
            saved.append({"file": fname, **sc})
        manifest_items.append({"key": key, "candidates": saved})
        print(f"  [MPS] {key}: {len(saved)} cand(s) top_std={saved[0]['std_luma']} edge={saved[0]['edge_var']} in {time.time() - tj:.1f}s", flush=True)

    manifest_path = os.path.join(raw_dir, "manifest.json")
    with open(manifest_path, "w") as f:
        json.dump({
            "topic": spec.get("topic"),
            "title": spec.get("title"),
            "spec_sig": spec.get("spec_sig"),
            "aspect": aspect,
            "items": manifest_items,
        }, f, indent=2)

    zip_path = os.path.join(args.out_dir, "keyframes_bundle.zip")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.write(manifest_path, arcname="manifest.json")
        for item in manifest_items:
            for cand in item["candidates"]:
                zf.write(os.path.join(raw_dir, cand["file"]), arcname=cand["file"])
    print(f"[MPS Engine] DONE -> {raw_dir} ({len(manifest_items)} items)", flush=True)


if __name__ == "__main__":
    main()
