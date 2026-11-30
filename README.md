# Video'sPipe

Automated **₹0-cost** viral "What If" & science explainer Shorts pipeline (`1080×1920`, 30fps minimal 2D vector cartoon style) with Kaggle notebook sync and twice-daily local automation.

## Structure
- [whatif-shorts/](whatif-shorts/) — Core 5-cell explainer engine (`cells/`), Kaggle notebook builder (`build_notebook.py`), daily topic-tracking factory (`run_daily.py`), and macOS LaunchAgent installer (`install_daily_schedule.sh`).
- [kaggle_sync/](kaggle_sync/) — Synced notebook (`videos.ipynb`) and metadata (`kernel-metadata.json`) pushed to Kaggle (`mohakagarwal15/videos`).
- [notebook_raw/](notebook_raw/) — Original Kaggle baseline backup.

See [whatif-shorts/README.md](whatif-shorts/README.md) for quickstart and daily run commands.
