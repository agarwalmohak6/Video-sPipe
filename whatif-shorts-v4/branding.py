"""Shared WhatIfShorts overlays for approved edits and previously finished cuts."""
import argparse
from pathlib import Path
import tempfile

from v4 import require

LOGO = Path(__file__).resolve().parent / "assets" / "logo.png"
COVER = "review-cover.jpg"


def video_args(classic=False):
    """Use input 2 for the logo. Inputs 0 and 1 are picture and audio."""
    background = "[0:v]ass=words.ass[captioned];" if classic else ""
    base = "[captioned]" if classic else "[0:v]"
    graph = (background + "[2:v]scale=250:-1:flags=lanczos,format=rgba[mark];"
             + base + "[mark]overlay=48:84:eof_action=repeat:format=yuv420[v]")
    return ["-i", str(LOGO), "-filter_complex_threads", "2", "-filter_complex", graph,
            "-map", "[v]", "-map", "1:a:0", "-map_metadata", "-1", "-c:v", "libx264",
            "-preset", "veryfast", "-threads", "7", "-pix_fmt", "yuv420p", "-crf", "19",
            "-maxrate", "5100k", "-bufsize", "9M", "-video_track_timescale", "60000"]


def cover(source, stage):
    from finishing import probe, picture, run
    require(LOGO.is_file(), "Missing V4 assets/logo.png")
    picture(probe(source), "cover")
    run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(source.resolve()),
         "-i", str(LOGO), "-filter_complex",
         "[0:v]format=rgb24[bg];[bg][1:v]overlay=325:260:format=rgb,format=yuvj444p[v]",
         "-map", "[v]", "-frames:v", "1", "-q:v", "2", "-update", "1", COVER], stage)
    check_cover(stage / COVER)


def check_cover(path):
    from finishing import picture, probe
    picture(probe(path), "cover")
    require(path.stat().st_size < 2_000_000, "Reduce branded JPEG size")


def fingerprints(directory):
    from finishing import filehash
    return {"logo_sha256": filehash(LOGO), "cover_sha256": filehash(directory / COVER)}


def timing(path):
    from finishing import probe, picture
    info = probe(path)
    picture(info, "input")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    return video["avg_frame_rate"], int(video["nb_frames"])


def audio_hash(path):
    from finishing import run
    return run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path.resolve()),
                "-map", "0:a:0", "-c:a", "copy", "-f", "hash", "-"], path.parent)


def existing(film, artwork, prefix, master=None):
    """Local branding only. Retain the original audio and protect existing files."""
    from finishing import run
    movie, jpg = (Path(str(prefix) + suffix) for suffix in (".mp4", ".jpg"))
    require(not movie.exists() and not jpg.exists(), "Choose a fresh prefix")
    source = master or film
    frames = timing(film)
    require(timing(source) == frames, "Timing mismatch")
    with tempfile.TemporaryDirectory(dir=movie.parent) as tmp:
        stage = Path(tmp)
        cover(artwork, stage)
        run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(source.resolve()),
             "-i", str(film.resolve()), *video_args(), "-c:a", "copy",
             "-movflags", "+faststart", "film.mp4"], stage)
        rendered = stage / "film.mp4"
        require(timing(rendered) == frames and audio_hash(rendered) == audio_hash(film),
                "Check output timing or audio")
        movie.hardlink_to(rendered)
        try:
            jpg.hardlink_to(stage / COVER)
        except OSError:
            movie.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Brand a finished, unbranded private cut.")
    for field in ("film", "artwork", "prefix"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--master", type=Path, help="Optional synchronized picture master")
    args = parser.parse_args()
    try:
        existing(args.film, args.artwork, args.prefix, args.master)
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
