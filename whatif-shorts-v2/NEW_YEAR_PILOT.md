# New Year pilot runbook

Goal: improve breakout probability before 2027-01-01; no view guarantee.

## Pilot
- Keep original logo, watermark, mascot, and free-first GPU workflow.
- Compare 35–45 second target with existing longer videos.
- Check topic history before choosing a topic.
- Run the existing V2 runner in an isolated checkout; use --no-push --bundle-only to avoid automatic repository publishing.
- Run `python pilot_qa.py /path/to/script.json --video /path/to/final.mp4`.
- Review actual playback, factual claims, opening frame, caption placement, audio and branding manually. Automated checks do not establish scientific accuracy.
- Do not merge until GPU and fallback rendering have been tested. Do not upload without approval.

## Daily feedback
Record video ID, topic, duration, publication time, engaged views, stayed-to-watch percentage, average view duration, average percentage viewed, shares and subscribers gained at comparable 24h and 72h windows. Missing metrics remain blank.
Use results to choose subsequent topics; do not delete or repost simply because early views are low.
