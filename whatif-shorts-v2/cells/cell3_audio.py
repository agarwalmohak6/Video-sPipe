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
os.makedirs(WORK_DIR, exist_ok=True)
with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
scenes = script_data["scenes"]

PRIMARY_VOICE = os.environ.get("WHATIF_V2_VOICE", "").strip()
EDGE_VOICES = [v for v in [
    PRIMARY_VOICE,
    "en-US-AndrewMultilingualNeural",
    "en-US-BrianMultilingualNeural",
    "en-US-EmmaMultilingualNeural",
] if v]
EDGE_RATE = os.environ.get("WHATIF_V2_RATE", "-2%")
EDGE_PITCH = os.environ.get("WHATIF_V2_PITCH", "-2Hz")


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
                    [
                        sys.executable, "-m", "edge_tts",
                        "--voice", voice,
                        f"--rate={EDGE_RATE}",
                        f"--pitch={EDGE_PITCH}",
                        "--text", text,
                        "--write-media", out_mp3,
                    ],
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=35,
                )
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                    return voice
            except Exception as e:
                last_err = e
                time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"All Edge-TTS voices failed: {last_err}")


def scene_pause_sec(idx, scene, total_scenes):
    """Grammar-aware pause: pause cleanly at real stops, flow seamlessly across clauses."""
    txt = (scene.get("narration") or "").strip()
    if idx == total_scenes - 1:
        return 0.16
    if idx == 0 and txt.endswith(("?", "!")):
        return 0.30
    if txt.endswith(("?", "!")) or scene.get("sfx") == "boom" or scene.get("role") == "turn":
        return 0.24
    if txt.endswith("."):
        return 0.13
    # Clause continues into next scene (comma or no stop): zero sluggish gap
    return 0.02


def render_one_tts(idx_scene):
    i, scene = idx_scene
    mp3_raw = f"{WORK_DIR}/raw_audio_{i:02d}.mp3"
    wav_norm = f"{WORK_DIR}/audio_{i:02d}.wav"
    if i > 0:
        time.sleep(0.15 * (i % 3))
    used_voice = tts_subprocess(scene["narration"], mp3_raw)

    lead_in = 0.04 if i == 0 else 0.01
    tail_pad = scene_pause_sec(i, scene, len(scenes))
    af_chain = (
        "silenceremove=start_periods=1:start_duration=0:start_threshold=-46dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0:start_threshold=-46dB,"
        "areverse,"
        "highpass=f=80,"
        "equalizer=f=200:t=q:w=1.2:g=2.2,"
        "equalizer=f=3400:t=q:w=1.5:g=1.8,"
        "equalizer=f=6800:t=q:w=2.0:g=-2.0,"
        "acompressor=threshold=-18dB:ratio=2.4:attack=15:release=180,"
        "aecho=0.8:0.88:18:0.10,"
        f"adelay={int(round(lead_in * 1000))}:all=1,"
        f"apad=pad_dur={tail_pad:.2f},"
        "loudnorm=I=-14.5:TP=-1.8:LRA=9"
    )
    subprocess.run([
        "ffmpeg", "-y", "-i", mp3_raw,
        "-af", af_chain,
        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le",
        wav_norm,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return i, wav_norm, get_duration(wav_norm), used_voice


print(f"Synthesizing {len(scenes)} warm narration segments via Edge-TTS ({EDGE_VOICES[0]}, rate={EDGE_RATE}, pitch={EDGE_PITCH})...", flush=True)
_, wav0, dur0, active_voice = render_one_tts((0, scenes[0]))
results = {0: (wav0, dur0)}
if len(scenes) > 1:
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for i, wf, d, _ in pool.map(render_one_tts, list(enumerate(scenes))[1:]):
            results[i] = (wf, d)

wav_files = [results[i][0] for i in range(len(scenes))]
scene_durations = [results[i][1] for i in range(len(scenes))]
for i, d in enumerate(scene_durations):
    print(f"  TTS scene {i+1:02d}/{len(scenes)} ({scenes[i].get('role', 'beat')}): {d:.2f}s", flush=True)

audio_list = f"{WORK_DIR}/audio_list.txt"
with open(audio_list, "w") as f:
    for wf in wav_files:
        f.write(f"file '{wf}'\n")
full_audio = f"{WORK_DIR}/full_audio.wav"
subprocess.run(
    ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", audio_list, "-c", "copy", full_audio],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)

# 30fps normalized speech RMS envelope for expressive subtle pulse & ducking cues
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

total_spoken_dur = sum(scene_durations)
wpm_est = (len(words) / max(1.0, total_spoken_dur)) * 60.0
print(
    f"Aligned {len(words)} words across {total_spoken_dur:.2f}s (~{wpm_est:.0f} WPM w/ pauses, first_word={words[0]['start']:.2f}s, voice={active_voice})",
    flush=True,
)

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


# Pick natural mid-scene word splits and emphasis stress beats per scene
emphasis_times = []
for i in range(len(scenes)):
    t0, t1 = scene_windows[i]
    sc_words = [w for w in words if t0 + 0.35 <= w["start"] <= t1 - 0.45]
    if sc_words:
        # Longest content word makes an organic micro-cut / emphasis pop timestamp
        top_w = max(sc_words, key=lambda x: len(x["word"]))
        scenes[i]["split_time"] = round(float(top_w["start"]), 3)
        emphasis_times.append(round(float(top_w["start"]), 3))
    else:
        scenes[i]["split_time"] = round((t0 + t1) * 0.5, 3)

# Organic Low-Profile Cinema Sound Design
SR = 44100


def make_tick(path, sr=SR):
    dur = 0.032
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    arr = np.sin(2 * np.pi * 240.0 * t) * np.exp(-95.0 * t) * np.minimum(1.0, t / 0.002)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.32).astype(np.float32)
    sf.write(path, arr, sr)


def make_chime(path, sr=SR):
    dur = 0.60
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    n1 = np.sin(2 * np.pi * 659.25 * t) * np.exp(-5.8 * t)
    n2 = (t >= 0.06) * np.sin(2 * np.pi * 987.77 * np.maximum(0.0, t - 0.06)) * np.exp(-5.0 * np.maximum(0.0, t - 0.06))
    arr = (n1 * 0.45 + n2 * 0.55) * np.minimum(1.0, t / 0.01)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.42).astype(np.float32)
    sf.write(path, arr, sr)


def make_boom(path, sr=SR):
    dur = 0.70
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    freq = 32.0 + 48.0 * np.exp(-8.0 * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    arr = np.sin(phase) * np.exp(-4.2 * t) * np.minimum(1.0, t / 0.012)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.65).astype(np.float32)
    sf.write(path, arr, sr)


def make_whoosh(path, sr=SR):
    dur = 0.24
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    rng = np.random.default_rng(19)
    noise = rng.normal(0, 1, len(t))
    smooth = np.convolve(noise, np.ones(28) / 28.0, mode="same")
    arr = smooth * (np.sin(np.pi * (t / dur)) ** 1.6)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.34).astype(np.float32)
    sf.write(path, arr, sr)


sfx_paths = {
    "pop": f"{WORK_DIR}/sfx_tick.wav",
    "chime": f"{WORK_DIR}/sfx_chime.wav",
    "boom": f"{WORK_DIR}/sfx_boom.wav",
    "whoosh": f"{WORK_DIR}/sfx_whoosh.wav",
}
make_tick(sfx_paths["pop"])
make_chime(sfx_paths["chime"])
make_boom(sfx_paths["boom"])
make_whoosh(sfx_paths["whoosh"])

sfx_events = [["whoosh", 0.0]]  # Cold-open snap transition into Scene 0
for i, scene in enumerate(scenes):
    t0, _ = scene_windows[i]
    sfx_kind = scene.get("sfx")
    if sfx_kind in ("boom", "chime", "whoosh"):
        sfx_events.append([sfx_kind, t0])
    if i > 0:
        sfx_events.append(["whoosh", max(0.0, t0 - 0.08)])
    for pill in scene.get("pills", []):
        et = find_word_time(i, pill.get("enter_word"), default_offset=0.45)
        pill["enter_time"] = et
        sfx_events.append(["pop", et])
    if scene.get("meter"):
        scene["meter"]["enter_time"] = find_word_time(i, scene["meter"].get("enter_word"), default_offset=0.5)

with open(f"{WORK_DIR}/script.json", "w") as f:
    json.dump(script_data, f, indent=2)

# Ambient cinematic curiosity BGM + soft pad fallback
BGM_PATH = f"{WORK_DIR}/bgm.mp3"
BGM_CREDIT = "Music: 'Crypto' by Kevin MacLeod (incompetech.com) — CC BY 4.0"
BGM_URLS = [
    ("https://incompetech.com/music/royalty-free/mp3-royaltyfree/Crypto.mp3",
     "Music: 'Crypto' by Kevin MacLeod (incompetech.com) — CC BY 4.0"),
    ("https://incompetech.com/music/royalty-free/mp3-royaltyfree/Pamgaea.mp3",
     "Music: 'Pamgaea' by Kevin MacLeod (incompetech.com) — CC BY 4.0"),
]


def make_synth_bgm(out_wav, total_dur, sr=SR):
    dur = total_dur + 3.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    pad = 0.45 * np.sin(2 * np.pi * 110.0 * t) + 0.30 * np.sin(2 * np.pi * 164.81 * t) + 0.15 * np.sin(2 * np.pi * 220.0 * t)
    pulse = 0.70 + 0.30 * (0.5 * (1.0 + np.sin(2 * np.pi * 1.2 * t))) ** 2
    arr = pad * pulse
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.30).astype(np.float32)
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
    BGM_CREDIT = "Music: Warm Ambient Synth Bed"

meta = {
    "voice_used": active_voice,
    "speech_wpm": round(wpm_est, 1),
    "scene_durations": scene_durations,
    "scene_windows": scene_windows,
    "full_audio": full_audio,
    "mouth_envelope": mouth_envelope,
    "words": words,
    "emphasis_times": emphasis_times,
    "sfx_paths": sfx_paths,
    "sfx_events": sfx_events,
    "bgm_path": BGM_PATH,
    "bgm_credit": BGM_CREDIT,
}
with open(f"{WORK_DIR}/audio_meta.json", "w") as f:
    json.dump(meta, f)
