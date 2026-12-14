# WhatIfShorts V3 — experimental, not approved for production

First gate: a 10-second sample from the actual selected animation backend, inspected against both user references. No V2 fallback. No public upload, paid services, or main branch writes.

Pilot: Moon doubles in diameter at constant density and initial separation. Mass increases eightfold; do not imply ocean heights increase eightfold. Use original orange hoodie mascot and existing brand assets only after identity verification.

Required evidence: renderer/model version, commit SHA, asset commercial-use licenses, source claims, actual MP4, shot-level subject motion review, audio/caption review, editorial approval. Automated checks cannot establish monetization eligibility or visual quality.

Stages: GPU feasibility -> actual motion sample -> editorial gate -> full pilot -> multi-topic validation -> rollout approval.

Production remains blocked until all stages pass. No credentials in artifacts. No automatic publication. Preserve V2 unchanged.

## Generate one full pilot

The full pilot uses the Michael neural narrator in [Kokoro v1.0](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX). With Python 3.13, Cairo development headers, pkg-config and FFmpeg available, run these commands from this directory. The setup command downloads about 326 MB once and checks the model and voice hashes. The renderer itself runs offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 neural.py
python3 -m unittest -v
python3 generate.py runs/moon-pilot-003 --workers 4
```

Use a new output path for each render. The 44.5-second pilot contains 12 takes and 14 shots over 1,335 frames. The ending compares the same boat at an open coast and in a funnel bay, then returns to the observer. Both water levels are illustrative. The new read is 113 words at about 152 words per minute. The film keeps timed captions, branding and the numeric comparison. Scale and time-compression notes live in the review materials. The package includes the MP4, thumbnail, storyboard, captions, script, technical review and notes. Review the completed package privately.

The full renderer fails on missing or changed assets. To use a different cache, give the same `--assets /path/to/cache` to both commands. For local recordings, use `generate.py` with `--voice-dir /path/to/takes` and follow the recording format below with `episode.LINES` and files `01.wav` through `12.wav`. The original ten-second scratch preview is a separate command.

The pronunciations, native sample trims and word boundaries in `episode.py` belong to this recording. If you edit the text, update the corresponding phonemes, listen to a new take and realign the caption and shot timings. The model uses 25 ms duration steps. Review joined words and pauses by ear. Run this check on a completed default pilot.

```sh
python3 -c 'from episode import COUNT, LINES, SHOTS; from review import inspect; print(inspect("runs/moon-pilot-003/WhatIfShorts-Moon-Pilot.mp4", LINES, count=COUNT, shots=SHOTS))'
```

## Run the development preview

Read the [development plan and shot review](PLAN.md) before deciding whether to continue to a full pilot.

The first implementation is a hand-directed Moon scene rendered by Python, NumPy, Cairo and Pillow on the CPU. It needs no model weights, credentials or uploader. It reads two verified assets from the adjoining V2 assets directory without running V2. The GPU path has not been benchmarked.

Tested with Python 3.13.5, Cairo 1.18.4 and FFmpeg/ffprobe 7.1.6. Install the Python dependencies in an isolated environment. Building Pycairo may require Cairo development headers and pkg-config. The default scratch mix requires the FFmpeg Flite filter with the AWB voice. Encoding requires libx264 and AAC.

From the repository root, run

```sh
cd whatif-shorts-v3
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest -v
python3 preview.py runs/moon-001 --workers 3
python3 review.py runs/moon-001/WhatIfShorts-Moon-V3.mp4
```

Each run needs a fresh output directory. The renderer checks the script timing and asset hashes, renders the action frame by frame, mixes narration with original music and effects, then decodes the encoded file for technical review. It writes a ten-second MP4 and a private `review.json` record. A failed render exits with an error and does not release a preview from the temporary directory. Use fewer workers on memory-constrained systems.

## Replace the scratch voice

For a private local recording, use `python3 preview.py runs/moon-002 --voice-dir /path/to/takes`. Supply five mono 48 kHz PCM16 WAV files named `01.wav` through `05.wav`, one for each line of `story.LINES`, trimmed to the first word. Place `words.json` alongside them. Generate a timing template with

```sh
python3 -c 'from story import LINES; import json; print(json.dumps([dict(text=l.text, ends=l.ends) for l in LINES], indent=2))'
```

Replace the example ends with measured word end times in seconds from the beginning of each recording. Keep at most 75 ms after the last word. A drift of over 160 ms on any word calls for retiming the picture. Missing recordings, misaligned metadata and mismatched text cause an error. Listen to the actual takes and check their rights. Metadata alone cannot establish what is said. A replacement narration reuses the authored animation and renders new captions and audio.

## What the checks cover

- 300 decoded frames at 30 fps with matching 10.000-second H.264 and AAC tracks, 1080 × 1920, no unexpected stream offset.
- Black or flat frames, action-region motion, missing audio, waveform peaks and integrated loudness. The preview mix target is −18 to −12 LUFS with true peak no higher than −1 dBTP.
- Caption word order, complete scene coverage and source hashes. The report records the Git revision in a clean checkout. Otherwise compare the file hashes with the reviewed revision.
- A movement threshold can miss incorrect action. It cannot diagnose a wrong character, false claim or an unrelated scene. Every result remains `PREVIEW_ONLY` and `publishable: false`. No code path promotes it to production.

## Science and asset record

| Element | Evidence and limits |
| --- | --- |
| Size and mass | For a spherical Moon, mass equals mean density times πD³/6. Doubling D with the same mean density gives 2³ times the mass. See [Mercer University’s density exercise](https://physics.mercer.edu/labs/manuals/manualMECHlab/errorAnalysisDensity/ErrorAnalysis.pdf). The change is hypothetical. |
| Lunar influence | Keep the initial center-to-center distance fixed. At fixed geometry the Moon’s gravitational acceleration and its difference across Earth scale with lunar mass. This does not multiply the Sun’s contribution. See [NOAA’s treatment of tide-generating force](https://tidesandcurrents.noaa.gov/publications/Understanding_Tides_by_Steacy_finalFINAL11_30.pdf) and [NASA on tides](https://science.nasa.gov/moon/tides/). |
| Local water levels | [NOAA’s discussion of coastal geometry](https://oceanservice.noaa.gov/education/tutorial_tides/tides08_othereffects.html) explains why basin shape, depth and other conditions matter. The boat, gauge, animated contours, apparent Moon size and elapsed time are illustrative. No site-specific forecast or orbital evolution is simulated. |
| Character and artwork | Original vector redraw of the black-haired orange-hoodie observer. The relief, harbor, boat, lights, sky, music and effects are generated from this source. Visual identity and final design still need owner sign-off. No reference footage or reference audio is included. |
| Watermark and font | The existing logo and Poppins ExtraBold are pinned in `story.HASHES`. The font names SIL Open Font License 1.1 in its metadata. Confirm rights to the channel mark before distribution. |
| Narration | The full pilot uses synthetic US English, [Kokoro-82M v1.0](https://huggingface.co/hexgrad/Kokoro-82M) and [am_michael](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/tree/1939ad2a8e416c0acfeecc08a694d14ef25f2231/voices). The model card lists Apache 2.0. Verify applicable voice and usage rights before release. Flite AWB is isolated to the historical ten-second sample. |

