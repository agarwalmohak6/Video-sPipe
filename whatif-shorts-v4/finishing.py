"""Finish a reviewed picture master, timed Hindi captions and clean audio. No network or upload."""
from hashlib import file_digest
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import branding

from v4 import FORMATS, profile, long_cut, digest, read, require, write

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Voice,Noto Sans Devanagari,86,&H00FFFFFF,&H00FFFFFF,&H00131315,&H60000000,-1,0,0,0,100,100,0,0,1,5,2,2,80,170,488,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
INPUTS = ("picture.mp4", "sound.wav", "cover.jpg")
BANNED = re.compile(r"diagram\s+not\s+to\s+scale|not to scale|placeholder|temp text|lorem ipsum|stock footage|watermark|TODO|TBD|shot [0-9]+", re.I)


def filehash(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def stamp(t):
    cs = round(100*t)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


def clean(s):
    require(isinstance(s, str) and s.strip() and not BANNED.search(s), "Check on-screen words")
    require(not re.search(r"[{}\\\x00-\x1f]", s), "Plain text only")
    return s


def evidence(ids, p):
    require(isinstance(ids, list) and ids and set(ids) <= p["claims"].keys(), "Unlinked claim")


def timeline(p, edit, duration):
    policy = profile(p)
    doc = long_cut(p)
    low, high = policy["duration_seconds"]
    if doc:
        require(edit["voice"] == policy["voice"], "Expected Guddu")
        from illustration import validate_cuts
        cuts = edit["shots"]
        require(35 <= len(cuts) <= 90, "Review visual pacing")
        require(all(s["action"].strip() for s in cuts), "Missing action")
        validate_cuts([s["start"] for s in cuts], duration)
    require(low <= duration <= high, "Adjust duration")
    require(edit["digest"] == digest(p), "Edit belongs to another revision")
    require(edit["voice"].strip() and edit["rights"].strip(), "Document narrator and asset rights")
    beats = edit["beats"]
    order = FORMATS[p["format"]]
    require([b["stage"] for b in beats] == list(order), "Incomplete story arc")
    require(beats[0]["start"] == 0 and beats[1]["start"] <= 8, "Show the puzzle immediately")
    starts = [b["start"] for b in beats] + [duration]
    count, previous, linked = 0, 0, set()
    lines = [HEADER]
    for i, b in enumerate(beats):
        start, end = starts[i:i+2]
        require(start < end and b["visual"].strip() and b["captions"], "Incomplete beat")
        require(b["captions"][0]["start"] <= start + 2.5, "Late narration in beat")
        evidence(b["claims"], p)
        linked.update(b["claims"])
        for label in b.get("labels", []):
            require(len(clean(label).split()) <= 4, "Long label")
        for cue in b["captions"]:
            a, z = cue["start"], cue["end"]
            require(start <= a < z <= end and a >= previous and z-a >= .72, "Check caption timing")
            require(previous or a <= 1.2, "Late opening")
            tokens = clean(cue["text"]).split()
            if doc:
                require(re.search("[अ-ह]", cue["text"]) and len(tokens) <= 10 and
                        len(cue["text"]) <= 62 and len(tokens)/(z-a) <= 5.2, "Review Hindi cue")
            else:
                require(len(tokens) <= 5 and len(cue["text"]) <= 36 and len(tokens)/(z-a) <= 3.7,
                    "Shorten the caption or allow more reading time")
            at = cue.get("emphasis")
            if at is not None:
                require(type(at) is int and 0 <= at < len(tokens), "Unknown emphasis word")
                tokens[at] = r"{\c&H0045DFFF&}" + tokens[at] + r"{\r}"
            lines.append(f"Dialogue: 0,{stamp(a)},{stamp(z)},Voice,,0,0,0,,{' '.join(tokens)}\n")
            previous = z
            count += len(tokens)
    require(set(p["core"]) <= linked, "Missing central evidence")
    require(set(beats[-2]["claims"]) & set(p["core"]), "Result must answer the question")
    require(previous <= duration - policy["final_hold_seconds"], "Let the ending breathe")
    require(count*60/previous <= policy["max_wpm"], "Narration too fast")
    cover = edit["cover"]
    evidence(cover["claims"], p)
    require(set(cover["claims"]) <= linked and cover["frame_reason"].strip(), "Cover must match film")
    if cover["headline"]:
        require(len(clean(cover["headline"]).split()) <= 5, "Shorten headline")
    require(duration - previous <= 3.5, "Excessive tail")
    return "".join(lines)


def run(command, directory):
    p = subprocess.run(command, cwd=directory, capture_output=True, text=True)
    require(p.returncode == 0, p.stderr[-1000:] or "Media check failed")
    return p.stdout


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", path.name], path.parent))


def picture(info, kind):
    streams = [s for s in info["streams"] if s["codec_type"] == "video"]
    require(len(streams) == 1, "One picture stream required")
    s = streams[0]
    require((s["width"], s["height"]) == (1080, 1920), "Expected 1080 × 1920")
    require(s.get("sample_aspect_ratio", "1:1") in ("1:1", "N/A"), "Use square pixels")
    require(all(d.get("rotation", 0) == 0 for d in s.get("side_data_list", [])), "Bake in rotation")
    if kind == "cover":
        require(s["codec_name"] == "mjpeg", "Expected JPEG")
        return
    require(s["avg_frame_rate"] in ("30/1", "60/1"), "Use 30 or 60 fps")
    if kind == "final":
        require(s["codec_name"] == "h264" and s["pix_fmt"] == "yuv420p", "Unexpected final codec")
    return float(s["duration"])


def audio_length(info, codec):
    streams = [s for s in info["streams"] if s["codec_type"] == "audio"]
    require(len(streams) == 1 and streams[0]["codec_name"].startswith(codec), "Check audio codec")
    return float(streams[0]["duration"])


def verify_inputs(p, directory):
    edit = read(directory / "edit.json")
    for name in INPUTS:
        require(filehash(directory / name) == edit["hashes"][name], "Changed asset " + name)
    duration = picture(probe(directory / "picture.mp4"), "input")
    sound = audio_length(probe(directory / "sound.wav"), "pcm_")
    require(abs(sound-duration) < .05, "Picture and sound lengths differ")
    picture(probe(directory / "cover.jpg"), "cover")
    require((directory / "cover.jpg").stat().st_size < 2_000_000, "Reduce JPEG size")
    require(all(edit["review"][k] is True for k in
                ("source_match", "voice_clear", "clean_frames", "phone_cover", "complete_ending")),
            "Finish editorial review first")
    captions = timeline(p, edit, duration)
    if long_cut(p):
        import guddu
        script, meta = guddu.verify(p, directory)
        require(meta["take_sha256"] == edit["take_sha256"] and
                filehash(directory / "voice-review.json") == edit["voice_review_sha256"],
                "Changed voice review")
        require(meta["sound_sha256"] == edit["hashes"]["sound.wav"], "Review the mix again")
        streams = probe(directory / "picture.mp4")["streams"]
        require(len(streams) == 1 and streams[0]["avg_frame_rate"] == "60/1"
                and streams[0]["codec_name"] == "h264" and streams[0]["pix_fmt"] == "yuv420p",
                "Use a silent 60 fps H.264 master")
        captions = guddu.srt([c for b in edit["beats"] for c in b["captions"]], script)
    return captions, duration


def measure(path):
    raw = run(["ffmpeg", "-nostdin", "-v", "error", "-i", path.name, "-map", "0:a:0",
               "-af", "ebur128=peak=true:metadata=1,ametadata=print:file=-",
               "-f", "null", "-"], path.parent)
    def last(key):
        return float(re.findall(r"lavfi\.r128\." + key + r"=([^\s]+)", raw)[-1])
    level, peak = last("I"), last("true_peak")
    require(math.isfinite(level) and -18 <= level <= -13 and 0 < peak < 1,
            "Check dialogue loudness or clipping")
    return {"integrated_lufs": level, "peak_dbtp": round(20*math.log10(peak), 2)}


def encode_args(target, marks=()):
    return ["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", "picture.mp4", "-i", "sound.wav",
            *branding.video_args(classic=True, marks=marks),
            "-af", "loudnorm=I=-16:LRA=8:TP=-1.8,aresample=48000,asetpts=N/SR/TB", "-ar", "48000", "-ac", "2",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)]


def check_output(path, duration):
    meta = probe(path)
    seconds = picture(meta, "final")
    require(abs(seconds-duration) < .05 and abs(seconds-audio_length(meta, "aac")) < .05,
            "Truncated or unsynchronized export")
    return {"seconds": seconds, "sha256": filehash(path), **measure(path)}


def documentary_args(target, marks=()):
    return ["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", "picture.mp4", "-i", "sound.wav",
            *branding.video_args(marks=marks),
            "-af", "loudnorm=I=-16:LRA=8:TP=-1.8,aresample=48000,asetpts=N/SR/TB", "-ar", "48000", "-ac", "2",
            "-c:a", "aac", "-b:a", "224k", "-metadata:s:a:0", "language=hin",
            "-movflags", "+faststart", str(target)]


def assemble(p, directory):
    from v4 import authorized
    require(directory == authorized(p), "Wrong project")
    captions, duration = verify_inputs(p, directory)
    target = directory / "review.mp4"
    require(not target.exists() and not (directory / branding.COVER).exists(),
            "Review file exists. Preserve the previous revision.")
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp)
        branding.cover(directory / "cover.jpg", stage)
        for name in INPUTS[:2]:
            (stage / name).symlink_to((directory / name).resolve())
        sub = "Hindi.srt" if long_cut(p) else "words.ass"
        (stage / sub).write_text(captions, encoding="utf-8")
        encode = documentary_args if long_cut(p) else encode_args
        run(encode("review.mp4", marks=branding.cut_marks(read(directory / "edit.json"))), stage)
        report = check_output(stage / "review.mp4", duration)
        require(branding.timing(stage / "review.mp4") == branding.timing(directory / "picture.mp4"),
                "Frame count or frame rate changed")
        report.update(branding.fingerprints(stage))
        report["edit_sha256"] = filehash(directory / "edit.json")
        target.hardlink_to(stage / "review.mp4")
        try:
            (directory / branding.COVER).hardlink_to(stage / branding.COVER)
        except OSError:
            target.unlink()
            raise
        (stage / sub).replace(directory / sub)
        write(directory / "technical.json", report)
    return report


def inspect(p, directory):
    from v4 import authorized
    require(directory == authorized(p), "Wrong project")
    subs, duration = verify_inputs(p, directory)
    if long_cut(p):
        require((directory / "Hindi.srt").read_text(encoding="utf-8") == subs,
                "Changed Hindi subtitles")
    report = check_output(directory / "review.mp4", duration)
    report["edit_sha256"] = filehash(directory / "edit.json")
    expected = read(directory / "technical.json")
    # Preserve inspection of previously delivered cuts without changing their files.
    if "logo_sha256" in expected or (directory / branding.COVER).exists():
        branding.check_cover(directory / branding.COVER)
        report.update(branding.fingerprints(directory))
    require(report == expected, "Changed review cut, cover, logo or edit")
    return report
