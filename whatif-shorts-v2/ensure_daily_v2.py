"""Guaranteed zero-cost 2x/day scheduler runner for WhatIfShorts V2.

Uses local Mac execution + Kaggle 2x T4 keyframe generation (--kaggle-only --require-gpu),
auto-syncs every finished bundle to Google Drive (`Video Pipe V2 shorts/<date>/`),
and enforces an IST catch-up gate so missed sleep slots catch up cleanly without exceeding 2/day.
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(BASE_DIR)
HISTORY_PATH = os.path.join(BASE_DIR, "data", "history.json")
CATALOG_MD = os.path.join(BASE_DIR, "generated_videos.md")
RUN_DAILY = os.path.join(BASE_DIR, "run_daily.py")
CLOUD_NOTIFY = os.path.join(BASE_DIR, "cloud_notify.py")
DAILY_RUNS_DIR = os.path.join(REPO_ROOT, "daily_runs_v2")
DESKTOP_DIR = "/Users/apple/Desktop/Video'sPipeOutput_v2"
SECRETS_ENV = os.path.expanduser("~/.whatif_secrets.env")
LOCK_PATH = "/tmp/whatifshorts_v2_ensure.lock"
IST = ZoneInfo("Asia/Kolkata")


def load_optional_secrets():
    if not os.path.exists(SECRETS_ENV):
        return
    try:
        with open(SECRETS_ENV) as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))
    except Exception:
        pass


def wait_for_network(host="api.kaggle.com", timeout_s=90):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with socket.create_connection((host, 443), timeout=5):
                return True
        except OSError:
            time.sleep(3)
    return False


def count_today_videos(date_str):
    count = 0
    if os.path.exists(HISTORY_PATH):
        try:
            with open(HISTORY_PATH) as f:
                data = json.load(f)
            count = max(count, sum(1 for v in data.get("videos", []) if v.get("date") == date_str))
        except Exception:
            pass
    day_dir = os.path.join(DAILY_RUNS_DIR, date_str)
    pat = re.compile(rf"^{re.escape(date_str)}-Video\d+(?:_|$)", re.IGNORECASE)
    if os.path.isdir(day_dir):
        dir_cnt = sum(1 for n in os.listdir(day_dir) if os.path.isdir(os.path.join(day_dir, n)) and pat.match(n))
        count = max(count, dir_cnt)
    return count


def compute_target(now_ist, morning_cutoff_hour=17):
    return 1 if now_ist.hour < morning_cutoff_hour else 2


def maybe_sync_history_git(date_str):
    try:
        subprocess.run(["git", "add", HISTORY_PATH, CATALOG_MD], cwd=REPO_ROOT, check=True)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT)
        if diff.returncode != 0:
            subprocess.run(["git", "commit", "-m", f"Update V2 history {date_str}"], cwd=REPO_ROOT, check=True)
            push = subprocess.run(["git", "push", "origin", "main"], cwd=REPO_ROOT)
            if push.returncode != 0:
                subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=REPO_ROOT, check=True)
                subprocess.run(["git", "push", "origin", "main"], cwd=REPO_ROOT, check=True)
    except Exception as e:
        print(f"Optional GitHub history sync skipped: {e}")


def maybe_send_email(stage):
    if not (os.environ.get("GMAIL_USER") and os.environ.get("GMAIL_APP_PASSWORD")):
        return
    try:
        subprocess.run([
            sys.executable, CLOUD_NOTIFY, "send-email",
            "--stage", stage,
            "--event", "local_schedule",
            "--history-path", HISTORY_PATH,
            "--daily-runs-dir", DAILY_RUNS_DIR,
            "--output-dir", DESKTOP_DIR,
            "--drive-status", "uploaded",
            "--drive-folder", "Video Pipe V2 shorts",
        ], check=False)
    except Exception:
        pass


def main():
    if os.path.isfile(os.path.join(REPO_ROOT, "cloud_runner", "WHATIF_V1_V2_PAUSED")):
        print("WhatIfShorts V1/V2 paused")
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="Ignore daily count gate and run 1 video now")
    args = ap.parse_args()

    load_optional_secrets()
    now_ist = datetime.datetime.now(IST)
    date_str = now_ist.strftime("%Y-%m-%d")

    with open(LOCK_PATH, "w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Another V2 run is already active; skipping.")
            return

        done = count_today_videos(date_str)
        target = compute_target(now_ist)
        if not args.force and done >= target:
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] V2 quota already met ({done}/{target} for {date_str}).")
            return

        if not wait_for_network("api.kaggle.com", timeout_s=90):
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Network unavailable after wake; will retry next cycle.")
            sys.exit(1)

        env = dict(os.environ)
        env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:{env.get('PATH', '')}"
        env["WHATIF_WORK_DIR"] = "/tmp/video_work_v2"
        env["WHATIF_REQUIRE_AI_FRAMES"] = "1"
        env.setdefault("WHATIF_KAGGLE_WAIT_MINS", "240")

        print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Running V2 video ({done + 1}/{target} target for {date_str})...", flush=True)
        res = subprocess.run([
            sys.executable, RUN_DAILY,
            "--require-gpu", "--kaggle-only", "--bundle-only",
        ], env=env)
        if res.returncode != 0:
            maybe_send_email("failed")
            sys.exit(res.returncode)

        maybe_sync_history_git(date_str)
        maybe_send_email("completed")


if __name__ == "__main__":
    main()
