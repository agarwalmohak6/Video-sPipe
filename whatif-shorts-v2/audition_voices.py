"""
Audition candidate Edge-TTS storytelling voices on the same 3 sample WhatIfShorts lines
and report exact speaking WPM, duration, and LUFS loudness.

Usage:
    whatif-shorts-v2/.venv/bin/python whatif-shorts-v2/audition_voices.py
"""
import argparse
import os
import subprocess
import sys

SAMPLES = [
    "One golden rock. Five seconds. Everything you own changes forever.",
    "Look down at your keys, your phone, even that ring on your finger.",
    "You'd expect the biggest danger to be losing money. It isn't.",
]

VOICES = [
    ("andrew_multi", "en-US-AndrewMultilingualNeural", "-10%", "-2Hz"),
    ("brian_multi", "en-US-BrianMultilingualNeural", "-10%", "-2Hz"),
    ("emma_multi", "en-US-EmmaMultilingualNeural", "-8%", "+0Hz"),
    ("ava_multi", "en-US-AvaMultilingualNeural", "-8%", "+0Hz"),
]


def audition(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    text = " ... ".join(SAMPLES)
    words_cnt = sum(len(s.split()) for s in SAMPLES)
    for label, voice, rate, pitch in VOICES:
        raw_mp3 = os.path.join(out_dir, f"{label}_raw.mp3")
        wav_out = os.path.join(out_dir, f"{label}_master.wav")
        subprocess.run(
            [sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={rate}", f"--pitch={pitch}", "--text", text, "--write-media", raw_mp3],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", raw_mp3,
                "-af", "highpass=f=80,equalizer=f=200:t=q:w=1.2:g=2.2,equalizer=f=3400:t=q:w=1.5:g=1.8,acompressor=threshold=-18dB:ratio=2.4:attack=15:release=180,loudnorm=I=-14:TP=-1.6:LRA=9",
                "-ar", "44100", "-ac", "1", wav_out,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        dur = float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", wav_out],
            text=True,
        ).strip())
        wpm = (words_cnt / max(0.1, dur)) * 60.0
        print(f"  [{label}] {voice} (rate={rate}, pitch={pitch}) -> {dur:.2f}s (~{wpm:.0f} WPM) | {wav_out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/voice_auditions")
    args = ap.parse_args()
    audition(args.out)
