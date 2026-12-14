"""Technical checks for this particular pilot. No function grants publishing approval."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
from fractions import Fraction
import numpy as np
from story import COUNT, FPS, H, W, LINES, SHOTS, verify_assets

SCALE = 6


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def preflight(lines=None, *, count=COUNT, shots=SHOTS):
    verify_assets()
    lines = LINES if lines is None else lines
    last_end = 0
    for line in lines:
        require(last_end <= line.start, 'Overlapping lines')
        require(len(line.ends) == len(line.text.split()), 'Missing word timestamp')
        require(all(a < b for a, b in zip((0,)+line.ends, line.ends)), 'Bad word order')
        require(0 <= line.split < len(line.ends), 'Invalid caption group')
        last_end = line.start+line.ends[-1]
    require(last_end <= count / FPS, 'Narration exceeds runtime')
    require([n for a, b, *_ in shots for n in range(a, b)] == list(range(count)), 'Bad shot coverage')


def streams(metadata, count=COUNT):
    video, audio = [[s for s in metadata['streams'] if s['codec_type'] == kind]
                    for kind in ['video', 'audio']]
    require(len(video)==len(audio)==1, 'Expected exactly one video and one audio track')
    v, a = video[0], audio[0]
    require((v['width'], v['height'], v['pix_fmt'], v['codec_name']) == (W, H, 'yuv420p', 'h264'),
            'Unexpected dimensions or video encoding')
    require(a['codec_name']=='aac' and int(a['sample_rate'])==48000 and a['channels']==2,
            'Unexpected audio encoding')
    require(Fraction(v['avg_frame_rate'])==FPS and Fraction(v['r_frame_rate'])==FPS,
            'Unexpected frame rate')
    require(int(v['nb_frames'])==count, 'Wrong frame count')
    for s in [v, a]:
        require(abs(float(s['duration'])-count / FPS)<.001, 'Wrong stream duration')
        require(abs(float(s['start_time']))<.001, 'Audio/video offset')
    return {'duration_s':float(v['duration']), 'frames':int(v['nb_frames']), 'fps':FPS,
            'width':v['width'], 'height':v['height'], 'audio_s':float(a['duration'])}


def motion(frames, count=COUNT, shots=SHOTS):
    """Compare luma inside each action area. A heuristic, not a subject classifier."""
    require(frames.shape==(count, H//SCALE, W//SCALE), 'Wrong decoded shape')
    require(np.all(frames.mean(axis=(1, 2))>7), 'Black frame')
    require(np.all(frames.std(axis=(1, 2))>5), 'Flat frame')
    result=[]
    for start, end, action, roi in shots:
        x1, y1, x2, y2 = (n//SCALE for n in roi)
        region = frames[start:end, y1:y2, x1:x2].astype('int16')
        # A sliding 0.5 s window flags locally frozen action even with changing titles.
        deltas = np.abs(region[5:]-region[:-5]).mean(axis=(1, 2))
        windows = np.convolve(deltas, np.ones(10)/10, mode='valid')
        require(np.min(windows)>.55, f'Insufficient motion near frame {start+int(windows.argmin())}')
        result.append({'frames':[start, end-1], 'review':action, 'region':roi,
                       'min_window_luma_change':round(float(np.min(windows)), 3)})
    return result


def measure_audio(audio, lines=LINES, count=COUNT):
    require(len(audio)>=48000*count / FPS, 'Short decoded audio')
    peak = float(np.max(np.abs(audio)))
    require(.04 < peak < .995, 'Missing or clipped audio')
    for line in lines:
        seg = audio[round(48000*line.start):round(48000*(line.start+line.ends[-1]))]
        require(float(np.std(seg))>.065, 'Low audio energy during a line')
    return round(peak, 4)


def inspect(path, lines=LINES, *, count=COUNT, shots=SHOTS):
    preflight(lines, count=count, shots=shots)
    info = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', path]))
    result = streams(info, count)
    cmd = ['ffmpeg', '-v', 'error', '-xerror', '-i', path]
    data = subprocess.check_output(cmd + ['-an', '-vf', f'scale={W//SCALE}:{H//SCALE}:flags=area',
                                          '-fps_mode', 'passthrough', '-pix_fmt', 'gray', '-f', 'rawvideo', '-'])
    frames = np.frombuffer(data, np.uint8).reshape(-1, H//SCALE, W//SCALE)
    result['motion'] = motion(frames, count, shots)
    pcm = subprocess.check_output(cmd+['-vn', '-f', 'f32le', '-'])
    result['sample_peak'] = measure_audio(np.frombuffer(pcm, dtype='<f4').reshape(-1, 2), lines, count)
    loud = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', 'ebur128=peak=true',
                           '-vn', '-f', 'null', '-'], check=True, capture_output=True, text=True).stderr
    summary = loud.rsplit('Summary:', 1)[-1]
    result['lufs_i'] = float(re.search(r'I:\s+([-0-9.]+) LUFS', summary)[1])
    result['true_peak_dbtp'] = float(re.search(r'Peak:\s+([-0-9.]+) dBFS', summary)[1])
    require(-18<=result['lufs_i']<=-12 and result['true_peak_dbtp'] <= -1, 'Mix outside review limits')
    result['sha256'] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    result['state'] = 'PREVIEW_ONLY'
    result['publishable'] = False
    result['pending'] = ['commercial rights and final narration', 'science and continuity',
                         'caption and audio sync', 'originality and channel owner sign-off']
    return result


if __name__ == '__main__':
    import sys
    print(json.dumps(inspect(Path(sys.argv[1])), indent=2))

