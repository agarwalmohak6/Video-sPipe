"""Prepare the pinned narrator once. Synthesize the authored pilot offline."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile
import urllib.request

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

from sound import SR, clock, envelope

CACHE = Path.home()/'.cache'/'whatif-shorts-v3'/'kokoro-v1'
REVISION = '1939ad2a8e416c0acfeecc08a694d14ef25f2231'
SOURCE = 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX'
FILES = {
    'kokoro.onnx': ('onnx/model.onnx', '8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb'),
    'am_michael.bin': ('voices/am_michael.bin', '1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1'),
}
# Only symbols used by this episode, from hexgrad/Kokoro-82M config.json.
VOCAB = {
    ',': 3, '.': 4, '?': 6, ' ': 16, 'A': 24, 'I': 25, 'O': 31, 'W': 39,
    'b': 44, 'd': 46, 'f': 48, 'h': 50, 'i': 51, 'j': 52, 'k': 53, 'l': 54,
    'm': 55, 'n': 56, 'p': 58, 's': 61, 't': 62, 'u': 63, 'v': 64, 'w': 65,
    'z': 68, 'ɑ': 69, 'ɐ': 70, 'æ': 72, 'ɔ': 76, 'ð': 81, 'ə': 83, 'ɚ': 85,
    'ɛ': 86, 'ɜ': 87, 'ɡ': 92, 'ɪ': 102, 'ŋ': 112, 'θ': 119, 'ɹ': 123, 'ɾ': 125,
    'ʃ': 131, 'ʧ': 133, 'ʊ': 135, 'ʌ': 138, 'ˈ': 156, 'ˌ': 157, 'ᵻ': 177,
}


def verify(path, expected):
    if not path.is_file():
        raise FileNotFoundError(f'Prepare the neural voice with python3 neural.py --assets {path.parent}')
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
            raise ValueError(f'Unexpected voice asset {path.name}. Check its source.')


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, (remote, digest) in FILES.items():
        path = directory/name
        if path.exists():
            verify(path, digest)
            continue
        with tempfile.TemporaryDirectory(dir=directory) as stage:
            tmp = Path(stage)/name
            with urllib.request.urlopen(f'{SOURCE}/resolve/{REVISION}/{remote}', timeout=120) as src, tmp.open('wb') as dst:
                shutil.copyfileobj(src, dst)
            verify(tmp, digest)
            tmp.replace(path)


def synthesize(session, styles, cue):
    tokens = [VOCAB[ch] for ch in cue.phones]
    feeds = {'input_ids': np.array([[0, *tokens, 0]], dtype=np.int64),
             'style': styles[len(tokens)-1],
             'speed': np.array([cue.speed], dtype=np.float32)}
    raw = session.run(['waveform'], feeds)[0].ravel()
    a, b = cue.crop
    if not 0 <= a < b <= len(raw) or not np.isfinite(raw).all():
        raise ValueError('Invalid neural take')
    if max(np.max(abs(raw[:a]), initial=0), np.max(abs(raw[b:]), initial=0)) > .018:
        raise ValueError('Speech outside the approved trim. Check the voice and timestamps.')
    if not 0 <= (b-a)/24000-cue.ends[-1] <= .075 or np.std(raw[a:b]) < .004:
        raise ValueError('Silent or mistimed neural take')
    return master_take(raw[a:b])


def master_take(samples):
    take = resample_poly(samples.astype(float), SR//24000, 1)
    take = sosfilt(butter(2, 68, 'highpass', fs=SR, output='sos'), take)
    # Preserve pitch and phrasing. Tame the occasional plosive before mixing.
    take = .86*np.tanh(take*(.166/.86/np.std(take)))
    return take*envelope(clock(len(take)/SR), .004, .012)


def neural_voice(lines, directory=CACHE):
    for name, (_, digest) in FILES.items():
        verify(directory/name, digest)
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    network = ort.InferenceSession(str(directory/'kokoro.onnx'), sess_options=options,
                                   providers=['CPUExecutionProvider'])
    styles = np.fromfile(directory/'am_michael.bin', dtype='<f4').reshape(-1, 1, 256)
    takes = [synthesize(network, styles, cue) for cue in lines]
    return lines, takes, {
        'voice':'Kokoro v1.0 · Michael (am_michael) · synthetic US English',
        'model':'Kokoro-82M v1.0 ONNX', 'voice_source':SOURCE+'/tree/'+REVISION,
        'onnxruntime':ort.__version__, 'voice_native_hz':24000,
        'voice_sha256':{key: digest for key, (_, digest) in FILES.items()},
        'take_sha256':[hashlib.sha256(take.astype('<f4').tobytes()).hexdigest() for take in takes]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, default=CACHE)
    prepare(parser.parse_args().assets)
