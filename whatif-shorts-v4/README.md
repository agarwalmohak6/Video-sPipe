# WhatIfShorts V4

[Six proposals with evidence](V4-Shorts-Research.pdf) · [Reference analysis](REFERENCES.md) · [Claim register](pitches.json)

V4 makes short Hindi documentaries about things a viewer can see, predict and understand. Each proposal starts with one question and identifies the image that will answer it. New briefs use the Guddu documentary profile. The shorter classic profile remains available for previous approvals.

**Private review only.** The public list contains six research proposals. Keep current episode history with the private projects. Research and planning may proceed. Wait for the owner to explicitly approve a specific story before writing that episode, auditioning voices, drawing a cover, animating, or rendering. Approval covers one private review package. It never authorizes publishing, new schedules, spending, another episode or changes to another pipeline.

## Choose a story

With Python 3.11 or newer in this directory, run the following read-only commands.

```sh
python3 -m unittest -q
python3 v4.py check
python3 v4.py list
python3 v4.py pitch pamban
```

1. Look at recent V4 deliveries and the V1, V2 and V3 catalogs. Check the underlying question and answer even if the title has changed. The list excludes exact repeats in V4 history and favors a change of genre and format. Review similar ideas by hand. Skip a weak idea even if it ranks first.
2. Research candidates beyond the initial list. Look for an everyday object hiding a surprising mechanism, a documented incident with a clue, or a map that changes how the viewer understands a journey. Reject ideas that need an exaggerated title, stock filler or manufactured urgency.
3. Open the original sources. Each claim lists its supporting source keys. Each source lists type, organization, link and a passage to check. Seek a primary record or study and a second organization for the central answer. Identify shared evidence, distinguish estimates and observations, and keep uncertain details out of the hook and cover. The code checks the structure of references. A person must verify that each source supports the exact words and images.
4. Present the Hindi question, visual reveal, important qualification and sources to the owner. Ask permission for that one Short. A reference upload or a general request to improve V4 leaves the proposal on hold.
5. Use the reply only in its original context. Following specific permission, record it locally in `private/<id>/approval.json` with fields `id`, `digest` from the pitch, `by` equal to `user`, `decision` equal to `approved`, `scope` equal to `one-private-v4-short`, `date_ist` in YYYY-MM-DD format and `reply` containing the real answer. Keep this record private. The check binds the recorded decision to the proposal revision and format. It cannot authenticate a chat message. A withdrawn decision stops work immediately.
6. Run `python3 v4.py prepare <id>` once. Keep revisions in that project. A changed premise, claim set or delivery profile requires fresh approval. No real authorization or episode files ship with this branch.

## Make an approved documentary

1. Keep a new individual card at `private/<id>/proposal.json` using the same schema as the public list. Do not repeat a public card there. The default profile is `guddu`. Classic cards keep their previous digest if they have a matching receipt. Pitch, get the owner’s approval and prepare the brief as above. Preserve the private project across workspaces to preserve its delivery history.
2. Write `script.txt` in conversational Hindi. Spell out numbers. Start with a concrete puzzle, make a physical change visible, then bring the same action back in the final sentence. Use primary records for the payoff. Keep dates, measurements, evidence limits and pronunciation notes in the private folder.
3. Use a real ElevenLabs Guddu recording. Import the original export as `guddu.mp3`. If the owner separately authorizes credit use, the optional command `python3 guddu.py <id> --use-credits` reads `ELEVENLABS_API_KEY` from the environment and generates one Eleven v4 Hindi take. It transmits the approved script to ElevenLabs, requires credentials and may consume credits. No automatic retry. Check provider history if a pending marker remains. Never commit tokens, owner receipts, scripts or speech. No substitute voice is selected.
4. Play the recording all the way through and note the reading of names, numbers and the last line. Save `voice-review.json` as described below. Lay out the cut around that take. Add room at quiet gaps for changes in camera angle or year. Keep speech at the original speed. Use 170–175 seconds with at most 180 words per minute through the last subtitle. Aim near 158. Reserve 1.15–3.5 seconds of natural ambience after the last phrase.
5. Animate an original scene for each change of idea. Start with an expressive close view and a rapid reveal. Use warm gradients, hatched shadows and independently moving foreground, subject and background. Animate hand contacts, eyes, weight shifts and light changes in the actual rig. For the score, combine a recurring short motif with location-specific foley, a quiet pause before the answer and a resolved final cadence. Test the first twenty seconds at phone size. Compare three truthful covers.
6. Use `illustration.render(painter, times, duration, target)` under a Python main guard on Linux with pycairo and FFmpeg. The caller supplies original, trusted drawing code. A painter receives a 1080 × 1920 Cairo surface, absolute seconds, zero-based shot index, local seconds and progress. Paint the full frame including any short, checked English headline. Supply 35–90 shot start times beginning at zero. Review every scene. Export a silent H.264 YUV420p 60 fps `picture.mp4`, a stereo 48 kHz PCM `sound.wav` and a 1080 × 1920 `cover.jpg` below 2 MB. Leave room under delivery size limits.
7. Use the edit structure below. For this profile set `voice` to `Guddu`, add `take_sha256`, `voice_review_sha256` and a chronological `shots` list containing `start` and `action`. The five beats group these shots. Caption text must reproduce the script exactly after whitespace normalization. Record short headlines under labels. Headlines are authored on the canvas. The finisher writes separate `Hindi.srt` subtitles, overlays the channel badge and masters the mix at a target of −16 LUFS.
8. Run `python3 v4.py assemble <id>` and `python3 v4.py inspect <id>`. Check the export visually and by ear. Verify the private upload and use the delivery fields below for `record`. This profile records completion under private/ only. Keep the project and any approved archive private.

### Channel logo and thumbnail

**Default for new V4 films** — Work the original logo into suitable objects in several shots, such as the side and roof of a moving truck. Match perspective, occlusion and light. Leave real signage, historical detail and evidence intact. Keep the subject, faces, action, explanatory paths and subtitles clear. Check at phone size through the whole move.

During assembly a second, translucent 194 px logo switches between interior positions on cuts. It stays still within a shot and never flashes, slides or bounces. The default uses the shot list, or beat boundaries on classic edits. For deliberate placement use `"watermarks": [[0, 2, 640, 478], [3, 5, 156, 1052]]` in edit.json. Each row specifies first shot, exclusive stop shot (zero-based), left and top in 1080 × 1920 pixels. Reserve gaps for shots with prominent in-scene branding. Inspect every transition for obstructions and avoid stacking marks over the same object. Branding makes casual cropping harder but cannot prevent copying. Keep old exports unchanged.


Both profiles include the original WhatIfShorts badge from `assets/logo.png`. Leave the corner badge and secondary overlay to the finisher. Supply a clean cover. Keep the upper left of each shot free from x 48 to 298 and y 84 to 148. On the 1080 × 1920 cover, leave a band beneath the headline for the full 440 × 112 badge at x 325, y 260. Adjust the artwork if the badge covers a subject or text. Check at phone size.

`assemble` exports **review.mp4** and **review-cover.jpg**. Upload these two files for private review. Keep the original `cover.jpg` and its input hash in place. The finisher checks timing and the branded JPEG size, then saves the movie, logo and branded cover hashes in `technical.json`. Use the uploaded **review-cover.jpg** checksum for `remote_cover_sha256`. Unbranded historical reports remain inspectable with their original cover.

For an existing unbranded private preview or finished movie only, use a fresh output prefix in an existing directory.

```sh
bash brand.sh private/example/preview.mp4 private/example/cover.jpg private/example/branded-preview
```

This writes a new MP4 and JPEG and verifies the compressed audio, frame count and rate. Add `--master path/to/picture.mp4` for a synchronized, higher quality source. The standalone command never uploads, records a delivery or replaces the normal approval and assembly checks. Do not run it on already branded output.

### Voice receipt

Use the generated `generation.json` as a starting point for API takes. For imports set source to `import`. Include `digest` from the prepared brief, `provider` set to ElevenLabs, `voice` set to Guddu, `voice_id` from guddu.VOICE_ID, `model` from guddu.MODEL, actual `settings` or documented limits, `take_sha256` of the MP3, `script_sha256` computed by guddu.text_hash, and `sound_sha256` of the reviewed mix. After listening set `listened` to true and include `pronunciation_notes`. File hashes bind the reviewed assets to assembly. They cannot prove who originally made an imported recording.

## Classic projects

- Develop a continuous scene with a physical action, then choose the few angles that reveal new information. A new shot should locate the viewer, expose a cause, supply evidence or resolve the opening. See [the production guide](REFERENCES.md).
- Use original geometry, lighting, camera motion and sound. Blender can import `motion.py` for bounded transforms on existing objects. For geographic scenes, use verified longitude and latitude pairs and a rights-cleared Web Mercator map with matching bounds. The projection keeps aspect ratio. `follow` traces supplied waypoints by screen distance. Check every crossing and avoid treating interpolation as a recorded track or real elapsed time.
- Prepare a clean 1080 × 1920 picture master at 30 or 60 fps. Use a free, licensed Hindi voice with measured pauses. Align captions and motion to the accepted takes. Aim for 50–75 seconds when the explanation fits. The accepted range is 40–95 seconds and up to 145 words per minute, including pauses. Cut secondary claims before accelerating speech.
- Select a cover after comparing three genuinely different concepts at phone size. Pick one real puzzle with a readable silhouette, consistent geography and no fabricated danger. Keep text optional and short. Keep one meaningful action in the centre crop. Confirm the answer appears in the film.

### Local Hindi voice option

The optional [Kokoro Hindi voices](https://huggingface.co/hexgrad/Kokoro-82M/blob/3fda545a30d6c89332f90f7c4a79ad40b70c891c/VOICES.md) need the [Kokoro Python package](https://github.com/hexgrad/kokoro), NumPy, espeak-ng and access to the model weights or a populated local cache. Use an isolated environment. Consult the model card and confirm terms first. This setup has no speaking samples and assumes no winner.

After permission, place `narration.json` beside the brief. Include the digest and a list named `takes`. Each item contains a short spoken `text` in Devanagari and its `claims` keys. Use the first two takes to check ordinary phrasing, a place name and a number written out. Run `python3 voice.py <id> audition`. Compare all four voices at equal listening volume. Listen for Hindi stress, natural breathing and clarity on phone speakers. Reject all four if none are acceptable. Never fall back to robotic speech, a paid service or imitation of a reference creator.

For the selected option record `voice-review.json` with `digest`, `voice`, `speed` (default 0.94), `listened` true and `pronunciation_notes`. Run `python3 voice.py <id> <voice>`. Listen through every take before mixing. Keep foley under the narration, remove music under a key clue when helpful, and leave the last spoken sentence intact. An original or otherwise cleared human recording may also serve as the voice track.

### Shared edit fields and classic finishing

Use FFmpeg with libass, libx264 and AAC, ffprobe, and Noto Sans Devanagari Bold. Place `picture.mp4`, a full-length PCM `sound.wav`, and a 1080 × 1920 JPEG `cover.jpg` under two million bytes in the approved project. Place `edit.json` alongside them with these fields.

| Field | Required content |
| --- | --- |
| digest, voice, rights | Proposal digest, narrator and provenance of all assets |
| hashes | Each of the three exact filenames mapped to its SHA-256 |
| beats | Five sections in brief order, each with stage, start in seconds, visual, claims, optional labels and captions |
| captions within each beat | Phrase objects with absolute start and end seconds, text and optional zero-based emphasis index. Match the spoken take. |
| cover | headline (may be empty), claims and frame_reason |
| review | Set source_match, voice_clear, clean_frames, phone_cover and complete_ending true only after checking the actual inputs |

For classic projects run `python3 v4.py assemble <id>` and then `python3 v4.py inspect <id>`. These commands check inputs, burn captions, master sound, check encoding, A/V length, peaks and loudness, then verify the review and edit hashes. A successful check does not certify the story or the artwork. Watch the entire export once muted and once with sound. Inspect the opening frame, Hindi shaping and line width, any map boundaries, every cut, the thumbnail and the final two seconds at phone size. Confirm the actual ending by ear. Archive any failed cut before revising.

For approved work only, use one private subfolder per story in the owner's V4 shorts output. Include the film, cover, captions, sources, caveats and review. Keep approvals and personal details out of the delivery. Verify access and remote SHA-256 values for the film and cover. Record them as `remote_sha256` and `remote_cover_sha256` in `delivery.json` with `shared` false, `watched` true and `date_ist`. Run `python3 v4.py record <id>` and preserve the delivery history. Only the classic profile updates `history.json`. No command posts or uploads anything.

### Refresh the research handout

`python3 shortlist.py V4-Shorts-Research.pdf` uses PyMuPDF 1.26 and the fonts listed in the script. Set V4_FONTS to the TrueType font root if needed. Review text layout and every link before replacing the private reading copy. The six cards are an editorial starting point. Add new researched questions as the channel evolves.

## Illustration and sound tools

Install pycairo, SciPy, NumPy and Barlow Condensed Bold for drawing and mixing. Call `cel.camera(surface)` once per frame to work in 540 × 960 logical units. Use `cel.sky`, `cel.sun`, `cel.hatch`, `cel.tr` and `cel.title` for the warm palette, textured shading, foreground transforms and short headlines. Supply each story's own subjects and motion. The shot list is the ordered set of start seconds plus a matching action description for each cut.

For a 48 kHz mono float take, `soundstage.pace(samples, {source_second: extra_pause}, duration)` returns a full-length dry track and a time conversion function for subtitles and action. Check every edit against the spoken phrase. Call `soundstage.mix(path, dry, score, effects)` with stereo music and effects, then listen before signing off on sound. The tools require a reviewed script, illustrated scenes and an authored mix. There is no unattended publishing or automatic purchase.
