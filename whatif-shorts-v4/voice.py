"""Local Hindi auditions for a single approved episode. No external speech API."""
import argparse
from pathlib import Path
import re
import tempfile
import wave

import v4

VOICES = ("hm_omega", "hm_psi", "hf_alpha", "hf_beta")


def takes(p, script):
    v4.require(script["digest"] == v4.digest(p), "Stale narration")
    cues = script["takes"]
    v4.require(isinstance(cues, list) and cues, "Supply reviewed takes")
    for cue in cues:
        sentence = cue["text"]
        v4.require(2 <= len(sentence.split()) <= 28 and re.search(r"[अ-ह]", sentence),
                   "Use short natural Hindi phrases")
        v4.require(not re.search(r"[0-9०-९\n]", sentence), "Write numbers out in the spoken take")
        v4.require(cue["claims"] and set(cue["claims"]) <= p["claims"].keys(), "Unsupported voice line")
    return cues


def synthesize(p, voice, speed):
    folder = v4.authorized(p)
    v4.require(not v4.long_cut(p), "This profile requires ElevenLabs Guddu")
    v4.require(v4.read(folder / "brief.json")["digest"] == v4.digest(p), "Check approved brief")
    v4.require(.88 <= speed <= 1.0 and voice in (*VOICES, "audition"), "Check voice and rate")
    script = v4.read(folder / "narration.json")
    cues = takes(p, script)
    audition = voice == "audition"
    selected = VOICES if audition else (voice,)
    if audition:
        cues = cues[:2]
    else:
        review = v4.read(folder / "voice-review.json")
        v4.require(review["voice"] == voice and review["speed"] == speed and
                   review["digest"] == v4.digest(p) and review["listened"] is True and
                   review["pronunciation_notes"].strip(), "Listen and choose the best clear read")
        v4.require(set(p["core"]) <= {k for c in cues for k in c["claims"]}, "Incomplete narration")
    target = folder / ("auditions" if audition else "takes")
    v4.require(not target.exists(), "Preserve or archive earlier takes first")
    import numpy as np
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="h", repo_id="hexgrad/Kokoro-82M")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp) / "audio"
        stage.mkdir()
        lengths = {}
        for candidate in selected:
            for i, cue in enumerate(cues):
                results = list(pipe(cue["text"], voice=candidate, speed=speed))
                v4.require(len(results) == 1 and results[0].audio is not None, "Split the take by hand")
                samples = results[0].audio.detach().cpu().numpy().flatten()
                v4.require(samples.size > 6000 and np.isfinite(samples).all() and samples.std() > .002,
                           "Empty or unusable take")
                samples = samples * min(1, .92/abs(samples).max())
                name = f"{candidate}-{i+1:02d}.wav"
                with wave.open(str(Path(stage) / name), "wb") as out:
                    out.setparams((1, 2, 24000, 0, "NONE", "NONE"))
                    out.writeframes((samples*32767).round().astype("<i2").tobytes())
                lengths[name] = round(len(samples)/24000, 3)
        v4.write(Path(stage) / "durations.json", lengths)
        Path(stage).rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("id")
    parser.add_argument("voice", choices=("audition", *VOICES))
    parser.add_argument("--speed", default=.94, type=float)
    args = parser.parse_args()
    try:
        cards = v4.proposals()
        card = next((p for p in cards if p["id"] == args.id), None)
        v4.require(card, "Select a proposal first")
        print(synthesize(card, args.voice, args.speed))
    except (ValueError, OSError, KeyError, ImportError) as err:
        raise SystemExit(str(err)) from None
