import json, os, subprocess, sys, time, urllib.request
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel

WORK_DIR = "/tmp/video_work"
with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
scenes = script_data["scenes"]

EDGE_VOICES = [
    "en-US-AndrewNeural",
    "en-US-GuyNeural",
    "en-US-BrianNeural",
]
EDGE_RATE = "+8%"


def get_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def tts_subprocess(text, out_mp3):
    # Using edge-tts CLI in a subprocess completely avoids Jupyter's running asyncio event loop!
    last_err = None
    for voice in EDGE_VOICES:
        for attempt in range(3):
            try:
                subprocess.run(
                    [sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={EDGE_RATE}", "--text", text, "--write-media", out_mp3],
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                    return voice
            except Exception as e:
                last_err = e
                time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"All Edge-TTS voices failed: {last_err}")


wav_files = []
scene_durations = []

for i, scene in enumerate(scenes):
    print(f"  TTS scene {i+1:02d}/{len(scenes)}...", end=" ", flush=True)
    mp3_raw = f"{WORK_DIR}/raw_audio_{i:02d}.mp3"
    wav_norm = f"{WORK_DIR}/audio_{i:02d}.wav"

    tts_subprocess(scene["narration"], mp3_raw)
    time.sleep(0.7)

    # Trim ONLY leading and trailing silence (areverse trick prevents cutting mid-sentence pauses!)
    subprocess.run([
        "ffmpeg", "-y", "-i", mp3_raw,
        "-af", (
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB,"
            "areverse,"
            "apad=pad_dur=0.14,"
            "loudnorm=I=-16:TP=-1.5:LRA=11"
        ),
        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le",
        wav_norm,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    dur = get_duration(wav_norm)
    wav_files.append(wav_norm)
    scene_durations.append(dur)
    print(f"{dur:.2f}s")

# Concatenate narration
audio_list = f"{WORK_DIR}/audio_list.txt"
with open(audio_list, "w") as f:
    for wf in wav_files:
        f.write(f"file '{wf}'\n")
full_audio = f"{WORK_DIR}/full_audio.wav"
subprocess.run(
    ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", audio_list, "-c", "copy", full_audio],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

# ================================================================
# WORD-LEVEL ALIGNMENT VIA FASTER-WHISPER
# Extract exact per-scene and global word timestamps BEFORE animation!
# ================================================================
w16 = f"{WORK_DIR}/whisper_16k.wav"
subprocess.run(
    ["ffmpeg", "-y", "-i", full_audio, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", w16],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
audio_np, _ = sf.read(w16, dtype="float32")
if audio_np.ndim > 1:
    audio_np = audio_np.mean(axis=1)

whisper = WhisperModel("base.en", device="cpu", compute_type="int8")
segments, _ = whisper.transcribe(audio_np, word_timestamps=True)

words = []
for seg in segments:
    for w in seg.words:
        clean = w.word.strip().replace("%", "PERCENT")
        if clean and any(c.isalnum() for c in clean):
            words.append({"word": clean, "start": float(w.start), "end": float(w.end)})

for i in range(len(words) - 1):
    words[i]["end"] = min(words[i]["end"], words[i + 1]["start"] - 0.01)

print(f"Aligned {len(words)} spoken words across {sum(scene_durations):.2f}s")

# Map scene start/end times + find exact trigger times for props, pills, and meters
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

# ================================================================
# PROCEDURAL SOUND DESIGN (Pop, Crystal Chime, Hook Boom, Whoosh)
# ================================================================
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

# Resolve word-synced animation triggers & SFX timeline cues
sfx_events = []
for i, scene in enumerate(scenes):
    t0, _ = scene_windows[i]
    if scene.get("sfx"):
        sfx_events.append([scene["sfx"], t0])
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

# BGM (upbeat curious / ambient CC-BY track + synth fallback)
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
    "words": words,
    "sfx_paths": sfx_paths,
    "sfx_events": sfx_events,
    "bgm_path": BGM_PATH,
    "bgm_credit": BGM_CREDIT,
}
with open(f"{WORK_DIR}/audio_meta.json", "w") as f:
    json.dump(meta, f, indent=2)

print(f"Audio ready: {sum(scene_durations):.2f}s | {len(sfx_events)} SFX cues | BGM: {os.path.basename(BGM_PATH)}")
