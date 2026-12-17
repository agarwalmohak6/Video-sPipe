"""Dry mono voice to a paced stereo mix. Requires SciPy and NumPy."""
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt


def pace(samples, pauses, duration, lead=.16, rate=48000):
    """Insert seconds at quiet, editor-selected positions in the source take.

    Return dry speech on the film clock, plus a source-to-film cue mapper.
    No pitch or speed change. Source samples are floats normalized to ±1.
    """
    x = np.asarray(samples, dtype=float)
    if (x.ndim != 1 or not x.size or not np.isfinite(x).all() or rate != 48000 or
            np.max(np.abs(x)) > 1 or np.std(x) < .002 or lead < 0):
        raise ValueError("Supply audible, normalized 48 kHz mono speech")
    out = np.zeros(round(rate * duration))
    offset = round(lead * rate)
    last = 0
    cuts = []
    for at, seconds in sorted(pauses.items()):
        i, n = round(at * rate), round(seconds * rate)
        if not last < i < len(x) or n < 1 or i+offset > len(out):
            raise ValueError("Invalid voice edit")
        if np.max(np.abs(x[max(0, i-120):i+120])) > .035:
            raise ValueError("Move the edit to a quiet gap")
        out[last+offset:i+offset] = x[last:i]
        offset += n
        cuts.append((i, n))
        last = i
    if offset + len(x) > len(out)-round(1.15*rate):
        raise ValueError("Insufficient closing hold")
    out[last+offset:len(x)+offset] = x[last:]

    def time(at):
        return lead + at + sum(n for i,n in cuts if i < round(at*rate))/rate

    return out, time


def mix(path, speech, score, effects, rate=48000):
    """Mastering stays in finishing.py. The caller supplies original stereo stems."""
    if path.exists():
        raise FileExistsError(path)
    if (speech.ndim != 1 or score.shape != (len(speech),2) or effects.shape != score.shape
            or rate != 48000):
        raise ValueError("Align dry narration and stereo music and effects exactly")
    voice = sosfilt(butter(2, 62, btype="highpass", fs=rate, output="sos"), speech)
    voice = .845 * np.tanh(1.28 * voice)
    bed = score + effects
    if np.std(voice) < .002 or np.std(bed) > np.std(voice)*.36:
        raise ValueError("Check narration and lower competing music or effects")
    audio = voice[:, None] + bed
    if not np.isfinite(audio).all() or np.max(np.abs(audio)) >= 1:
        raise ValueError("Invalid mix or peak overload")
    wavfile.write(path, rate, audio.astype("float32"))
