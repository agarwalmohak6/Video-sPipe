# Video-sPipe / WhatIfShorts Production Roadmap

This roadmap upgrades the existing V2 pipeline incrementally. It is not a promise of views or virality; success is measured by reliable production and improving audience response over multiple uploads.

## Guardrails
- Keep production work on a feature branch until reviewed and tested.
- Never upload or publish a video automatically.
- Treat 40-50 seconds as the default creative target, not a substitute for a complete story.
- Do not invent scientific mechanisms, statistics, sources, or certainty.
- Prefer the existing Kaggle keyframe farm and custom renderer over a rewrite.
- Track model/service use, asset provenance, failures, and generated outputs.
- No paid API or subscription without explicit approval.

## Phase 0 — Retention and script safety (in progress)
- [x] Replace the 75-90 second prompt with a 40-50 second story target.
- [x] Require 9-11 scenes and 95-115 spoken words.
- [x] Reject failed script generation rather than silently substituting an unrelated topic.
- [x] Add pre-render script acceptance checks.
- [x] Add an automated post-render QA report and block failed exports before episode history / GitHub bundle publishing.
- [x] Add Python compile and QA-helper CI checks.
- [ ] Run the complete pipeline in the user's Kaggle environment and inspect the actual rendered output.
- [ ] Review a batch of at least three outputs before merging.

## Phase 1 — Creative quality
- [ ] Hook variants: generate three opening lines and score clarity, curiosity, relevance, and visual immediacy.
- [ ] Remove channel intro / non-story opening time; the first frame must depict the premise.
- [ ] Scene-to-scene visual progression: detect repeated prompt/asset similarity and require a story-specific change.
- [ ] Character consistency: compare hero reference and hero scenes; flag identity drift.
- [ ] Thumbnail QA: mobile-size legibility, face/subject clearance, contrast, and headline length.
- [ ] Script review: source-backed claims, uncertainty labels, no unsupported numerical claims.
- [ ] Keep the recurring hero as a brand device, not the subject of every shot.

## Phase 2 — Audio and edit quality
- [ ] Validate speech pace and pauses using actual TTS duration, not word count alone.
- [ ] Improve word-level caption timing and flag low-coverage alignment.
- [ ] Check narration intelligibility, clipping, silence, and music-to-voice balance.
- [ ] Add scene-aware sound design and avoid repetitive SFX.
- [ ] Review transitions for readability; do not add motion effects that obscure the story.

## Phase 3 — Reliability and observability
- [ ] Persist per-stage job state and resume from the last successful checkpoint.
- [ ] Use unique work directories per job to prevent output collisions.
- [ ] Add bounded retries, timeouts, and actionable error summaries for external services.
- [ ] Record model IDs, prompts, asset paths, licensing/provenance, runtime, and resource use.
- [ ] Keep credentials out of logs, artifacts, and Git.
- [ ] Retain QA reports and failed-stage diagnostics with each episode.

## Phase 4 — Audience intelligence
- [ ] Build a topic library with categories, novelty, visual potential, and prior channel performance.
- [ ] Connect YouTube Analytics with read-only OAuth scopes first.
- [ ] Track views, engaged views, average view duration, viewed-vs-swiped where available, likes, comments, and subscribers gained.
- [ ] Compare cohorts over similar time windows; avoid declaring winners from tiny samples.
- [ ] Recommend future topics and hook styles from evidence, with human review.

## Phase 5 — Release readiness
- [ ] Three consecutive full pipeline runs pass CI and runtime QA.
- [ ] At least three rendered videos reviewed for visual/story/audio quality.
- [ ] No unrelated-topic fallback, missing media, or invalid exports.
- [ ] Human preview and explicit approval before every upload.
- [ ] Upload default remains Unlisted; Public requires a separate explicit choice.
- [ ] Rollback instructions and operator documentation are complete.

## Current automated export gate
The V2 runner now calls `cells/qa_short.py` after assembly and before copying the MP4 into the episode output/history. It checks required files, 9-11 scenes, 95-115 narration words, audio timing metadata, word timestamps, MP4 streams, 1080x1920, approximately 30 FPS, 35-60 second duration, audio/video duration agreement, and vertical PNG thumbnail dimensions. Preferred 40-50 second duration and codec preferences are warnings. Critical failures stop the run.

## Important limitation
Static validation cannot judge whether a hook is genuinely compelling, whether a visual is semantically correct, or whether the video retains viewers. Those require rendered-video review and channel analytics.
