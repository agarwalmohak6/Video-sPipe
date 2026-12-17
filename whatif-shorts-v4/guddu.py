"""Opt-in ElevenLabs production and offline verification for private Hindi cuts."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from urllib import request, error

import v4

NAME = "Guddu"
VOICE_ID = "kgahiNi1ApYO9Smx8aJY"
MODEL = "eleven_v4"
PROFILE = dict(
    spoken="Conversational Hindi. Expressive opening, clear names, quiet final pause.",
    voice=NAME, voice_id=VOICE_ID, provider="ElevenLabs", model=MODEL,
    captions="Separate timed Hindi SRT. Only checked short English headlines on picture.",
    picture="Original layered illustration, moving subjects and foreground, motivated cuts",
    fps=60, duration_seconds=[170, 175], max_wpm=180, final_hold_seconds=1.15,
    delivery="Private V4 review only",
)


def text_hash(text):
    return sha256(" ".join(text.split()).encode()).hexdigest()


def approved(p, directory):
    v4.require(v4.long_cut(p) and v4.authorized(p) == directory, "Check voice profile")
    v4.require(v4.read(directory / "brief.json")["digest"] == v4.digest(p), "Stale brief")
    script = (directory / "script.txt").read_text(encoding="utf-8").strip()
    v4.require(re.search("[अ-ह]", script) and not re.search(r"\d", script), "Check Hindi text")
    return script


def verify(p, directory):
    from finishing import filehash, probe, audio_length
    script = approved(p, directory)
    meta = v4.read(directory / "voice-review.json")
    for key, value in [("digest", v4.digest(p)), ("voice", NAME), ("voice_id", VOICE_ID),
                       ("provider", "ElevenLabs"), ("script_sha256", text_hash(script))]:
        v4.require(meta.get(key) == value, "Wrong narrator or script revision: " + key)
    v4.require(meta.get("source") in ("import", "api"), "Document the generated take")
    v4.require(meta.get("model") == MODEL and meta.get("settings", "").strip(),
               "Check model and generation settings")
    v4.require(meta.get("listened") is True and meta.get("pronunciation_notes", "").strip(),
               "Listen through the selected take before mixing")
    take = directory / "guddu.mp3"
    v4.require(filehash(take) == meta["take_sha256"], "Changed Guddu recording")
    seconds = audio_length(probe(take), "mp3")
    v4.require(0 < seconds <= PROFILE["duration_seconds"][1], "Review recording duration")
    return script, meta


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def generate(p, *, spend=False):
    """New recordings require a separate, explicit credit decision. Never retry a paid call."""
    from finishing import filehash, probe, audio_length
    directory = v4.authorized(p)
    script = approved(p, directory)
    target = directory / "guddu.mp3"
    receipt = directory / "generation.json"
    v4.require(not target.exists() and not receipt.exists(), "Preserve the existing take")
    v4.require(spend is True, "Use a reviewed import or approve ElevenLabs credits explicitly")
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    v4.require(bool(key), "No ElevenLabs credential. Import a Guddu take or configure the key.")
    data = json.dumps({"text": script, "model_id": MODEL, "language_code": "hi"}).encode()
    req = request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}?output_format=mp3_44100_128",
        data=data, headers={"Content-Type": "application/json", "Accept": "audio/mpeg",
                            "xi-api-key": key})
    lock = directory / "generation.pending"
    with lock.open("x") as f:
        f.write(text_hash(script))
    # A network failure may still have used credits. Keep this marker for manual reconciliation.
    try:
        with request.build_opener(NoRedirect).open(req, timeout=180) as response:
            v4.require(response.headers.get_content_type() == "audio/mpeg", "Expected MP3")
            raw = response.read(12_000_001)
    except error.HTTPError as exc:
        raise ValueError(f"ElevenLabs HTTP {exc.code}. Check history before any retry.") from None
    except OSError:
        raise ValueError("ElevenLabs unavailable. Check history before any retry.") from None
    v4.require(3000 < len(raw) <= 12_000_000, "Check the returned MP3")
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        part = Path(tmp) / "recording.mp3"
        part.write_bytes(raw)
        audio_length(probe(part), "mp3")
        target.hardlink_to(part)
    v4.write(receipt, dict(provider="ElevenLabs", voice=NAME, voice_id=VOICE_ID, model=MODEL,
                            settings="Provider defaults, hi, mp3_44100_128", source="api",
                            digest=v4.digest(p), script_sha256=text_hash(script),
                            take_sha256=filehash(target), listened=False, pronunciation_notes=""))
    lock.unlink()
    return target


def srt(cues, expected):
    def stamp(t):
        ms = round(1000 * t)
        return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
    v4.require(" ".join(expected.split()) == " ".join(" ".join(c["text"].split()) for c in cues),
               "Hindi captions do not match the reviewed take script")
    return "".join(f"{i}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}\n\n"
                   for i, c in enumerate(cues, 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id")
    parser.add_argument("--use-credits", action="store_true")
    args = parser.parse_args()
    try:
        print(generate(v4.choose(args.id), spend=args.use_credits))
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(str(exc)) from None
