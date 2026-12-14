"""Offline scratch narration and original score. No samples or network requests."""
from dataclasses import replace
import hashlib
import json
import math
import subprocess
import wave
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
from story import LINES, COUNT, FPS

SR = 48000
N = SR * COUNT // FPS


def envelope(t, attack=.01, release=.04):
    return np.clip(t/attack, 0, 1) * np.clip((t[-1]-t)/release, 0, 1)


def clock(seconds):
    return np.arange(round(SR*seconds))/SR


def voice_line(index, lines=LINES):
    line = lines[index]
    # Only the fixed, repository-owned script goes through the filter parser.
    spec = f"flite=text='{line.text.lower().replace('-', ' ')}':voice=awb"
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', spec,
                                    '-ac', '1', '-ar', '16000', '-f', 's16le', '-'])
    samples = np.frombuffer(raw, dtype='<i2').astype(float) / 32768
    active = np.flatnonzero(abs(samples) > 120/32768)
    if not len(active):
        raise ValueError('Missing scratch voice')
    samples = samples[max(0, active[0]-260):active[-1]+620]
    if abs(len(samples)/16000-line.ends[-1]) > .14:
        raise ValueError('Voice timing changed. Realign the captions before rendering.')
    samples = resample_poly(samples, 3, 1)
    # A gentle rising inflection for questions, with fixed utterance endpoints.
    t = clock(len(samples)/SR)
    curve = np.ones(len(t))
    if line.text.endswith('?'):
        curve += .142*np.clip((t-t[-1]+.44)/.36, 0, 1)
    if 'eight times the mass' in line.text:
        curve -= .063*np.exp(-((t-.58)/.18)**2)
    pos = np.cumsum(curve)
    samples = np.interp(pos*(len(pos)-1)/pos[-1], np.arange(len(t)), samples)
    samples = sosfilt(butter(2, 94, 'highpass', fs=SR, output='sos'), samples)
    samples += .29*sosfilt(butter(2, 1950, 'highpass', fs=SR, output='sos'), samples)
    samples *= envelope(t, .005, .015)
    samples = np.tanh(.26*samples/np.std(samples))
    return .162*samples/np.std(samples)


def narration(directory, script=LINES, duration_s=N/SR):
    """Read aligned, local takes for this exact storyboard. Never call a remote service."""
    if directory is None:
        return script, [voice_line(i, script) for i in range(len(script))], {
            'voice': 'FFmpeg Flite cmu_us_awb (scratch only)'}
    timing = (directory/'words.json').read_bytes()
    records = json.loads(timing)
    if not isinstance(records, list) or len(records) != len(script):
        raise ValueError('Need one word timing record per line')
    hashes = {'words.json':hashlib.sha256(timing).hexdigest()}
    lines, takes = [], []
    for i, (record, line) in enumerate(zip(records, script), 1):
        name = f'{i:02d}.wav'
        path = directory/name
        if record['text'] != line.text:
            raise ValueError(f'{name} script differs from the approved timing template')
        ends = tuple(float(v) for v in record['ends'])
        if (len(ends) != len(line.ends) or any(not math.isfinite(v) for v in ends)
                or any(a >= b for a, b in zip((0,)+ends, ends))):
            raise ValueError(f'{name} needs increasing word end times')
        if any(abs(a-b) > .16 for a, b in zip(ends, line.ends)):
            raise ValueError(f'{name} misses a visual cue. Retime the storyboard.')
        with wave.open(str(path), 'rb') as take:
            if (take.getframerate(), take.getnchannels(), take.getsampwidth()) != (SR, 1, 2):
                raise ValueError(f'{name} must be 48 kHz mono PCM16')
            samples = np.frombuffer(take.readframes(take.getnframes()), dtype='<i2')/32768.
        duration = len(samples)/SR
        limit = script[i].start if i < len(script) else duration_s
        if (not 0 <= duration-ends[-1] <= .075 or line.start+duration>limit
                or np.std(samples)<.004 or np.max(np.abs(samples)) >= .999):
            raise ValueError(f'{name} has a timing, level or clipping fault')
        samples = samples * (.162/np.std(samples))
        takes.append(samples*envelope(clock(duration), .003, .008))
        lines.append(replace(line, ends=ends))
        hashes[name]=hashlib.sha256(path.read_bytes()).hexdigest()
    return tuple(lines), takes, {'voice':'local takes, rights review pending', 'voice_sha256':hashes}


def mix(path, lines, takes, scratch, *, count=COUNT, beats=None, accents=()):
    total = SR * count // FPS
    full = beats is not None or count != COUNT
    rng = np.random.default_rng(358)
    speech, music, fx = [np.zeros(total) for _ in range(3)]

    def add(track, start, samples):
        i = round(SR*start)
        if track is speech and (i+len(samples)>total or np.any(track[i:i+len(samples)])):
            raise ValueError('Voice overlaps another line or the end of the video')
        track[i:i+len(samples)] += samples[:total-i]

    for line, take in zip(lines, takes, strict=True):
        add(speech, line.start-(.016 if scratch else 0), take)
    tau = 2*np.pi
    # Original four-chord pad with a bright plucked high register.
    chords = [(110, 164.81, 220, 261.63), (87.31, 130.81, 174.61, 220),
              (130.81, 196, 261.63, 329.63), (98, 146.83, 196, 246.94),
              (110, 164.81, 220, 329.63), (73.42, 146.83, 174.61, 293.66)]
    if beats is not None:
        # New episodes use their own shot boundaries and last spoken syllable.
        finish = count/FPS
        end_voice = lines[-1].start + lines[-1].ends[-1]
        if not beats or beats[0] != 0 or end_voice > finish-.80:
            raise ValueError("Leave room for the closing chord")
        harmony, hits, washes = [], [], []
        order = (0, 1, 2, 3, 4, 5, 1, 3)
        for i, (a, b) in enumerate(zip(beats, [*beats[1:], finish])):
            for start in np.arange(a, b-.64, 2.45):
                harmony.append((start, order[len(harmony) % len(order)]))
            hits.append(a)
            washes.append((max(0., a-.24), min(1.55, b-a), 810+155*(i%4), .022))
        harmony.append((max(beats[-1], end_voice-1.27), 2))
        t = clock(finish-end_voice)
        add(music, end_voice, .053*np.sin(tau*783.99*t)*np.exp(-4*t)*envelope(t, .02, .18))
        reveal, ticks = beats[len(beats)//2], [beats[i] for i in (1, 2, 3)]
    elif full:
        harmony = [(0, 0), (2.43, 1), (5.23, 2), (6.97, 3), (8.30, 1), (10.67, 2),
                   (12.70, 4), (15.32, 5), (17.13, 3), (19.80, 1), (21.81, 2),
                   (23.57, 5), (26.31, 4), (27.80, 1), (30.30, 2), (33.10, 3),
                   (35.20, 0), (37.48, 1), (39.38, 3), (40.67, 1), (42.04, 2)]
        hits = [0, 2.43, 5.23, 8.30, 11.27, 12.70, 17.13, 21.81, 23.57, 27.80, 30.30, 33.10, 35.20, 40.67]
        washes = [(0, 2.44, 1100, .019), (.55, 1.92, 530, .031), (2.28, 2.6, 1480, .034),
                  (4.87, .75, 950, .039), (10.38, .97, 1960, .035), (12.33, .74, 1400, .034),
                  (16.77, 1.68, 740, .025), (19.87, 1.8, 920, .028), (23.15, 3.31, 1000, .037),
                  (27.44, .84, 1440, .038), (30.13, 2.7, 1000, .034), (32.96, 2.78, 880, .032),
                  (35.05, 2.57, 960, .028), (37.60, 2.94, 735, .031), (40.47, 4.03, 1240, .026)]
        reveal, ticks = 11.09, (8.7, 9.36, 9.99)
        # Resolve on C as the trawler settles. Let the last note decay in full.
        for start, hz in [(40.69, 523.25), (41.94, 659.25), (42.70, 783.99), (43.43, 1046.50)]:
            t = clock(1.05)
            bell = np.sin(tau*hz*t) + .22*np.sin(tau*2.006*hz*t)
            add(music, start, .065*bell*np.exp(-3.6*t)*envelope(t, .014, .16))
    else:
        harmony = [(0, 0), (2.28, 1), (4.27, 2), (5.81, 3), (7.45, 4)]
        hits = [0, 2.29, 4.34, 5.84, 7.46]
        washes = [(0, 2.3, 1100, .019), (.55, 1.86, 530, .044), (1.97, .57, 1550, .047),
                  (3.78, .91, 1930, .044), (5.54, 2.35, 1290, .033), (7.2, 2.8, 900, .027)]
        reveal, ticks = 4.035, (2.89, 3.018, 3.146)
    for start, key in harmony:
        notes = chords[key]
        t = clock(2.75)
        for k, hz in enumerate(notes):
            s = np.sin(tau*hz*t) + .46*np.sin(tau*(hz*1.003)*t+.33)
            add(music, start, .018*s*envelope(t, .22, .68))
            t2 = clock(1.3)
            pluck = np.sin(tau*hz*2*t2) + .31*np.sin(tau*hz*4.01*t2)
            add(music, start+.205*k, .024*pluck*envelope(t2, .008, .1)*np.exp(-4*t2))
    for start in hits:
        t = clock(.94)
        thump = np.sin(tau*(47*t+2.4*(1-np.exp(-t*41))))
        add(fx, start, .192*thump*np.exp(-4.6*t)*envelope(t, .006, .2))
    # Filtered wind, breaking water, the measuring tick and the eight-note reveal.
    for start, dur, hz, amp in washes:
        t = clock(dur)
        wash = sosfilt(butter(2, [125, hz], 'bandpass', fs=SR, output='sos'), rng.normal(size=len(t)))
        add(fx, start, amp*wash/np.std(wash)*np.sin(np.pi*t/dur)**2)
    for i, hz in enumerate([392, 493.88, 587.33, 739.99, 783.99, 987.77, 1174.66, 1567.98]):
        t = clock(.71)
        tone = np.sin(tau*hz*t)*np.exp(-6*t)*envelope(t, .004, .06)
        add(fx, reveal+.057*i, .039*tone)
        if i in (0, 2, 4):
            add(fx, ticks[i//2], .052*tone)
    # Episode cues are (shot number, offset in seconds, Hz, decay in seconds).
    for number, offset, hz, decay in accents:
        start = beats[number-1]+offset
        if not (1 <= number <= len(beats) and beats[number-1] <= start < (beats+[count/FPS])[number]
                and 40 <= hz <= 3000 and .015 <= decay <= .8):
            raise ValueError('Check sound cue timing and pitch')
        t = clock(decay*5)
        strike = np.sin(tau*hz*t)+.37*np.sin(tau*hz*2.64*t)+.21*np.sin(tau*hz*4.39*t)
        add(fx, start, .132*strike*envelope(t,.002,.02)*np.exp(-t/decay))
    # Duck the bed beneath dialogue. Keep some space for encoding overshoot.
    gain = np.ones(total)
    time = np.arange(total)/SR
    for line in lines:
        gain -= .43*np.clip((time-line.start+.08)/.08, 0, 1)*np.clip((line.start+line.ends[-1]+.075-time)/.075, 0, 1)
    bed = music*gain + (fx*(.18+.66*gain) if full else fx)
    stereo = np.stack([speech+bed, speech+.85*bed+.15*np.roll(bed, 510)], axis=1)
    stereo = .85*np.tanh(stereo*1.2)*envelope(time, .006, .52 if full else .16)[:, None]
    with wave.open(str(path), 'wb') as out:
        out.setparams((2, 2, SR, 0, 'NONE', 'NONE'))
        out.writeframes((stereo*32767).astype('<i2').tobytes())

