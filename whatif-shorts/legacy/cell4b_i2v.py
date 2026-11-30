import gc, json, os, subprocess, torch

WORK_DIR = "/tmp/video_work"
EMBEDS_PT = f"{WORK_DIR}/ltx_embeds.pt"
os.environ["HF_HOME"] = "/tmp/hf_cache"

with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
scenes = script_data["scenes"]
N = len(scenes)

# Choose best available LTX-Video 2B diffusers checkpoint
LTX_MODEL = None
from huggingface_hub import HfApi
api = HfApi()
for candidate in ["Lightricks/LTX-Video-0.9.5", "Lightricks/LTX-Video"]:
    try:
        api.model_info(candidate)
        LTX_MODEL = candidate
        break
    except Exception:
        continue
LTX_MODEL = LTX_MODEL or "Lightricks/LTX-Video"
print(f"Using I2V model: {LTX_MODEL}")

NEGATIVE_MOTION = (
    "worst quality, inconsistent motion, blurry, jittery, distorted, "
    "warped skeleton, morphing face, static frozen image, watermark, flicker"
)

# ==============================================================
# PHASE A: Load ONLY T5-XXL encoder + tokenizer (keeps CPU RAM < 14 GB)
#          Pre-encode all motion prompts & attention masks once,
#          then completely free T5 before spawning 2 GPU workers.
# ==============================================================
if not os.path.exists(EMBEDS_PT):
    print("PHASE A: Loading ONLY T5-XXL text encoder on cuda:0...")
    from transformers import T5EncoderModel, T5Tokenizer

    tokenizer = T5Tokenizer.from_pretrained(LTX_MODEL, subfolder="tokenizer")
    text_encoder = T5EncoderModel.from_pretrained(
        LTX_MODEL, subfolder="text_encoder", torch_dtype=torch.bfloat16
    ).to("cuda:0")
    text_encoder.eval()

    def encode_prompt_text(text_str):
        tok = tokenizer(
            text_str,
            return_tensors="pt",
            padding="max_length",
            truncation=True,
            max_length=128,
            add_special_tokens=True,
        )
        ids = tok.input_ids.to("cuda:0")
        mask = tok.attention_mask.to("cuda:0")
        with torch.no_grad():
            emb = text_encoder(ids, attention_mask=mask)[0].cpu()
        return emb, mask.cpu()

    prompt_embeds_list = []
    prompt_masks_list = []
    for i, scene in enumerate(scenes):
        motion = scene.get(
            "motion_prompt",
            "slow cinematic camera push-in, subtle lifelike character motion, atmospheric particles",
        )
        emb, mask = encode_prompt_text(motion)
        prompt_embeds_list.append(emb)
        prompt_masks_list.append(mask)
        print(f"  Encoded motion {i+1}/{N}", flush=True)

    neg_emb, neg_mask = encode_prompt_text(NEGATIVE_MOTION)

    torch.save(
        {
            "prompt_embeds": prompt_embeds_list,
            "prompt_masks": prompt_masks_list,
            "negative_prompt_embeds": neg_emb,
            "negative_prompt_attention_mask": neg_mask,
        },
        EMBEDS_PT,
    )
    del text_encoder, tokenizer
    gc.collect()
    torch.cuda.empty_cache()
    print("PHASE A done — T5-XXL freed from CPU RAM & VRAM!")
else:
    print(f"PHASE A cached: {EMBEDS_PT}")

# Pre-cache transformer + vae + scheduler on disk BEFORE spawning workers (no download collision)
print("Ensuring transformer & VAE weights are cached locally...")
from diffusers import LTXImageToVideoPipeline
_preload = LTXImageToVideoPipeline.from_pretrained(
    LTX_MODEL, text_encoder=None, tokenizer=None, torch_dtype=torch.bfloat16
)
del _preload
gc.collect()

# ==============================================================
# PHASE B: Dual-GPU I2V rendering workers (text_encoder=None)
#          480x832 (9:16), 57 frames @ 24fps (2.38s), 24 steps
# ==============================================================
I2V_WORKER = """
import gc, json, os, sys, torch
os.environ["HF_HOME"] = "/tmp/hf_cache"
import imageio, numpy as np
from PIL import Image
from diffusers import LTXImageToVideoPipeline

gpu_idx = int(sys.argv[1])
num_gpus = int(sys.argv[2])
work_dir = sys.argv[3]
ltx_model = sys.argv[4]

with open(f"{work_dir}/script.json") as f:
    scenes = json.load(f)["scenes"]
N = len(scenes)

data = torch.load(f"{work_dir}/ltx_embeds.pt", map_location="cpu", weights_only=True)
p_embeds = data["prompt_embeds"]
p_masks = data["prompt_masks"]
neg_emb = data["negative_prompt_embeds"].to("cuda:0", dtype=torch.bfloat16)
neg_mask = data["negative_prompt_attention_mask"].to("cuda:0")

pipe = LTXImageToVideoPipeline.from_pretrained(
    ltx_model,
    torch_dtype=torch.bfloat16,
    text_encoder=None,
    tokenizer=None,
    local_files_only=True,
)
pipe.to("cuda:0")
if hasattr(pipe.vae, "enable_slicing"):
    pipe.vae.enable_slicing()
if hasattr(pipe.vae, "enable_tiling"):
    pipe.vae.enable_tiling()

for i in range(gpu_idx, N, num_gpus):
    out_path = f"{work_dir}/i2v_{i:02d}.mp4"
    if os.path.exists(out_path) and os.path.getsize(out_path) > 10_000:
        print(f"[GPU {gpu_idx}] i2v scene {i+1} cached", flush=True)
        continue

    img = Image.open(f"{work_dir}/scene_{i:02d}.png").convert("RGB").resize((480, 832), Image.LANCZOS)
    emb = p_embeds[i].to("cuda:0", dtype=torch.bfloat16)
    mask = p_masks[i].to("cuda:0")

    gen = torch.Generator("cuda:0").manual_seed(2026 + i)
    result = pipe(
        image=img,
        prompt_embeds=emb,
        prompt_attention_mask=mask,
        negative_prompt_embeds=neg_emb,
        negative_prompt_attention_mask=neg_mask,
        width=480,
        height=832,
        num_frames=57,
        num_inference_steps=22,
        guidance_scale=3.0,
        generator=gen,
    )
    frames = result.frames[0]
    arrs = [np.asarray(fr) for fr in frames]
    mean_luma = min(float(np.mean(arrs[0])), float(np.mean(arrs[-1])))
    if mean_luma < 1.5:
        print(f"[GPU {gpu_idx}] WARNING: scene {i+1} low luma ({mean_luma:.2f}), skipping bad I2V so zoompan fallback handles it", flush=True)
        continue

    with imageio.get_writer(
        out_path, fps=24, codec="libx264",
        output_params=["-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p"],
    ) as vid:
        for arr in arrs:
            vid.append_data(arr)

    print(f"[GPU {gpu_idx}] i2v scene {i+1}/{N} done (luma={mean_luma:.1f})", flush=True)
    del frames, arrs, result, emb, mask
    gc.collect()
    torch.cuda.empty_cache()

del pipe
gc.collect()
torch.cuda.empty_cache()
"""

worker_path = f"{WORK_DIR}/i2v_worker.py"
with open(worker_path, "w") as f:
    f.write(I2V_WORKER)

num_gpus = max(1, torch.cuda.device_count())
print(f"\nPHASE B: Launching {num_gpus} I2V worker(s) for {N} scenes...")
procs = []
for g in range(num_gpus):
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(g)}
    p = subprocess.Popen(
        ["python", worker_path, str(g), str(num_gpus), WORK_DIR, LTX_MODEL],
        env=env,
    )
    procs.append(p)

for p in procs:
    if p.wait() != 0:
        raise RuntimeError("I2V worker failed — check logs above.")

rendered = [os.path.exists(f"{WORK_DIR}/i2v_{i:02d}.mp4") for i in range(N)]
print(f"\nI2V complete: {sum(rendered)}/{N} scenes animated!")
