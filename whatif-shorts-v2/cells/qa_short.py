#!/usr/bin/env python3
"""Pre-upload quality gate for WhatIfShorts V2 exports.

Uses only the Python standard library plus the ffprobe executable already
required by the video pipeline. Writes qa_report.json beside the MP4.
"""
import argparse
import json
import os
import struct
import subprocess
import sys


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def png_dimensions(path):
    with open(path, "rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError("thumbnail is not a valid PNG")
    return struct.unpack(">II", header[16:24])


def script_creative_checks(script):
    """Return lightweight, deterministic creative-structure checks (not a virality score)."""
    scenes = script.get("scenes") or []
    narration = [
        " ".join(str(scene.get("narration", "")).lower().split())
        for scene in scenes if isinstance(scene, dict)
    ]
    visuals = [
        str(scene.get("visual_prompt", "")).strip()
        for scene in scenes if isinstance(scene, dict)
    ]
    nonempty_narration = [line for line in narration if line]
    duplicates = len(nonempty_narration) - len(set(nonempty_narration))
    hook_words = len(narration[0].split()) if narration else 0
    return {
        "visual_prompt_coverage": sum(bool(v) for v in visuals),
        "scene_count": len(scenes),
        "duplicate_narration_lines": duplicates,
        "hook_word_count": hook_words,
        "title_present": bool(str(script.get("title", "")).strip()),
        "description_present": bool(str(script.get("description", "")).strip()),
        "thumbnail_headline_present": bool(script.get("thumb_headline")),
    }


def probe_video(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_streams", "-show_format",
            "-of", "json", path,
        ],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-1200:] or "ffprobe failed")
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--script", required=True)
    parser.add_argument("--audio-meta", required=True)
    parser.add_argument("--thumbnail", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()

    checks, warnings = [], []

    def check(name, passed, detail, critical=True):
        item = {"name": name, "passed": bool(passed), "detail": str(detail), "critical": critical}
        checks.append(item)
        if not passed and critical:
            return False
        if not passed:
            warnings.append(item)
        return True

    for path in (args.video, args.script, args.audio_meta, args.thumbnail):
        if not os.path.isfile(path) or os.path.getsize(path) <= 0:
            check("required_file:" + os.path.basename(path), False, "Missing or empty file")
    if any(not x["passed"] and x["critical"] for x in checks):
        report = {"status": "FAIL", "checks": checks, "warnings": warnings}
        with open(args.report, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(json.dumps(report, indent=2))
        return 2

    script = load_json(args.script)
    meta = load_json(args.audio_meta)
    scenes = script.get("scenes") or []
    narration = [str(s.get("narration", "")).strip() for s in scenes if isinstance(s, dict)]
    word_count = sum(len(line.split()) for line in narration)
    check("scene_count", 9 <= len(scenes) <= 11, f"{len(scenes)} scenes; target 9-11")
    check("spoken_word_count", 95 <= word_count <= 115, f"{word_count} words; target 95-115")

    creative = script_creative_checks(script)
    check("visual_prompt_coverage", creative["visual_prompt_coverage"] == creative["scene_count"],
          f"{creative['visual_prompt_coverage']}/{creative['scene_count']} scenes have visual prompts")
    check("title_present", creative["title_present"], "Script title is required")
    check("description_present", creative["description_present"], "Video description is required", critical=False)
    check("thumbnail_headline_present", creative["thumbnail_headline_present"],
          "Thumbnail headline metadata is required", critical=False)
    check("hook_length", 3 <= creative["hook_word_count"] <= 14,
          f"{creative['hook_word_count']} words in opening scene; target 3-14", critical=False)
    check("duplicate_narration", creative["duplicate_narration_lines"] == 0,
          f"{creative['duplicate_narration_lines']} exact repeated narration lines", critical=False)

    durations = meta.get("scene_durations") or []
    audio_duration = sum(float(x) for x in durations)
    check("scene_audio_durations", len(durations) == len(scenes) and audio_duration > 0,
          f"{len(durations)} scene durations for {len(scenes)} scenes; {audio_duration:.2f}s")

    words = meta.get("words") or []
    timed_words = [
        w for w in words
        if isinstance(w, dict) and isinstance(w.get("start"), (int, float))
        and isinstance(w.get("end"), (int, float)) and w["end"] >= w["start"]
    ]
    check("word_timing_data", len(timed_words) >= max(1, int(word_count * 0.70)),
          f"{len(timed_words)} valid timed words for {word_count} spoken words")

    try:
        info = probe_video(args.video)
        streams = info.get("streams", [])
        video_streams = [s for s in streams if s.get("codec_type") == "video"]
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        check("video_stream", bool(video_streams), "Video stream present")
        check("audio_stream", bool(audio_streams), "Audio stream present")
        if video_streams:
            video = video_streams[0]
            width, height = int(video.get("width", 0)), int(video.get("height", 0))
            check("vertical_resolution", width == 1080 and height == 1920,
                  f"{width}x{height}; target 1080x1920")
            fps_raw = str(video.get("avg_frame_rate", "0/1"))
            try:
                num, den = fps_raw.split("/")
                fps = float(num) / max(1.0, float(den))
            except Exception:
                fps = 0.0
            check("frame_rate", 29.0 <= fps <= 31.0, f"{fps:.3f} fps; target 30")
            check("video_codec", video.get("codec_name") == "h264",
                  f"{video.get('codec_name')}; target h264", critical=False)
        fmt = info.get("format", {})
        duration = float(fmt.get("duration", 0) or 0)
        check("shorts_duration", 35.0 <= duration <= 60.0,
              f"{duration:.2f}s; allowed production range 35-60s")
        check("preferred_duration", 40.0 <= duration <= 50.0,
              f"{duration:.2f}s; preferred 40-50s", critical=False)
        check("audio_video_duration_match", abs(duration - audio_duration) <= 1.25,
              f"video {duration:.2f}s vs scene audio {audio_duration:.2f}s")
        if audio_streams:
            check("audio_codec", audio_streams[0].get("codec_name") in ("aac", "mp3"),
                  f"{audio_streams[0].get('codec_name')}; AAC/MP3 expected", critical=False)
    except Exception as exc:
        check("ffprobe_validation", False, str(exc))

    try:
        tw, th = png_dimensions(args.thumbnail)
        check("thumbnail_dimensions", tw >= 720 and th >= 1280 and th / max(1, tw) > 1.5,
              f"{tw}x{th}; vertical thumbnail expected")
    except Exception as exc:
        check("thumbnail_png", False, str(exc))

    failed = [x for x in checks if not x["passed"] and x["critical"]]
    report = {
        "status": "FAIL" if failed else "PASS_WITH_WARNINGS" if warnings else "PASS",
        "video": os.path.abspath(args.video),
        "title": script.get("title", ""),
        "topic": script.get("topic", ""),
        "scene_count": len(scenes),
        "spoken_words": word_count,
        "checks": checks,
        "warnings": warnings,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2))
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
