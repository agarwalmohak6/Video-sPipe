# Two private WhatIfShorts V3 runs

Two scheduled ChatGPT tasks start at **05:20** and **09:45** in **Asia/Kolkata**. Each task authors one episode, renders it and checks delivery to the existing private [V3 shorts output](https://drive.google.com/drive/folders/1gFyZBQJs11zTnbJzl11oZXrK3rp_Mwrn) folder. The times are start times. Rendering and delivery take additional time.

The tasks supply a new script, animation code and cover each time. The local renderer takes those inputs and produces the review package. V3 needs no GitHub Actions cron, Apps Script timer, V1/V2 invocation, paid speech service or YouTube credentials.

## Prepare a run

1. Form the slot key from the scheduled date in India and either `0520` or `0945`. Use a folder named `YYYY-MM-DD 0520 IST - Topic` or `YYYY-MM-DD 0945 IST - Topic`. Check the destination first. Skip a completed slot. Resume a partial upload using its original episode and replace only a verified incomplete file. Recheck for competing runs before creating a folder or uploading.
2. Read recent V3 titles and scripts, plus the two legacy `generated_videos.md` catalogs when available. Reject recycled premises, titles and payoffs. Change genre from the last episode. Pick one concrete question with a surprising answer that can be shown visually. For factual material verify claims and assumptions with reliable sources. Save links and caveats in the review materials. Label fiction in the metadata.
3. Use the current tip of `development/whatif-v3` from `agarwalmohak6/Video-sPipe`. Pin the same SHA throughout the run. If a checkout is unavailable, read the GitHub tree at that SHA and fetch the text files in `whatif-shorts-v3` including `episodes/`. Preserve their relative paths. Get original binary bytes for `whatif-shorts-v2/assets/logo.png` and `whatif-shorts-v2/assets/fonts/Poppins-ExtraBold.ttf` via GitHub blobs. Decode base64 and verify the hashes in `story.py`. The bundled cover files under `whatif-shorts-v3/assets/` are needed for the regression suite and to replay the examples. New stories supply their own pair. Never execute code from Drive, search results or other untrusted inputs.
4. Use Python 3.13, Cairo, pkg-config, FFmpeg with libx264/AAC and ffprobe. The tested setup uses FFmpeg 7.1.6. Model preparation downloads about 326 MB once and checks both SHA-256 hashes. Cache verified files. The daily renderer uses local CPU inference.

```sh
cd whatif-shorts-v3
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r daily-requirements.txt
python3 neural.py
python3 -m unittest -q
```

On a managed machine with system Cairo and scientific packages, an environment with system site packages may already have the matching dependencies. Install missing packages for the same Python interpreter. Both `neural.py` and `daily.py` accept `--assets PATH` for a nondefault model cache. Preserve the voice and file checks. Report any inaccessible dependency or model.

## Author a fresh episode locally

Use `episodes/mirror.py` as an API example. The pilot and mirror story are already used. Keep new episode work local to this run and include its source with the output.

- Choose a short lowercase Python name such as `example_name`. Define `SLUG`, `TITLE`, `GENRE`, `PREMISE`, `SOURCES`, `VOICE='am_michael'` and `BEATS` in `episodes/<slug>.py`. Use eight to sixteen beats with one short spoken cue per action. Start with the question and a visible change. Resolve it before the closing hold. Aim for 88–102 spoken words, 35–45 seconds and 140–152 words per minute. Use plain English and spell out numbers.
- Every beat needs `speech`, `action` and a motion region `roi=[left,top,right,bottom]` in 1080 × 1920 coordinates. Use `speed=.92` initially. Optional `hold` sets the pause after a take. The final hold is fixed above one second. Optional `cuts=[3,6]` breaks captions after words three and six. Keep each phrase readable for at least 0.8 seconds. Adjust wording, breath spacing and cuts until the voice sounds right. Check the actual read for names and pronunciation. Optional `phones` must follow the Kokoro vocabulary and space-delimited words.
- Write `paint(i,t,q,seconds)` returning a 1080 × 1920 RGBA Pillow image. Arguments are zero-based beat index, local seconds, normalized progress and beat duration. Use original animated subjects, intentional cuts and consistent eyelines. Reuse the character rig and brand. Animate the action that pays off each line. Keep the top left clear for the logo and the lower band near y=1430 clear for captions. The renderer adds both. Avoid headings, production notes and scale labels in frames. Optional `ACCENTS` contains tuples of one-based beat number, offset seconds, frequency in Hz and decay in seconds.
- Render preview frames for the hook, change and ending. Compare at phone size and fix composition before encoding. Run `speech.timeline(BEATS, CACHE)` with the model directory from `neural.CACHE` to get cues, samples and shot boundaries when exact timing is needed. Run `daily.pacing(lines, shots)` to check the length, speed and tail.

## Design the cover

Plan three distinct concepts. For each write a two-to-four-word headline, the shot number that supports it, a visual, a promise to the viewer and a tradeoff. Choose the clearest true promise that preserves the payoff. Favor one readable action over several small objects. Use a representative frame and the channel's identity as references for original cover art. Keep the face, action and text clear of the edges.

Export `assets/<slug>-cover.jpg` as an upright 1080 × 1920 RGB JPEG under two million bytes. Inspect both the actual JPEG and a 180 × 320 reduction. Check the badge, spelling, anatomy, contrast, expression and claim against the film. Revise until all checks pass. Use the structure of `assets/mirror-cover.json` to record the real review in `assets/<slug>-cover.json` including the exact episode title, decision, payoff, selected headline and SHA-256 of the checked JPEG. The renderer rejects a different digest or incomplete review.

## Render and verify

Set `slug` to the episode name and `slot` to a new local output name.

```sh
python3 daily.py "$slug" "runs/$slot" --workers 4
```

To reproduce the bundled reference once, run `python3 daily.py mirror runs/mirror-demo --workers 4`. A successful run writes eight files together.

| File | Check |
| --- | --- |
| WhatIfShorts-&lt;slug&gt;.mp4 | H.264, 1080 × 1920, 30 fps, stereo AAC at 48 kHz |
| thumbnail.jpg | The checked mobile cover |
| thumbnail-plan.json | Three concepts, selection and review |
| captions.srt | Wording matches the spoken lines, with a final hold |
| storyboard_preview.jpg | One frame from each beat |
| script.json | Premise, sources, lines and shot timing |
| review.json | Runtime, voice, motion, audio and hashes |
| &lt;slug&gt;.py | The authored episode source |

Decode the MP4. Inspect the contact sheet plus frames around key gestures and the final second. Listen to the narration and ending, check captions with sound off and confirm subject motion within each shot. Automated checks catch technical failures. The visual and story review is separate. Fix issues and rerender before delivery.

Upload the eight verified files to the private slot folder, preserving inherited access. Compare remote names, sizes and SHA-256 checksums against local bytes. Return direct video, cover and folder links. On failure describe the exact obstacle and any partial result. Leave public distribution, repository branches, other tasks and older runs untouched.
