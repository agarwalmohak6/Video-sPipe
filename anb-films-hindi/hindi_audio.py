"""
ANB Films — Multi-Voice Hindi Cartoon TTS + Village Ambience & Soundscape Engine.

Features:
  - Chhota-Bheem-style multi-character casting via Edge-TTS (--pitch / --rate profiles)
  - Zero-cost millisecond SRT cue extraction directly from Edge-TTS (100% Devanagari accuracy)
  - Automatic proportional phrase splitting (>8 words split neatly across timestamps)
  - Procedural monsoon rain ambience, wok tadka sizzle, brass bell, sparkle chime & pentatonic BGM
"""
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import numpy as np
import soundfile as sf

SR = 44100

CAST_VOICES = {
    "narrator":     {"voice": "hi-IN-SwaraNeural",  "rate": "-4%", "pitch": "-2Hz"},
    "kid_hero":     {"voice": "hi-IN-SwaraNeural",  "rate": "+6%", "pitch": "+20Hz"},
    "kid_funny":    {"voice": "hi-IN-SwaraNeural",  "rate": "+8%", "pitch": "+32Hz"},
    "uncle":        {"voice": "hi-IN-MadhurNeural", "rate": "-2%", "pitch": "-10Hz"},
    "elder_female": {"voice": "hi-IN-SwaraNeural",  "rate": "-5%", "pitch": "-10Hz"},
}

SRT_TS_RE = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


def get_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def _parse_ts(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_srt_cues(srt_path, fallback_text, total_dur):
    """Parse Edge-TTS SRT timing into short crisp subtitle phrases (<8 words each)."""
    raw_cues = []
    if os.path.exists(srt_path):
        with open(srt_path, encoding="utf-8", errors="ignore") as f:
            blocks = re.split(r"\r?\n\r?\n+", f.read().strip())
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            for idx_l, ln in enumerate(lines):
                m = SRT_TS_RE.search(ln)
                if m:
                    t0 = _parse_ts(*m.groups()[:4])
                    t1 = _parse_ts(*m.groups()[4:])
                    txt = " ".join(lines[idx_l + 1:]).strip()
                    if txt and t1 > t0:
                        raw_cues.append((t0, min(total_dur, t1), txt))
                    break

    if not raw_cues:
        raw_cues = [(0.08, max(0.3, total_dur - 0.12), fallback_text)]

    split_cues = []
    for t0, t1, txt in raw_cues:
        words = txt.split()
        if len(words) <= 8:
            split_cues.append((t0, t1, txt))
            continue
        chunks = [" ".join(words[i:i + 7]) for i in range(0, len(words), 7)]
        total_chars = max(1, sum(len(c) for c in chunks))
        cur = t0
        span = max(0.4, t1 - t0)
        for idx_c, ch in enumerate(chunks):
            dt = span * (len(ch) / total_chars)
            nxt = t1 if idx_c == len(chunks) - 1 else min(t1, cur + dt)
            split_cues.append((cur, nxt, ch))
            cur = nxt
    return split_cues


def _tts_line(text, speaker, out_mp3, out_srt):
    prof = CAST_VOICES.get(speaker, CAST_VOICES["narrator"])
    attempts = [
        (prof["voice"], prof["rate"], prof["pitch"]),
        (prof["voice"], "+0%", "+0Hz"),
        ("hi-IN-MadhurNeural", "+0%", "+0Hz"),
    ]
    last_err = None
    for voice, rate, pitch in attempts:
        for _ in range(2):
            try:
                subprocess.run(
                    [
                        sys.executable, "-m", "edge_tts",
                        "--voice", voice,
                        f"--rate={rate}",
                        f"--pitch={pitch}",
                        "--text", text,
                        "--write-media", out_mp3,
                        "--write-subtitles", out_srt,
                        "--no-progress",
                    ],
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=45,
                )
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 400:
                    return
            except Exception as e:
                last_err = e
                time.sleep(0.7)
    raise RuntimeError(f"Hindi TTS failed for {speaker}: {last_err}")


def _render_single_line(job):
    scene_i, line_i, speaker, text, pause_after, audio_dir = job
    mp3_raw = os.path.join(audio_dir, f"s{scene_i:02d}_l{line_i:02d}_raw.mp3")
    srt_path = os.path.join(audio_dir, f"s{scene_i:02d}_l{line_i:02d}.srt")
    wav_norm = os.path.join(audio_dir, f"s{scene_i:02d}_l{line_i:02d}.wav")

    _tts_line(text, speaker, mp3_raw, srt_path)
    subprocess.run([
        "ffmpeg", "-y", "-i", mp3_raw,
        "-af", (
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB,"
            "areverse,"
            f"apad=pad_dur={max(0.10, pause_after):.2f},"
            "loudnorm=I=-16:TP=-1.5:LRA=10"
        ),
        "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", wav_norm,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    samples, wav_sr = sf.read(wav_norm, dtype="float32")
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    dur = len(samples) / max(1, wav_sr)
    fps_lip = 24
    spf = max(1, int(wav_sr / fps_lip))
    n_env = max(1, int(round(dur * fps_lip)))
    raw_rms = []
    for k in range(n_env):
        chunk = samples[k * spf:(k + 1) * spf]
        raw_rms.append(float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) else 0.0)
    env_np = np.array(raw_rms, dtype=np.float32)
    norm_ref = max(1e-4, float(np.percentile(env_np, 94)))
    env_24fps = [round(float(min(1.0, max(0.0, v / norm_ref))), 2) for v in env_np]
    cues = parse_srt_cues(srt_path, text, dur)
    return scene_i, line_i, speaker, wav_norm, dur, cues, env_24fps


def _make_sfx_bank(audio_dir):
    paths = {}
    rng = np.random.default_rng(42)

    # 1. Gentle rain thunder rumble
    p = os.path.join(audio_dir, "sfx_thunder.wav")
    dur = 1.6
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    noise = rng.normal(0, 1, len(t))
    smooth = np.convolve(noise, np.ones(220) / 220.0, mode="same")
    env = np.sin(np.pi * t / dur) * np.exp(-1.4 * t)
    arr = smooth * env
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.55).astype(np.float32)
    sf.write(p, arr, SR)
    paths["rain_thunder"] = p

    # 2. Hot wok / tadka sizzle
    p = os.path.join(audio_dir, "sfx_sizzle.wav")
    dur = 1.25
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    hiss = rng.normal(0, 1, len(t))
    hiss = hiss - np.convolve(hiss, np.ones(12) / 12.0, mode="same")
    env = np.minimum(1.0, t / 0.08) * np.exp(-1.8 * t)
    arr = hiss * env
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.30).astype(np.float32)
    sf.write(p, arr, SR)
    paths["wok_sizzle"] = p

    # 3. Brass school/cycle bell
    p = os.path.join(audio_dir, "sfx_bell.wav")
    dur = 0.75
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    arr = (np.sin(2 * np.pi * 1175 * t) * 0.6 + np.sin(2 * np.pi * 2350 * t) * 0.35) * np.exp(-6.0 * t)
    arr *= np.minimum(1.0, t / 0.004)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.45).astype(np.float32)
    sf.write(p, arr, SR)
    paths["bell"] = p

    # 4. Playful cartoon pop
    p = os.path.join(audio_dir, "sfx_pop.wav")
    dur = 0.09
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    phase = 2 * np.pi * np.cumsum(380 + 620 * (t / dur)) / SR
    arr = np.sin(phase) * np.exp(-28 * t) * np.minimum(1.0, t / 0.004)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.45).astype(np.float32)
    sf.write(p, arr, SR)
    paths["laugh_pop"] = p

    # 5. Sparkle magic chime arpeggio
    p = os.path.join(audio_dir, "sfx_chime.wav")
    dur = 0.85
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    notes = [(0.0, 1046.5), (0.08, 1318.5), (0.16, 1568.0), (0.24, 2093.0)]
    arr = np.zeros_like(t)
    for st, fq in notes:
        dt = np.maximum(0.0, t - st)
        arr += (t >= st) * np.sin(2 * np.pi * fq * dt) * np.exp(-6.5 * dt)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.42).astype(np.float32)
    sf.write(p, arr, SR)
    paths["magic_chime"] = p

    # 6. Gentle wind whoosh
    p = os.path.join(audio_dir, "sfx_whoosh.wav")
    dur = 0.28
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    smooth = np.convolve(rng.normal(0, 1, len(t)), np.ones(22) / 22.0, mode="same")
    arr = smooth * (np.sin(np.pi * t / dur) ** 1.4)
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.35).astype(np.float32)
    sf.write(p, arr, SR)
    paths["whoosh"] = p

    return paths


def _make_warm_storybook_bgm(out_wav, total_dur):
    """Warm Bhupali-scale Indian storytelling melody + soft drone bed."""
    dur = total_dur + 4.0
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # Soft warm tanpura-like drone (Sa=261.63, Pa=392.0)
    drone = 0.16 * np.sin(2 * np.pi * 130.81 * t) + 0.12 * np.sin(2 * np.pi * 196.0 * t)
    # Gentle cheerful pentatonic flute notes every ~0.75s (C5, D5, E5, G5, A5)
    scale = [523.25, 587.33, 659.25, 783.99, 880.0, 659.25, 587.33, 523.25]
    step_s = 0.75
    mel = np.zeros(n, dtype=np.float32)
    step_samples = int(step_s * SR)
    t_note = np.linspace(0, step_s, step_samples, endpoint=False)
    note_env = np.sin(np.pi * t_note / step_s) ** 1.3 * np.exp(-1.5 * t_note)
    for idx in range(0, int(dur / step_s)):
        st = idx * step_samples
        en = min(n, st + step_samples)
        fq = scale[(idx * 3 + (idx // 4)) % len(scale)]
        sig = np.sin(2 * np.pi * fq * t_note[:en - st]) * 0.28 + np.sin(2 * np.pi * fq * 2 * t_note[:en - st]) * 0.04
        mel[st:en] += sig * note_env[:en - st]
    arr = drone + mel
    arr = (arr / max(1e-6, np.max(np.abs(arr))) * 0.35).astype(np.float32)
    sf.write(out_wav, arr, SR)


def synthesize_story_audio(story_data, work_dir, intro_dur=3.5, outro_dur=4.0):
    """Synthesize multi-voice Hindi TTS, SRT subtitles, ambience & BGM into work_dir."""
    audio_dir = os.path.join(work_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    scenes = story_data["scenes"]

    # Render Scene 0 Line 0 fail-fast before fan-out
    jobs = []
    for s_i, sc in enumerate(scenes):
        for l_i, ln in enumerate(sc["lines"]):
            jobs.append((s_i, l_i, ln["speaker"], ln["text"], ln.get("pause_after", 0.22), audio_dir))

    print(f"Synthesizing {len(jobs)} Hindi dialogue lines across {len(scenes)} scenes...", flush=True)
    first_res = _render_single_line(jobs[0])
    results = [first_res]
    if len(jobs) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results.extend(pool.map(_render_single_line, jobs[1:]))
    results.sort(key=lambda r: (r[0], r[1]))

    # Assemble voice track with intro + per-scene narration + outro silence
    intro_wav = os.path.join(audio_dir, "intro_sil.wav")
    outro_wav = os.path.join(audio_dir, "outro_sil.wav")
    sf.write(intro_wav, np.zeros(int(SR * intro_dur), dtype=np.float32), SR)
    sf.write(outro_wav, np.zeros(int(SR * outro_dur), dtype=np.float32), SR)

    by_scene = {i: [] for i in range(len(scenes))}
    for res in results:
        by_scene[res[0]].append(res)

    concat_list = os.path.join(audio_dir, "voice_concat.txt")
    with open(concat_list, "w") as f:
        f.write(f"file '{intro_wav}'\n")
        for s_i in range(len(scenes)):
            for _, _, _, wf, _, _, _ in by_scene[s_i]:
                f.write(f"file '{wf}'\n")
        f.write(f"file '{outro_wav}'\n")

    voice_full = os.path.join(audio_dir, "voice_full.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", voice_full],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    scene_windows = []
    scene_durations = []
    line_windows = {}
    subtitles = []
    speaker_timeline = []
    sfx_events = [("magic_chime", 0.35)]

    t_cursor = intro_dur
    for s_i, sc in enumerate(scenes):
        sc_start = t_cursor
        if sc.get("sfx") and sc["sfx"] != "none":
            sfx_events.append((sc["sfx"], sc_start + 0.12))
        elif s_i > 0:
            sfx_events.append(("whoosh", max(0.0, sc_start - 0.05)))

        for _, l_i, spk, _, dur, cues, env_24fps in by_scene[s_i]:
            line_windows[(s_i, l_i)] = (t_cursor, t_cursor + dur)
            speaker_timeline.append({
                "scene_idx": s_i,
                "start": round(t_cursor, 3),
                "end": round(t_cursor + dur, 3),
                "speaker": spk,
                "env": env_24fps,
            })
            for c0, c1, c_txt in cues:
                subtitles.append({
                    "start": round(t_cursor + c0, 3),
                    "end": round(t_cursor + c1, 3),
                    "speaker": spk,
                    "text": c_txt,
                })
            t_cursor += dur

        scene_durations.append(round(t_cursor - sc_start, 3))
        scene_windows.append([round(sc_start, 3), round(t_cursor, 3)])

    beat_windows = []
    for b in story_data.get("beats") or []:
        s_i = int(b.get("scene_idx", 0))
        l_i = int(b.get("line_idx", 0))
        t0, t1 = line_windows.get((s_i, l_i), tuple(scene_windows[s_i]))
        f0, f1 = b.get("sub_slice") or (0.0, 1.0)
        span = max(0.1, t1 - t0)
        beat_windows.append([round(t0 + span * float(f0), 3), round(t0 + span * float(f1), 3)])

    total_dur = round(t_cursor + outro_dur, 3)
    sfx_events.append(("magic_chime", max(intro_dur, total_dur - outro_dur + 0.3)))

    # Build ambience + SFX overlay track
    sfx_bank = _make_sfx_bank(audio_dir)
    sfx_arrays = {k: sf.read(p, dtype="float32")[0] for k, p in sfx_bank.items()}
    amb_sfx = np.zeros(int(total_dur * SR) + SR, dtype=np.float32)

    rng = np.random.default_rng(7)
    rain_bed = np.convolve(rng.normal(0, 1, SR * 6), np.ones(18) / 18.0, mode="same")
    rain_bed = (rain_bed / max(1e-6, np.max(np.abs(rain_bed))) * 0.065).astype(np.float32)
    for s_i, sc in enumerate(scenes):
        if sc.get("ambience") == "rain":
            st_s, en_s = int(scene_windows[s_i][0] * SR), int(scene_windows[s_i][1] * SR)
            pos = st_s
            while pos < en_s:
                take = min(len(rain_bed), en_s - pos)
                amb_sfx[pos:pos + take] += rain_bed[:take]
                pos += take

    for kind, ts in sfx_events:
        arr = sfx_arrays.get(kind)
        if arr is None:
            continue
        pos = max(0, int(ts * SR))
        end = min(pos + len(arr), len(amb_sfx))
        amb_sfx[pos:end] += arr[:end - pos]

    amb_sfx_wav = os.path.join(audio_dir, "amb_sfx.wav")
    sf.write(amb_sfx_wav, np.clip(amb_sfx[:int(total_dur * SR)], -0.95, 0.95), SR)

    # Warm BGM track (CC-BY track with pentatonic fallback)
    bgm_path = os.path.join(audio_dir, "bgm.mp3")
    if not (os.path.exists(bgm_path) and os.path.getsize(bgm_path) > 80_000):
        for url in (
            "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3",
            "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Pamgaea.mp3",
        ):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=15) as resp, open(bgm_path, "wb") as out:
                    out.write(resp.read())
                if os.path.getsize(bgm_path) > 80_000:
                    break
            except Exception:
                pass
    if not (os.path.exists(bgm_path) and os.path.getsize(bgm_path) > 80_000):
        bgm_path = os.path.join(audio_dir, "bgm_pentatonic.wav")
        _make_warm_storybook_bgm(bgm_path, total_dur)

    # Mix voice + ambience/SFX + sidechain-ducked BGM cleanly once
    final_audio = os.path.join(audio_dir, "master_story_audio.m4a")
    fade_st = max(1.0, total_dur - 2.0)
    filter_complex = (
        "[0:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[vkey][vpass];"
        "[1:a]aresample=44100,aformat=channel_layouts=stereo[sfx];"
        f"[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.14,afade=t=out:st={fade_st:.2f}:d=2.0[bgm_raw];"
        "[bgm_raw][vkey]sidechaincompress=threshold=0.025:ratio=4.5:attack=15:release=260[bgm_duck];"
        "[vpass][sfx]amix=inputs=2:duration=first:normalize=0[vs];"
        "[vs][bgm_duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a_out]"
    )
    subprocess.run([
        "ffmpeg", "-y",
        "-i", voice_full,
        "-i", amb_sfx_wav,
        "-stream_loop", "-1", "-i", bgm_path,
        "-filter_complex", filter_complex,
        "-map", "[a_out]",
        "-c:a", "aac", "-b:a", "192k",
        "-t", f"{total_dur:.3f}",
        final_audio,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    meta = {
        "intro_dur": intro_dur,
        "outro_dur": outro_dur,
        "total_dur": total_dur,
        "scene_durations": scene_durations,
        "scene_windows": scene_windows,
        "beat_windows": beat_windows,
        "subtitles": subtitles,
        "speaker_timeline": speaker_timeline,
        "master_audio": final_audio,
    }
    with open(os.path.join(work_dir, "audio_meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Hindi Audio Ready -> {total_dur:.1f}s ({total_dur/60:.2f} min), {len(subtitles)} subtitle cues")
    return meta
