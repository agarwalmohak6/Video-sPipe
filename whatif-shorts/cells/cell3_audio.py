import concurrent.futures
import json
import os
import subprocess
import sys
import time
import urllib.request
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel

WORK_DIR = os.environ.get("WHATIF_WORK_DIR") or "/tmp/video_work"
with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
scenes = script_data["scenes"]

EDGE_VOICES = [
    "en-US-AndrewNeural",
    "en-US-GuyNeural",
    "en-US-BrianNeural",
]
EDGE_RATE = "+5%"


def get_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def tts_subprocess(text, out_mp3):
    last_err = None
    for voice in EDGE_VOICES:
        for attempt in range(3):
            try:
                subprocess.run(
                    [sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={EDGE_RATE}",
                     "--text", text, "--write-media", out_mp3],
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=35,
                )
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                    return voice
            except Exception as e:
                last_err = e
                time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"All Edge-TTS voices failed: {last_err}")


def render_one_tts(idx_scene):
    i, scene = idx_scene
    mp3_raw = f"{WORK_DIR}/raw_audio_{i:02d}.mp3"
    wav_norm = f"{WORK_DIR}/audio_{i:02d}.wav"
    if i > 0:
        time.sleep(0.15 * (i % 3))
    tts_subprocess(scene["narration"], mp3_raw)

    # Keep Scene 1 (Hero Thumbnail Hook) at least 4.00s cleanly; crisp 0.14s breath elsewhere
    pad_filter = "apad=pad_dur=0.20,atrim=0,apad=whole_dur=4.0" if i == 0 else "apad=pad_dur=0.14"
    subprocess.run([
        "ffmpeg", "-y", "-i", mp3_raw,
        "-af", (
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB,"
            "areverse,"
            f"{pad_filter},"
            "loudnorm=I=-16:TP=-1.5:LRA=11"
        ),
        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le",
        wav_norm,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return i, wav_norm, get_duration(wav_norm)


# Fail-fast on Scene 0 TTS before parallelizing remaining scenes
print(f"Synthesizing {len(scenes)} narration segments via Edge-TTS ({EDGE_RATE})...", flush=True)
_, wav0, dur0 = render_one_tts((0, scenes[0]))
results = {0: (wav0, dur0)}
if len(scenes) > 1:
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for i, wf, d in pool.map(render_one_tts, list(enumerate(scenes))[1:]):
            results[i] = (wf, d)

wav_files = [results[i][0] for i in range(len(scenes))]
scene_durations = [results[i][1] for i in range(len(scenes))]
for i, d in enumerate(scene_durations):
    print(f"  TTS scene {i+1:02d}/{len(scenes)}: {d:.2f}s", flush=True)

audio_list = f"{WORK_DIR}/audio_list.txt"
with open(audio_list, "w") as f:
    for wf in wav_files:
        f.write(f"file '{wf}'\n")
full_audio = f"{WORK_DIR}/full_audio.wav"
subprocess.run(
    ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", audio_list, "-c", "copy", full_audio],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

# Compute 30fps normalized speech RMS envelope for lip-sync character mouth animation
FPS = 30
full_samples, full_sr = sf.read(full_audio, dtype="float32")
if full_samples.ndim > 1:
    full_samples = full_samples.mean(axis=1)
total_frames = max(1, int(round(sum(scene_durations) * FPS)))
spf = max(1, int(full_sr / FPS))
raw_env = []
for f_i in range(total_frames):
    st = f_i * spf
    chunk = full_samples[st:st + spf]
    rms = float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) else 0.0
    raw_env.append(rms)
env_arr = np.array(raw_env, dtype=np.float32)
p95 = max(1e-4, float(np.percentile(env_arr, 95)))
mouth_envelope = [round(float(min(1.0, max(0.0, v / p95))), 3) for v in env_arr]

# Word-level alignment via faster-whisper
w16 = f"{WORK_DIR}/whisper_16k.wav"
subprocess.run(
    ["ffmpeg", "-y", "-i", full_audio, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", w16],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
audio_np, _ = sf.read(w16, dtype="float32")
if audio_np.ndim > 1:
    audio_np = audio_np.mean(axis=1)

words = []
for w_model in ("base.en", "tiny.en"):
    try:
        whisper = WhisperModel(w_model, device="cpu", compute_type="int8")
        segments, _ = whisper.transcribe(audio_np, word_timestamps=True)
        for seg in segments:
            for w in (seg.words or []):
                clean = w.word.strip().replace("%", "PERCENT")
                if clean and any(c.isalnum() for c in clean):
                    words.append({"word": clean, "start": float(w.start), "end": float(w.end)})
        del whisper
        if words:
            break
    except Exception as e:
        print(f"Whisper {w_model} skipped ({e})")

if len(words) < 5:
    raise RuntimeError(f"Whisper aligned too few words ({len(words)})!")

for i in range(len(words) - 1):
    words[i]["end"] = max(words[i]["start"] + 0.01, min(words[i]["end"], words[i + 1]["start"] - 0.01))

print(f"Aligned {len(words)} spoken words across {sum(scene_durations):.2f}s (Scene 1 hook={scene_durations[0]:.2f}s)")

scene_windows = []
t_cur = 0.0
for d in scene_durations:
    scene_windows.append([t_cur, t_cur + d])
    t_cur += d


def find_word_time(scene_idx, target_word, default_offset=0.25):
    t0, t1 = scene_windows[scene_idx]
    if not target_word:
        return t0
    tw = target_word.lower().strip(".,!?\"'")
    for w in words:
        if t0 - 0.15 <= w["start"] <= t1:
            clean_w = w["word"].lower().strip(".,!?\"'")
            if tw in clean_w or clean_w in tw:
                return w["start"]
    return min(t1 - 0.25, t0 + default_offset)


# Procedural Sound Design
SR = 44100


def make_pop(path, sr=SR):
    dur = 0.065
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    freq = 420.0 + 480.0 * (t / dur)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    arr = np.sin(phase) * np.exp(-38.0 * t) * np.minimum(1.0, t / 0.004)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.50).astype(np.float32)
    sf.write(path, arr, sr)


def make_chime(path, sr=SR):
    dur = 0.65
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    n1 = np.sin(2 * np.pi * 1046.5 * t) * np.exp(-6.5 * t)
    t2 = np.maximum(0.0, t - 0.05)
    n2 = (t >= 0.05) * np.sin(2 * np.pi * 1567.98 * t2) * np.exp(-5.5 * t2)
    arr = (n1 * 0.55 + n2 * 0.65) * np.minimum(1.0, t / 0.006)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.60).astype(np.float32)
    sf.write(path, arr, sr)


def make_boom(path, sr=SR):
    dur = 0.75
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    freq = 34.0 + 62.0 * np.exp(-8.5 * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    arr = np.sin(phase) * np.exp(-4.0 * t) * np.minimum(1.0, t / 0.008)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.75).astype(np.float32)
    sf.write(path, arr, sr)


def make_whoosh(path, sr=SR):
    dur = 0.22
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    rng = np.random.default_rng(11)
    noise = rng.normal(0, 1, len(t))
    smooth = np.convolve(noise, np.ones(18) / 18.0, mode="same")
    arr = smooth * (np.sin(np.pi * (t / dur)) ** 1.5)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.42).astype(np.float32)
    sf.write(path, arr, sr)


sfx_paths = {
    "pop": f"{WORK_DIR}/sfx_pop.wav",
    "chime": f"{WORK_DIR}/sfx_chime.wav",
    "boom": f"{WORK_DIR}/sfx_boom.wav",
    "whoosh": f"{WORK_DIR}/sfx_whoosh.wav",
}
make_pop(sfx_paths["pop"])
make_chime(sfx_paths["chime"])
make_boom(sfx_paths["boom"])
make_whoosh(sfx_paths["whoosh"])

sfx_events = []
for i, scene in enumerate(scenes):
    t0, _ = scene_windows[i]
    if scene.get("sfx"):
        sfx_events.append([scene["sfx"], t0])
    if i > 0:
        sfx_events.append(["whoosh", max(0.0, t0 - 0.08)])
    for prop in scene.get("props", []):
        et = find_word_time(i, prop.get("enter_word"), default_offset=0.0)
        prop["enter_time"] = et
        if prop.get("enter_word"):
            sfx_events.append(["pop", et])
    for pill in scene.get("pills", []):
        et = find_word_time(i, pill.get("enter_word"), default_offset=0.45)
        pill["enter_time"] = et
        sfx_events.append(["pop", et])
    if scene.get("meter"):
        scene["meter"]["enter_time"] = find_word_time(i, scene["meter"].get("enter_word"), default_offset=0.5)

with open(f"{WORK_DIR}/script.json", "w") as f:
    json.dump(script_data, f, indent=2)

# BGM (upbeat curious CC-BY track + synth fallback)
BGM_PATH = f"{WORK_DIR}/bgm.mp3"
BGM_CREDIT = "Music: 'Pamgaea' by Kevin MacLeod (incompetech.com) — CC BY 4.0"
BGM_URLS = [
    ("https://incompetech.com/music/royalty-free/mp3-royaltyfree/Pamgaea.mp3",
     "Music: 'Pamgaea' by Kevin MacLeod (incompetech.com) — CC BY 4.0"),
    ("https://incompetech.com/music/royalty-free/mp3-royaltyfree/Crypto.mp3",
     "Music: 'Crypto' by Kevin MacLeod (incompetech.com) — CC BY 4.0"),
]


def make_synth_bgm(out_wav, total_dur, sr=SR):
    dur = total_dur + 3.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    pad = 0.40 * np.sin(2 * np.pi * 146.83 * t) + 0.30 * np.sin(2 * np.pi * 220.0 * t) + 0.15 * np.sin(2 * np.pi * 293.66 * t)
    pulse = 0.60 + 0.40 * (0.5 * (1.0 + np.sin(2 * np.pi * 2.0 * t))) ** 3
    arr = pad * pulse
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.40).astype(np.float32)
    sf.write(out_wav, arr, sr)


bgm_ok = os.path.exists(BGM_PATH) and os.path.getsize(BGM_PATH) > 100_000
if not bgm_ok:
    for url, credit in BGM_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp, open(BGM_PATH, "wb") as out:
                out.write(resp.read())
            if os.path.getsize(BGM_PATH) > 100_000:
                BGM_CREDIT = credit
                bgm_ok = True
                break
        except Exception:
            pass

if not bgm_ok:
    BGM_PATH = f"{WORK_DIR}/bgm_synth.wav"
    make_synth_bgm(BGM_PATH, sum(scene_durations))
    BGM_CREDIT = "Music: Procedural Synth Bed"

meta = {
    "scene_durations": scene_durations,
    "scene_windows": scene_windows,
    "full_audio": full_audio,
    "mouth_envelope": mouth_envelope,
    "words": words,
    "sfx_paths": sfx_paths,
    "sfx_events": sfx_events,
    "bgm_path": BGM_PATH,
    "bgm_credit": BGM_CREDIT,
}
with open(f"{WORK_DIR}/audio_meta.json", "w") as f:
    json.dump(meta, f)
