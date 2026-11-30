# What-If Shorts — Automated 2D Cartoon Explainer Factory

Generates viral, minimal 2D vector cartoon **"What If"** & science explainer Shorts (`1080×1920`, 30fps) styled like `@Knowledge_toon01`, with word-synced animations, pill callouts, progress meters, sound design, and bold captions.

## Outputs & Daily Automation
- **Output folder:** `/Users/apple/Desktop/Video'sPipeOutput/` (`V1.mp4`, `V2.mp4`, `V3.mp4`, ...)
- **History & Titles/Descriptions:** `data/history.json` and `generated_videos.md`
- **Automated Schedule:** `install_daily_schedule.sh` installs a macOS LaunchAgent (`com.mohak.whatifshorts.daily`) running at **09:00 AM** and **06:00 PM** daily (**2 new videos/day**).

## Commands
Generate 1 new video immediately (picks next unused topic & increments `V<N>.mp4`):
```bash
.venv/bin/python run_daily.py
```

Generate 2 new videos immediately:
```bash
.venv/bin/python run_daily.py --count 2
```

## Kaggle Notebook (`mohakagarwal15/videos`)
- Built from `cells/cell1_setup.py`, `cells/cell2_script.py`, `cells/cell3_audio.py`, `cells/cell4_toon_render.py`, `cells/cell5_assemble.py` via `python3 build_notebook.py` → `whatif_shorts_v3.ipynb`.
- Uses your **$10/day ($100/month)** Kaggle AI Models quota via `kaggle benchmarks auth` locally, plus Groq / Gemini / Built-in / local `Qwen2.5-3B-Instruct` fallbacks inside Kaggle.
