# WhatIfShorts V4

[Six proposals with evidence](V4-Shorts-Research.pdf) · [Reference analysis](REFERENCES.md) · [Claim register](pitches.json)

V4 makes short Hindi documentaries about things a viewer can see, predict and understand. Each proposal starts with one question and identifies the image that will answer it. The first recommendation is the Pamban bridge. A ship needs room while the track overhead rises. The second movement, inside the towers, explains the first.

**Current state** — six proposals awaiting individual permission. Research and planning may proceed. Wait for the owner to explicitly approve a specific story before writing that episode, auditioning voices, drawing a cover, animating, or rendering. Approval covers one private review package. It never authorizes publishing, new schedules, spending, another episode or changes to another pipeline.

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

## Make an approved story

- Develop a continuous scene with a physical action, then choose the few angles that reveal new information. A new shot should locate the viewer, expose a cause, supply evidence or resolve the opening. See [the production guide](REFERENCES.md).
- Use original geometry, lighting, camera motion and sound. Blender can import `motion.py` for bounded transforms on existing objects. For geographic scenes, use verified longitude and latitude pairs and a rights-cleared Web Mercator map with matching bounds. The projection keeps aspect ratio. `follow` traces supplied waypoints by screen distance. Check every crossing and avoid treating interpolation as a recorded track or real elapsed time.
- Prepare a clean 1080 × 1920 picture master at 30 or 60 fps. Use a free, licensed Hindi voice with measured pauses. Align captions and motion to the accepted takes. Aim for 50–75 seconds when the explanation fits. The accepted range is 40–95 seconds and up to 145 words per minute, including pauses. Cut secondary claims before accelerating speech.
- Select a cover after comparing three genuinely different concepts at phone size. Pick one real puzzle with a readable silhouette, consistent geography and no fabricated danger. Keep text optional and short. Keep one meaningful action in the centre crop. Confirm the answer appears in the film.

### Local Hindi voice option

The optional [Kokoro Hindi voices](https://huggingface.co/hexgrad/Kokoro-82M/blob/3fda545a30d6c89332f90f7c4a79ad40b70c891c/VOICES.md) need the [Kokoro Python package](https://github.com/hexgrad/kokoro), NumPy, espeak-ng and access to the model weights or a populated local cache. Use an isolated environment. Consult the model card and confirm terms first. This setup has no speaking samples and assumes no winner.

After permission, place `narration.json` beside the brief. Include the digest and a list named `takes`. Each item contains a short spoken `text` in Devanagari and its `claims` keys. Use the first two takes to check ordinary phrasing, a place name and a number written out. Run `python3 voice.py <id> audition`. Compare all four voices at equal listening volume. Listen for Hindi stress, natural breathing and clarity on phone speakers. Reject all four if none are acceptable. Never fall back to robotic speech, a paid service or imitation of a reference creator.

For the selected option record `voice-review.json` with `digest`, `voice`, `speed` (default 0.94), `listened` true and `pronunciation_notes`. Run `python3 voice.py <id> <voice>`. Listen through every take before mixing. Keep foley under the narration, remove music under a key clue when helpful, and leave the last spoken sentence intact. An original or otherwise cleared human recording may also serve as the voice track.

### Assemble and check the private cut

Use FFmpeg with libass, libx264 and AAC, ffprobe, and Noto Sans Devanagari Bold. Place `picture.mp4`, a full-length PCM `sound.wav`, and a 1080 × 1920 JPEG `cover.jpg` under two million bytes in the approved project. Place `edit.json` alongside them with these fields.

| Field | Required content |
| --- | --- |
| digest, voice, rights | Proposal digest, narrator and provenance of all assets |
| hashes | Each of the three exact filenames mapped to its SHA-256 |
| beats | Five sections in brief order, each with stage, start in seconds, visual, claims, optional labels and captions |
| captions within each beat | Phrase objects with absolute start and end seconds, text and optional zero-based emphasis index. Match the spoken take. |
| cover | headline (may be empty), claims and frame_reason |
| review | Set source_match, voice_clear, clean_frames, phone_cover and complete_ending true only after checking the actual inputs |

Run `python3 v4.py assemble <id>` and then `python3 v4.py inspect <id>`. These commands check inputs, burn captions, master sound, check encoding, A/V length, peaks and loudness, then verify the review and edit hashes. A successful check does not certify the story or the artwork. Watch the entire export once muted and once with sound. Inspect the opening frame, Hindi shaping and line width, any map boundaries, every cut, the thumbnail and the final two seconds at phone size. Confirm the actual ending by ear. Archive any failed cut before revising.

For approved work only, use one private subfolder per story in the owner's V4 shorts output. Include the film, cover, captions, sources, caveats and review. Keep approvals and personal details out of the delivery. Verify access and remote SHA-256 values for the film and cover. Record them as `remote_sha256` and `remote_cover_sha256` in `delivery.json` with `shared` false, `watched` true and `date_ist`. Run `python3 v4.py record <id>` and commit the updated `history.json` on the V4 branch. No command posts or uploads anything.

### Refresh the research handout

`python3 shortlist.py V4-Shorts-Research.pdf` uses PyMuPDF 1.26 and the fonts listed in the script. Set V4_FONTS to the TrueType font root if needed. Review text layout and every link before replacing the private reading copy. The six cards are an editorial starting point. Add new researched questions as the channel evolves.
