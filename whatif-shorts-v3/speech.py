"""Generate timed narration for original V3 scripts with the pilot's Kokoro voice."""
from dataclasses import replace
from functools import lru_cache
import math
import numpy as np

from episode import Cue
from neural import FILES, VOCAB, master_take, verify
from review import require
from story import FPS, font

# Extra American English phones used beyond the pilot's short text.
SYMBOLS = {**VOCAB, ';':1, ':':2, '!':5, '—':9, '…':10, 'Y':41, 'ɒ':71,
           'ʤ':82, 'ʒ':147, 'ʔ':148, 'ː':158, 'ɡ':92, 'a':43, 'e':47, 'o':57,
           'r':60, 'ɫ':54, 'ɨ':101, 'ʰ':162, 'ɣ':139, 'ç':78, 'Q':33}


def network(directory):
    import onnx
    import onnxruntime as ort
    for name, (_, digest) in FILES.items():
        verify(directory/name, digest)
    graph = onnx.load(str(directory/'kokoro.onnx'))
    # Expose the model's predicted duration for each token alongside the waveform.
    graph.graph.output.append(onnx.helper.make_tensor_value_info(
        '/encoder/Clip_output_0', onnx.TensorProto.FLOAT, [1, None]))
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    engine = ort.InferenceSession(graph.SerializeToString(), sess_options=opts,
                                  providers=['CPUExecutionProvider'])
    styles = np.fromfile(directory/'am_michael.bin', dtype='<f4').reshape(-1,1,256)
    return engine, styles


@lru_cache(maxsize=1)
def english():
    import espeakng_loader as loader
    from phonemizer.backend.espeak.wrapper import EspeakWrapper
    from phonemizer.backend import EspeakBackend
    EspeakWrapper.set_library(loader.get_library_path())
    EspeakWrapper.set_data_path(loader.get_data_path())
    return EspeakBackend('en-us', preserve_punctuation=True, with_stress=True)


def phones(text):
    phon = english().phonemize([text.lower()], strip=True)[0]
    # Restore common word joins before extracting word times.
    if len(phon.split()) != len(text.split()):
        phon = ' '.join(english().phonemize(text.lower().split(), strip=True))
    for src, dst in [('aɪ','I'),('aʊ','W'),('eɪ','A'),('oʊ','O'),('ɔɪ','Y'),('tʃ','ʧ'),
                     ('dʒ','ʤ'),('ɹ̩','ɚ'),('ː',''),('̩',''),('̯','')]:
        phon = phon.replace(src,dst)
    return phon


def caption_groups(words, ends):
    """Choose measured phrases. Prefer natural breaks and avoid orphans."""
    n = len(words)
    dp = {0:(0., ())}
    for b in range(1,n+1):
        for a in range(max(0,b-6), b):
            if a not in dp:
                continue
            span = ends[b-1]-(ends[a-1] if a else 0.)
            phrase = ' '.join(words[a:b])
            if span < .80 or font(52).getlength(phrase)>865:
                continue
            cost = dp[a][0] + (span-1.31)**2 + (2 if b-a == 1 else 0)
            cost += .55*sum(w.endswith(('.', '?', '!')) for w in words[a:b-1])
            cost += .38 if words[b-1].lower() in ('a','an','the','of','to','your','our') else 0
            if cost < dp.get(b,(float('inf'),))[0]:
                dp[b] = (cost, dp[a][1]+(b,))
    require(n in dp, f'Reword for readable captions: {" ".join(words)}')
    return dp[n][1][:-1]


def take(engine, styles, beat):
    text = beat['speech']
    ph = beat.get('phones') or phones(text)
    speed = beat.get('speed', .92)
    require(.84 <= speed <= .98 and len(ph.split()) == len(text.split()), f'Check pacing and phones for {text}')
    require(0 < len(ph) <= 510 and set(ph) <= SYMBOLS.keys(), f'Check pronunciation for {text} — {set(ph)-SYMBOLS.keys()}')
    inputs = {'input_ids': np.array([[0, *(SYMBOLS[c] for c in ph), 0]], dtype=np.int64),
              'style': styles[len(ph)-1], 'speed': np.array([speed],dtype=np.float32)}
    raw, dur = [x.ravel() for x in engine.run(None, inputs)]
    require(len(dur)==len(ph)+2 and abs(dur.sum()*600-len(raw)) < 1, 'Voice timestamp count changed')
    idx = np.flatnonzero(np.abs(raw)>.004)
    require(idx.size and np.isfinite(raw).all() and np.std(raw)>.004, 'Check neural take')
    a,b = max(0,int(idx[0])-950),min(len(raw),int(idx[-1])+1640)
    ends = [round(float(t)/40-a/24000-.028,3) for c,t in zip('^'+ph+'$', np.cumsum(dur)) if c==' ']
    ends.append(round((b-a)/24000-.032,3))
    cuts = tuple(beat['cuts']) if 'cuts' in beat else caption_groups(text.split(),ends)
    require(list(cuts)==sorted(set(cuts)) and all(0<i<len(ends) for i in cuts), 'Bad caption boundaries')
    line = Cue(0., text, tuple(ends), cuts=cuts, phones=ph, speed=speed, crop=(a,b))
    for start,stop,words,_ in line.cues():
        require(stop-start >= .80 and font(52).getlength(' '.join(words))<=865, f'Retime {words}')
    return line, master_take(raw[a:b])


def timeline(beats, directory):
    engine,styles = network(directory)
    lines,takes,shots = [],[],[]
    frame = 0
    for i,beat in enumerate(beats):
        line,samples = take(engine, styles, beat)
        start = frame/FPS + (.08 if i==0 else .14)
        hold = 1.02 if i==len(beats)-1 else beat.get('hold',.31)
        require(.18 <= hold <= 1.3, 'Check shot hold')
        stop = math.ceil((start + len(samples)/48000 + hold)*FPS)
        shots.append((frame,stop,beat['action'],tuple(beat['roi'])))
        lines.append(replace(line,start=start))
        takes.append(samples)
        frame=stop
    return tuple(lines), takes, tuple(shots)
