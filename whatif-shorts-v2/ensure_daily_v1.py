"""Guaranteed zero-cost 1x/day scheduler runner for legacy WhatIfShorts V1.

Keeps `whatif-shorts/` code untouched while capping V1 strictly to 1 short/day,
syncing finished bundles to Google Drive (`Video'sPipeOutput/<date>/`), and avoiding overlaps with V2.
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

V2_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(V2_DIR)
V1_DIR = os.path.join(REPO_ROOT, "whatif-shorts")
HISTORY_PATH = os.path.join(V1_DIR, "data", "history.json")
CATALOG_MD = os.path.join(V1_DIR, "generated_videos.md")
RUN_DAILY = os.path.join(V1_DIR, "run_daily.py")
DAILY_RUNS_DIR = os.path.join(REPO_ROOT, "daily_runs")
LOCK_PATH = "/tmp/whatifshorts_v1_ensure.lock"
V2_LOCK_PATH = "/tmp/whatifshorts_v2_ensure.lock"
IST = ZoneInfo("Asia/Kolkata")


def wait_for_network(host="api.kaggle.com", timeout_s=90):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with socket.create_connection((host, 443), timeout=5):
                return True
        except OSError:
            time.sleep(3)
    return False


def count_today_v1(date_str):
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


def v2_is_busy():
    if not os.path.exists(V2_LOCK_PATH):
        return False
    try:
        with open(V2_LOCK_PATH, "r+") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(f, fcntl.LOCK_UN)
                return False
            except BlockingIOError:
                return True
    except Exception:
        return False


def sync_v1_bundle_to_gdrive(date_str):
    if not shutil.which("rclone"):
        return
    day_dir = os.path.join(DAILY_RUNS_DIR, date_str)
    if not os.path.isdir(day_dir):
        return
    try:
        rem = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True, check=True)
        remotes = [line.strip().rstrip(":") for line in rem.stdout.splitlines() if line.strip()]
        if not remotes:
            return
        remote = "gdrive" if "gdrive" in remotes else remotes[0]
        dst = f"{remote}:Video'sPipeOutput/{date_str}"
        subprocess.run(["rclone", "copy", day_dir, dst, "--transfers=2"], check=True)
        print(f"V1 Google Drive synced -> {dst}/", flush=True)
    except Exception as e:
        print(f"V1 Google Drive sync skipped: {e}", flush=True)


def main():
    if os.path.isfile(os.path.join(REPO_ROOT, "cloud_runner", "WHATIF_V1_V2_PAUSED")):
        print("WhatIfShorts V1/V2 paused")
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    now_ist = datetime.datetime.now(IST)
    date_str = now_ist.strftime("%Y-%m-%d")

    with open(LOCK_PATH, "w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Another V1 run is already active; skipping.")
            return

        done = count_today_v1(date_str)
        if not args.force and done >= 1:
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] V1 daily quota met ({done}/1 for {date_str}).")
            return

        if v2_is_busy():
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Deferring V1 while V2 run is active.")
            return

        if not wait_for_network("api.kaggle.com", timeout_s=90):
            print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Network unavailable after wake; will retry next cycle.")
            sys.exit(1)

        env = dict(os.environ)
        env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:{env.get('PATH', '')}"
        env["WHATIF_REQUIRE_AI_FRAMES"] = "1"
        env.setdefault("WHATIF_KAGGLE_WAIT_MINS", "240")

        print(f"[{now_ist:%Y-%m-%d %H:%M IST}] Running V1 daily short (1/1 for {date_str})...", flush=True)
        res = subprocess.run([
            sys.executable, RUN_DAILY,
            "--require-gpu", "--kaggle-only", "--bundle-only",
        ], cwd=V1_DIR, env=env)
        if res.returncode != 0:
            sys.exit(res.returncode)

        sync_v1_bundle_to_gdrive(date_str)


if __name__ == "__main__":
    main()
