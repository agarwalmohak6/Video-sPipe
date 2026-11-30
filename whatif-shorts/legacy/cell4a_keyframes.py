import gc, json, os, subprocess, torch
from PIL import Image, ImageDraw
from diffusers import StableDiffusionXLPipeline, DPMSolverMultistepScheduler

WORK_DIR = "/tmp/video_work"
MODEL_ID = "RunDiffusion/Juggernaut-XL-v9"
os.environ["HF_HOME"] = "/tmp/hf_cache"

with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
scenes = script_data["scenes"]

NEGATIVE = (
    "text, watermark, logo, signature, letters, numbers, UI, blurry, lowres, "
    "deformed hands, extra fingers, extra limbs, distorted face, crowd, multiple people, "
    "photorealistic skin, ugly, cropped, border, frame, 2D flat cartoon, anime, "
    "overexposed, underexposed, jpeg artifacts"
)

MASCOT_REF_PROMPT = (
    "cute stylized 3D animated white anatomical skeleton character, "
    "smooth glossy bone texture, large expressive glowing cyan eyes, "
    "wearing a rugged dark orange utility belt, waist-up hero portrait facing camera, "
    "centered framing, clean dark midnight slate blue studio background, "
    "electric cyan rim lighting, Pixar Blender Cycles 3D render, no text"
)

# 1. Pre-load Juggernaut-XL on cuda:0 + generate locked Mascot Reference Sheet
print("Loading Juggernaut-XL-v9 & probing fp16 variant...")
try:
    pipe = StableDiffusionXLPipeline.from_pretrained(
        MODEL_ID, torch_dtype=torch.float16, variant="fp16", use_safetensors=True
    )
    USE_VARIANT = "fp16"
except Exception:
    pipe = StableDiffusionXLPipeline.from_pretrained(
        MODEL_ID, torch_dtype=torch.float16, use_safetensors=True
    )
    USE_VARIANT = ""

pipe.scheduler = DPMSolverMultistepScheduler.from_config(
    pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++"
)
pipe.to("cuda:0")
pipe.vae.enable_slicing()

mascot_ref_path = f"{WORK_DIR}/mascot_ref.png"
if not os.path.exists(mascot_ref_path):
    print("Generating locked 3D Mascot Reference Portrait...")
    gen = torch.Generator("cuda:0").manual_seed(202600)
    ref_img = pipe(
        prompt=MASCOT_REF_PROMPT,
        negative_prompt=NEGATIVE,
        width=768,
        height=1344,   # Native 9:16 aspect ratio (zero side-cropping!)
        num_inference_steps=30,
        guidance_scale=6.0,
        generator=gen,
    ).images[0]
    ref_img.save(mascot_ref_path)
    ref_img.save("/kaggle/working/mascot_ref.png")
    print("Saved mascot_ref.png -> /kaggle/working/mascot_ref.png")

# Pre-cache IP-Adapter SDXL weights once before spawning 2 GPU workers (prevents download race)
USE_IP_ADAPTER = "0"
IP_WEIGHT = "ip-adapter_sdxl.safetensors"
for w_cand in ["ip-adapter_sdxl.safetensors", "ip-adapter_sdxl.bin"]:
    try:
        print(f"Pre-caching IP-Adapter SDXL ({w_cand}) for consistent mascot appearance...")
        pipe.load_ip_adapter(
            "h94/IP-Adapter",
            subfolder="sdxl_models",
            weight_name=w_cand,
        )
        USE_IP_ADAPTER = "1"
        IP_WEIGHT = w_cand
        print(f"IP-Adapter SDXL ready ({w_cand})!")
        break
    except Exception as e:
        print(f"IP-Adapter {w_cand} unavailable ({e})")
if USE_IP_ADAPTER == "0":
    print("Proceeding with locked DNA prompt consistency.")

del pipe
gc.collect()
torch.cuda.empty_cache()

# 2. Write dual-GPU parallel keyframe worker
WORKER_CODE = f"""
import gc, json, os, sys, torch
os.environ["HF_HOME"] = "/tmp/hf_cache"
from PIL import Image
from diffusers import StableDiffusionXLPipeline, DPMSolverMultistepScheduler

gpu_idx        = int(sys.argv[1])
num_gpus       = int(sys.argv[2])
work_dir       = sys.argv[3]
model_id       = sys.argv[4]
use_variant    = sys.argv[5]
use_ip_adapter = sys.argv[6] == "1"
ip_weight      = sys.argv[7]

with open(f"{{work_dir}}/script.json") as f:
    scenes = json.load(f)["scenes"]

kw = dict(torch_dtype=torch.float16, use_safetensors=True, local_files_only=True)
if use_variant:
    kw["variant"] = use_variant

pipe = StableDiffusionXLPipeline.from_pretrained(model_id, **kw)
pipe.scheduler = DPMSolverMultistepScheduler.from_config(
    pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++"
)
pipe.to("cuda:0")
pipe.vae.enable_slicing()

mascot_img = Image.open(f"{{work_dir}}/mascot_ref.png").convert("RGB")
if use_ip_adapter:
    try:
        pipe.load_ip_adapter(
            "h94/IP-Adapter",
            subfolder="sdxl_models",
            weight_name=ip_weight,
            local_files_only=True,
        )
    except Exception:
        use_ip_adapter = False

neg = {NEGATIVE!r}

for i in range(gpu_idx, len(scenes), num_gpus):
    out = f"{{work_dir}}/scene_{{i:02d}}.png"
    if os.path.exists(out):
        print(f"[GPU {{gpu_idx}}] scene {{i+1}} cached", flush=True)
        continue

    sc = scenes[i]
    gen = torch.Generator("cuda:0").manual_seed(2026 + i * 11)
    call_kw = dict(
        prompt=sc["visual_prompt"],
        negative_prompt=neg,
        width=768,
        height=1344,
        num_inference_steps=28,
        guidance_scale=5.8,
        generator=gen,
    )
    if use_ip_adapter:
        pipe.set_ip_adapter_scale(0.40 if sc.get("has_mascot") else 0.0)
        call_kw["ip_adapter_image"] = mascot_img

    img = pipe(**call_kw).images[0]
    img.save(out)
    print(f"[GPU {{gpu_idx}}] scene {{i+1}}/{{len(scenes)}} done", flush=True)

del pipe
gc.collect()
torch.cuda.empty_cache()
"""

worker_path = f"{WORK_DIR}/render_worker.py"
with open(worker_path, "w") as f:
    f.write(WORKER_CODE)

num_gpus = max(1, torch.cuda.device_count())
print(f"\nLaunching {num_gpus} GPU worker(s) for {len(scenes)} native 9:16 keyframes...")
procs = []
for g in range(num_gpus):
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(g)}
    p = subprocess.Popen(
        ["python", worker_path, str(g), str(num_gpus), WORK_DIR, MODEL_ID, USE_VARIANT, USE_IP_ADAPTER, IP_WEIGHT],
        env=env,
    )
    procs.append(p)

for p in procs:
    if p.wait() != 0:
        raise RuntimeError("Keyframe GPU worker failed — check output above.")

image_paths = [f"{WORK_DIR}/scene_{i:02d}.png" for i in range(len(scenes))]
missing = [p for p in image_paths if not os.path.exists(p)]
if missing:
    raise RuntimeError(f"Missing keyframes: {missing}")

# Export 5x3 Storyboard Preview Grid
cols, rows = 5, 3
tw, th = 216, 384
grid = Image.new("RGB", (cols * tw + (cols + 1) * 6, rows * th + (rows + 1) * 6), (16, 18, 28))
draw = ImageDraw.Draw(grid)
for idx, p in enumerate(image_paths[:15]):
    r, c = divmod(idx, cols)
    x = c * tw + (c + 1) * 6
    y = r * th + (r + 1) * 6
    im = Image.open(p).resize((tw, th), Image.LANCZOS)
    grid.paste(im, (x, y))
    ms = scenes[idx].get("milestone") or ""
    label = f"{idx+1} {ms}".strip()
    draw.rectangle([x + 4, y + 4, x + 12 + len(label) * 7, y + 22], fill=(0, 0, 0))
    draw.text((x + 8, y + 7), label, fill=(255, 225, 0))

grid_path = "/kaggle/working/storyboard_preview.jpg"
grid.save(grid_path, quality=90)
print(f"All {len(image_paths)} keyframes rendered! Storyboard -> {grid_path}")

from IPython.display import Image as IpyImg, display
display(IpyImg(grid_path, width=750))
