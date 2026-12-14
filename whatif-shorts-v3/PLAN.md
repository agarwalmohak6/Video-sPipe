# WhatIfShorts V3 development plan

**Decision pending** · Review the ten-second Moon sample for motion, identity and pacing. Replace the scratch narration before considering an episode for release. All V3 work stays on `development/whatif-v3` until a separate rollout decision.

## 1 · Prove the animation

The first build uses a deterministic CPU renderer. It calculates a lit sphere from a procedural lunar relief map, draws an articulated orange-hoodie observer, animates water and a boat against a fixed tide staff, and follows the boat into a bird’s-eye view. The channel logo and Poppins font come from the existing repository. This approach needs no GPU or paid generation service. A Kaggle GPU comparison remains open for scenes that need a different renderer.

| Time | What the viewer should notice | What to check on a phone |
| --- | --- | --- |
| 0–2.30 s | The observer looks up, blinks and points as the Moon doubles in width. | The hand leads the eye, the expression reads and the caption stays below the face. |
| 2.30–3.87 s | The measuring line spans a rotating Moon. | The diameter, density and fixed initial distance are clear. |
| 3.87–5.83 s | Eight Moon icons form a mass comparison. | Viewers read this as equivalent mass, not eight new satellites. |
| 5.83–7.47 s | A trawler rises past a fixed gauge in an illustrative time lapse. | The boat follows the surface. No numerical water level is implied. |
| 7.47–10 s | An overhead view shows the coastline narrowing around the same boat. | The question about local tides gets a visible answer. |

Compare both reference styles in review. Look for the first example’s legible change of scale and the second example’s readable character reaction. Use original staging, narration, motion and sound throughout. Reject any cut where a moving caption, zoom or background supplies all the action. The preview is a custom scene, so one successful render does not establish that a daily generator can produce the same quality.

## 2 · Approve the look and sound

1. Review the sample with sound and once muted. Confirm the black-haired observer, orange hoodie, original watermark placement and how quickly the question reads.
2. Use original recorded narration or verify commercial terms for a natural voice. Align each word to the new audio. Listen for the difference between “wide” and “white” and for the stress on “eight.” Check the mix on a phone speaker.
3. Confirm asset rights, claim sources, consistency and scientific caveats. Record approval against the exact MP4 hash. Any change to the cut, narration or script requires another review.

## 3 · Build one 35–45 second Moon pilot

| Target time | Story and action |
| --- | --- |
| 0–5 s | Start at the harbor. The observer sees the Moon grow. Ask what happens to the boat. |
| 5–13 s | Keep the initial center-to-center distance and mean density fixed. Double each dimension of a transparent scale model, then show why volume and mass rise by eight. |
| 13–22 s | Move out to an Earth–Moon diagram. Show the difference in lunar pull across Earth with a labeled, exaggerated diagram. Keep the Sun’s role distinct. |
| 22–34 s | Return to the gauge. Compare an exposed coast with a funnel-shaped bay. Use qualitative motion and explain the influence of basin shape and depth. |
| 34–41 s | Match the opening shot. The observer checks the boat and the high-water mark. Close on the distinction between eight times the lunar contribution and a local tide forecast. |

Write three hooks, keep the clearest, and validate each narration line against a claim record before rendering. Use a scene list with action, continuity, camera, sound cue, evidence and failure reason. Preserve the first frame as a hook. Produce three original thumbnail concepts and honest title options. Render the entire episode using the approved approach, then review the complete export including pronunciation, subtitles, scientific assumptions and any disclosure requirements.

## 4 · Turn the pilot into a repeatable workflow

- Start with three different subjects, including one outside astronomy. Each needs a distinct visual demonstration. Keep a shot-specific renderer interface and reject unsupported actions.
- Rank 20–50 candidate topics using novelty, audience fit, evidence quality, visual potential and recent coverage. Store reasons, sources and rejected claims in JSON or SQLite. Prevent repeats and unsupported precise claims.
- Use a unique run directory and a single active job. Cache approved steps by input hash. Record run cost, elapsed time and failure reasons. Test restart after interruption and fail visibly if an asset, audio cue or render is missing. Never switch to V2 automatically.
- Before rollout, require ten consecutive full test episodes without code fixes, zero unresolved critical defects and a human review of every episode. Measure cost and throughput before aiming for one or two drafts per day.

## 5 · Roll out only with separate approval

Keep daily jobs, credentials and `main` untouched during the trial. Review the code changes and the finished pilot separately. An owner decides whether to merge, enable a schedule, upload or publish. The preview tool has no uploader. Preserve V2 for an explicit rollback. If V3 fails, stop and retain the evidence.

After approved releases, compare initial retention, viewed versus swiped away, completion, replay behavior and subscriber conversion with the channel’s own baseline. Change one creative variable at a time. Revisit [YouTube’s channel monetization policies](https://support.google.com/youtube/answer/1311392?hl=en) for originality, repeated formats and reused content. No automated score guarantees eligibility.

