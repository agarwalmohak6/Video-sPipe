"""Offline pilot QA. No network, credentials or publishing side effects."""
import argparse
import json
import re
import subprocess
from pathlib import Path

def inspect_script(data):
    scenes = data.get("scenes", [])
    lines = [str(s.get("narration", "")).strip() for s in scenes]
    words = sum(len(re.findall(r"\b[\w'-]+\b", line)) for line in lines)
    errors = []
    if not 9 <= len(scenes) <= 11:
        errors.append("Expected 9-11 scenes for pilot")
    if not 85 <= words <= 105:
        errors.append("Expected 85-105 spoken words")
    if any(not line for line in lines):
        errors.append("Empty narration")
    if any(not str(s.get("visual_prompt", "")).strip() for s in scenes):
        errors.append("Missing visual prompt")
    if len(set(line.casefold() for line in lines)) != len(lines):
        errors.append("Repeated narration")
    return {"scenes": len(scenes), "words": words, "errors": errors}

def inspect_video(path):
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                   "-show_format", "-of", "json", str(path)])
    data = json.loads(raw)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
    duration = float(data["format"]["duration"])
    errors = []
    if (v.get("width"), v.get("height")) != (1080, 1920):
        errors.append("Expected 1080x1920")
    if not a:
        errors.append("Missing audio stream")
    if not 30 <= duration <= 50:
        errors.append("Pilot duration outside 30-50 seconds")
    return {"duration": duration, "errors": errors}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("script", type=Path)
    p.add_argument("--video", type=Path)
    args = p.parse_args()
    report = {"script": inspect_script(json.loads(args.script.read_text()))}
    if args.video:
        report["video"] = inspect_video(args.video)
    print(json.dumps(report, indent=2))
    return int(any(r["errors"] for r in report.values()))

if __name__ == "__main__":
    raise SystemExit(main())
