import json
import os
import subprocess
import numpy as np
import soundfile as sf

WORK_DIR = os.environ.get("WHATIF_WORK_DIR") or "/tmp/video_work"
os.makedirs(WORK_DIR, exist_ok=True)
with open(f"{WORK_DIR}/script.json") as f:
    script_data = json.load(f)
with open(f"{WORK_DIR}/audio_meta.json") as f:
    meta = json.load(f)

OUT_DIR = script_data.get("out_dir", "/tmp/video_out")
os.makedirs(OUT_DIR, exist_ok=True)
FINAL_OUTPUT = os.path.join(OUT_DIR, "final_whatif_short.mp4")

raw_video = f"{WORK_DIR}/toon_video.mp4"
full_audio = meta["full_audio"]
sfx_paths = meta["sfx_paths"]
sfx_events = meta["sfx_events"]
bgm_path = meta.get("bgm_path")
bgm_credit = meta.get("bgm_credit", "")
total_dur = sum(meta["scene_durations"])


def run_ff(cmd, label=""):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"FFmpeg failed [{label}]:\n{r.stderr[-1500:]}")


SR = 44100
sfx_arrays = {k: sf.read(p, dtype="float32")[0] for k, p in sfx_paths.items() if os.path.exists(p)}
sfx_mix = np.zeros(int(total_dur * SR) + SR, dtype=np.float32)

gains = {"pop": 0.24, "chime": 0.36, "boom": 0.56, "whoosh": 0.28}
for kind, ts in sfx_events:
    arr = sfx_arrays.get(kind)
    if arr is None:
        continue
    pos = max(0, int(ts * SR))
    end_pos = min(pos + len(arr), len(sfx_mix))
    sfx_mix[pos:end_pos] += arr[: end_pos - pos] * gains.get(kind, 0.32)

sfx_track = f"{WORK_DIR}/sfx_track.wav"
sf.write(sfx_track, np.clip(sfx_mix, -0.90, 0.90), SR)

# Broadcast mastering: -14 LUFS target, <= -1.6 dB true peak, BGM ducked ~20 dB below voice
inputs = ["-i", raw_video, "-i", full_audio, "-i", sfx_track]
filter_parts = [
    "[1:a]aresample=44100,aformat=channel_layouts=stereo[v_norm]",
    "[2:a]aresample=44100,aformat=channel_layouts=stereo[s_norm]",
    "[v_norm][s_norm]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.6:LRA=9[a_out]",
]

if bgm_path and os.path.exists(str(bgm_path)):
    inputs += ["-stream_loop", "-1", "-i", str(bgm_path)]
    fade_st = max(0.5, total_dur - 1.4)
    filter_parts = [
        "[1:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[voice_key][voice_pass]",
        "[2:a]aresample=44100,aformat=channel_layouts=stereo[s_norm]",
        f"[3:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.085,afade=t=out:st={fade_st:.2f}:d=1.4[bgm_raw]",
        "[bgm_raw][voice_key]sidechaincompress=threshold=0.018:ratio=6.0:attack=12:release=300[bgm_ducked]",
        "[voice_pass][s_norm]amix=inputs=2:duration=first:normalize=0[vsfx]",
        "[vsfx][bgm_ducked]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.6:LRA=9[a_out]",
    ]

cmd = [
    "ffmpeg", "-y",
    *inputs,
    "-filter_complex", ";".join(filter_parts),
    "-map", "0:v",
    "-map", "[a_out]",
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "192k",
    "-shortest",
    "-movflags", "+faststart",
    FINAL_OUTPUT,
]
run_ff(cmd, "final_mux")

size_mb = os.path.getsize(FINAL_OUTPUT) / 1e6
print("\n" + "=" * 60)
print(f"DONE (V2) -> {FINAL_OUTPUT}")
print(f"Size      : {size_mb:.1f} MB | {total_dur:.1f}s @ ~{meta.get('speech_wpm', '?')} WPM ({meta.get('voice_used', '?')})")
print(f"Title     : {script_data['title']}")
print(f"Desc      :\n{script_data['description']}")
print(f"Credit    : {bgm_credit}")
print("=" * 60)
