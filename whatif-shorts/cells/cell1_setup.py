import os, shutil, subprocess, sys, urllib.request

# Keep weights & temp files in /tmp (outside /kaggle/working 20 GB limit)
os.environ["HF_HOME"] = "/tmp/hf_cache"
os.environ["TMPDIR"] = "/tmp"
WORK_DIR = "/tmp/video_work"
FONT_DIR = "/tmp/fonts"
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(FONT_DIR, exist_ok=True)

# Lightweight dependencies (renders 30fps vector animation on CPU/GPU in < 1 min)
pkgs = [
    "google-genai",
    "groq",
    "edge-tts",
    "faster-whisper",
    "soundfile",
    "Pillow",
    "numpy",
]
# Only pip-install what is missing so Cell 1 runs in ~15 seconds
missing = []
pkg_import_map = {
    "google-genai": "google.genai",
    "groq": "groq",
    "edge-tts": "edge_tts",
    "faster-whisper": "faster_whisper",
    "soundfile": "soundfile",
    "Pillow": "PIL",
    "numpy": "numpy",
}
for pkg, mod in pkg_import_map.items():
    try:
        __import__(mod)
    except ImportError:
        missing.append(pkg)

if missing:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q"] + missing,
        check=True,
    )

# Download crisp bold viral explainer fonts into /tmp/fonts
FONT_URLS = {
    "Poppins-ExtraBold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-ExtraBold.ttf",
    "Anton-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf",
}
os.makedirs(os.path.expanduser("~/.fonts"), exist_ok=True)
for fname, url in FONT_URLS.items():
    fpath = os.path.join(FONT_DIR, fname)
    if not os.path.exists(fpath) or os.path.getsize(fpath) < 10_000:
        try:
            urllib.request.urlretrieve(url, fpath)
        except Exception as e:
            print(f"Font download skipped ({fname}): {e}")
    if os.path.exists(fpath) and os.path.getsize(fpath) > 10_000:
        shutil.copy2(fpath, os.path.expanduser(f"~/.fonts/{fname}"))

print("=" * 55)
print("Setup complete!")
print(f"Fonts ready : {os.listdir(FONT_DIR)}")
print(f"Work dir    : {WORK_DIR}")
print("=" * 55)
