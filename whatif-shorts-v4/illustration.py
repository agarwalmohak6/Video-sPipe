"""Render trusted, authored Cairo drawings. No project file is imported dynamically."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

FPS = 60
WIDTH, HEIGHT = 1080, 1920


def validate_cuts(times, duration):
    frames = [round(at * FPS) for at in times] + [round(duration * FPS)]
    if frames[0] != 0 or any(b-a < 24 for a, b in zip(frames, frames[1:])):
        raise ValueError("Check the shot in-points")
    return list(zip(frames, frames[1:]))


def _part(item):
    import cairo
    number, first, stop, parent = item
    path = parent / f"part-{number:03d}.mp4"
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format",
           "bgra", "-video_size", "1080x1920", "-framerate", "60", "-i", "-",
           "-vf", "scale=out_color_matrix=bt709:flags=fast_bilinear,format=yuv420p",
           "-color_trc", "bt709", "-color_primaries", "bt709", "-colorspace", "bt709",
           "-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
           "-crf", "17", "-g", "120", "-video_track_timescale", "60000", str(path)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for n in range(first, stop):
            _paint(surface, n/FPS, number, (n-first)/FPS, (n-first)/(stop-first))
            surface.flush()
            encoder.stdin.write(surface.get_data())
    if encoder.returncode:
        raise RuntimeError("Encoder failed for shot " + str(number))
    print("Rendered", number, stop - first, flush=True)
    return path


def render(painter, times, duration, target, workers=5):
    """Call painter(surface, time, shot_number, local_seconds, progress) for every frame.

    The parent program supplies the function directly. Use under a main guard
    on Linux. Each worker keeps a local cache for layers, patterns and rigs.
    """
    global _paint
    _paint = painter
    target = Path(target).resolve()
    if target.exists() or not 1 <= workers <= 8:
        raise ValueError("Use a fresh target and 1–8 workers")
    ranges = validate_cuts(times, duration)
    with TemporaryDirectory(dir=target.parent) as temp:
        root = Path(temp)
        jobs = [(i, a, b, root) for i, (a, b) in enumerate(ranges)]
        with ProcessPoolExecutor(workers, mp_context=get_context("fork")) as pool:
            parts = list(pool.map(_part, jobs))
        # Explicit durations keep concat from accumulating MP4 millisecond rounding.
        (root/"shots.txt").write_text("".join(
            f"file '{p.name}'\nduration {(b-a)/FPS:.9f}\n"
            for p, (a, b) in zip(parts, ranges)))
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "concat",
                        "-i", "shots.txt", "-c:v", "copy", "-an", "-bsf:v",
                        "setts=pts=round(PTS/1000)*1000:dts=round(DTS/1000)*1000:duration=1000",
                        "-video_track_timescale",
                        "60000", str(target)], cwd=root, check=True)
    return target
