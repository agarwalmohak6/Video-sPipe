"""
Kaggle Cloud Execution Runner for WhatIfShorts V1 & V2.
Runs completely inside Kaggle GPU hardware with zero GitHub Actions runner minutes
and zero Mac dependency — compatible with a private GitHub repository.
"""
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import urllib.request
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO_ROOT = os.path.dirname(SCRIPT_DIR)
if __name__ == "__main__" and os.path.isfile(os.path.join(SCRIPT_DIR, "WHATIF_V1_V2_PAUSED")):
    print("WhatIfShorts V1/V2 paused")
    sys.exit(0)
sys.path.insert(0, SCRIPT_DIR)
import crypto_utils as cu  # noqa: E402

PIPELINE_CONFIG = {
    "v1": {
        "folder": "whatif-shorts",
        "daily_runs_dir": "daily_runs",
        "history_rel": "whatif-shorts/data/history.json",
        "catalog_rel": "whatif-shorts/generated_videos.md",
        "spec_rel": "whatif-shorts/kaggle_dataset/episode_spec.json",
        "drive_folder": "Video'sPipeOutput",
        "label": "Daily cloud run",
    },
    "v2": {
        "folder": "whatif-shorts-v2",
        "daily_runs_dir": "daily_runs_v2",
        "history_rel": "whatif-shorts-v2/data/history.json",
        "catalog_rel": "whatif-shorts-v2/generated_videos.md",
        "spec_rel": "whatif-shorts-v2/kaggle_dataset/episode_spec.json",
        "drive_folder": "Video Pipe V2 shorts",
        "label": "WhatIfShorts V2 cloud run",
    },
}


def read_secret(name):
    val = (os.environ.get(name) or "").strip()
    if val:
        return val
    try:
        from kaggle_secrets import UserSecretsClient
        val = (UserSecretsClient().get_secret(name) or "").strip()
        if val:
            return val
    except Exception:
        pass
    return ""


def setup_kaggle_token(token):
    if not token:
        return
    os.environ["KAGGLE_API_TOKEN"] = token
    kdir = os.path.expanduser("~/.kaggle")
    os.makedirs(kdir, exist_ok=True)
    tok_p = os.path.join(kdir, "access_token")
    with open(tok_p, "w") as f:
        f.write(token)
    os.chmod(tok_p, 0o600)


def ensure_system_tools():
    if not shutil.which("ffmpeg"):
        print("[Setup] Installing ffmpeg...", flush=True)
        subprocess.run(["apt-get", "update", "-qq"], check=True)
        subprocess.run(["apt-get", "install", "-y", "-qq", "ffmpeg"], check=True)

    if not shutil.which("rclone"):
        print("[Setup] Installing rclone static binary...", flush=True)
        rc_zip = "/tmp/rclone.zip"
        rc_dir = "/tmp/rclone_extract"
        try:
            urllib.request.urlretrieve("https://downloads.rclone.org/rclone-current-linux-amd64.zip", rc_zip)
            shutil.rmtree(rc_dir, ignore_errors=True)
            with zipfile.ZipFile(rc_zip, "r") as zf:
                zf.extractall(rc_dir)
            for root, _, files in os.walk(rc_dir):
                if "rclone" in files:
                    src = os.path.join(root, "rclone")
                    shutil.copy2(src, "/usr/local/bin/rclone")
                    os.chmod("/usr/local/bin/rclone", 0o755)
                    break
        except Exception as e:
            print(f"Static rclone install skipped ({e}); falling back to apt...", flush=True)
            subprocess.run(["apt-get", "update", "-qq"], check=True)
            subprocess.run(["apt-get", "install", "-y", "-qq", "rclone"], check=True)


def ensure_python_packages(req_path):
    pkgs = []
    if os.path.exists(req_path):
        with open(req_path) as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith("#"):
                    pkgs.append(s)
    needed = []
    import_map = {
        "edge-tts": "edge_tts",
        "faster-whisper": "faster_whisper",
        "soundfile": "soundfile",
        "Pillow": "PIL",
        "numpy": "numpy",
        "opencv-python-headless": "cv2",
        "openai": "openai",
        "groq": "groq",
        "google-genai": "google.genai",
    }
    import importlib.metadata as _md
    for spec in pkgs:
        base = spec.split(">=")[0].split("==")[0].split("<")[0].strip()
        if base == "kaggle":
            try:
                ver = tuple(int(p) for p in _md.version("kaggle").split(".")[:2] if p.isdigit())
                if ver >= (2, 2):
                    continue
            except Exception:
                pass
            needed.append(spec)
            continue
        if base == "kaggle-benchmarks":
            try:
                _md.version("kaggle-benchmarks")
                continue
            except Exception:
                needed.append(spec)
                continue
        mod = import_map.get(base)
        if mod:
            try:
                __import__(mod)
                continue
            except ImportError:
                pass
        needed.append(spec)

    if needed:
        print(f"[Setup] Installing missing runtime packages: {needed}", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", *needed], check=True)


def setup_rclone_from_secrets(kaggle_token):
    conf_text = read_secret("RCLONE_GDRIVE_CONF")
    if not conf_text and kaggle_token:
        for cand in (
            "/kaggle/input/whatif-cloud-secrets/secrets.enc",
            "/kaggle/input/datasets/mohakagarwal15/whatif-cloud-secrets/secrets.enc",
        ):
            if os.path.exists(cand):
                enc_blob = open(cand).read().strip()
                payload = json.loads(cu.decrypt_text(enc_blob, kaggle_token))
                conf_text = (payload.get("rclone_conf") or "").strip()
                if conf_text:
                    print("[Secrets] Decrypted mounted private rclone configuration.", flush=True)
                break
    if not conf_text and kaggle_token:
        dl_sec = "/tmp/whatif_sec_dl"
        shutil.rmtree(dl_sec, ignore_errors=True)
        os.makedirs(dl_sec, exist_ok=True)
        env = {**os.environ, "KAGGLE_API_TOKEN": kaggle_token}
        r = subprocess.run(
            ["kaggle", "datasets", "download", "-d", "mohakagarwal15/whatif-cloud-secrets", "-p", dl_sec, "--unzip"],
            env=env, capture_output=True, text=True,
        )
        enc_p = os.path.join(dl_sec, "secrets.enc")
        if r.returncode == 0 and os.path.exists(enc_p):
            payload = json.loads(cu.decrypt_text(open(enc_p).read().strip(), kaggle_token))
            conf_text = (payload.get("rclone_conf") or "").strip()
            if conf_text:
                print("[Secrets] Fetched & decrypted private rclone configuration via Kaggle API.", flush=True)
        shutil.rmtree(dl_sec, ignore_errors=True)
    if not conf_text:
        raise RuntimeError("Missing rclone configuration (neither secrets.enc nor RCLONE_GDRIVE_CONF found).")

    os.environ["RCLONE_GDRIVE_CONF"] = conf_text
    conf_path = os.path.expanduser("~/.config/rclone/rclone.conf")
    os.makedirs(os.path.dirname(conf_path), exist_ok=True)
    with open(conf_path, "w") as f:
        f.write(conf_text.strip() + "\n")
    os.chmod(conf_path, 0o600)

    rem = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True, check=True)
    remotes = [ln.strip().rstrip(":") for ln in rem.stdout.splitlines() if ln.strip()]
    if not remotes:
        raise RuntimeError("No remotes configured inside rclone.conf")
    return "gdrive" if "gdrive" in remotes else remotes[0]


def make_git_askpass(gh_token):
    askpass = "/tmp/whatif_git_askpass.sh"
    with open(askpass, "w") as f:
        f.write("\n".join(["#!/bin/sh", "case $1 in", "*Username*) echo x-access-token ;;", "*) exec printenv GH_PAT ;;", "esac", ""]))
    os.chmod(askpass, stat.S_IRUSR | stat.S_IXUSR)
    return {**os.environ, "GH_PAT": gh_token, "GIT_ASKPASS": askpass, "GIT_TERMINAL_PROMPT": "0"}


def push_changes_to_github(repo_root, cfg, hist_new_path, run_date, gh_token):
    if not gh_token:
        print("[GitHub] Skipping push: GH_PAT not provided.", flush=True)
        return False

    git_env = make_git_askpass(gh_token)
    subprocess.run(["git", "config", "user.name", "whatifshorts-cloud[bot]"], cwd=repo_root, env=git_env, check=True)
    subprocess.run(["git", "config", "user.email", "whatifshorts-cloud[bot]@users.noreply.github.com"], cwd=repo_root, env=git_env, check=True)
    subprocess.run(
        ["git", "remote", "set-url", "origin", "https://github.com/agarwalmohak6/Video-sPipe.git"],
        cwd=repo_root, env=git_env, check=True,
    )

    volatile_paths = [cfg["spec_rel"], cfg["history_rel"], cfg["catalog_rel"]]
    add_paths = [cfg["daily_runs_dir"], cfg["history_rel"], cfg["catalog_rel"]]

    for attempt in range(1, 4):
        for p in volatile_paths:
            chk = subprocess.run(["git", "ls-files", "--error-unmatch", p], cwd=repo_root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if chk.returncode == 0:
                subprocess.run(["git", "checkout", "--", p], cwd=repo_root, check=True)
            elif os.path.exists(os.path.join(repo_root, p)):
                os.remove(os.path.join(repo_root, p))

        subprocess.run(["git", "fetch", "origin", "main"], cwd=repo_root, env=git_env, check=True)
        subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], cwd=repo_root, env=git_env, check=True)
        subprocess.run([
            sys.executable,
            os.path.join(repo_root, cfg["folder"], "cloud_notify.py"),
            "merge-history",
            "--history-path", os.path.join(repo_root, cfg["history_rel"]),
            "--catalog-path", os.path.join(repo_root, cfg["catalog_rel"]),
            "--new-entries", hist_new_path,
        ], check=True)

        subprocess.run(["git", "add", *add_paths], cwd=repo_root, check=True)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo_root)
        if diff.returncode == 0:
            print("[GitHub] No new changes to commit.", flush=True)
            return True

        subprocess.run(["git", "commit", "-m", f"{cfg['label']} {run_date} [skip ci]"], cwd=repo_root, check=True)
        push = subprocess.run(["git", "push", "origin", "main"], cwd=repo_root, env=git_env)
        if push.returncode == 0:
            print(f"[GitHub] Pushed {cfg['daily_runs_dir']}/{run_date} to private main.", flush=True)
            return True

        subprocess.run(["git", "reset", "--soft", "HEAD~1"], cwd=repo_root, check=True)
        subprocess.run(["git", "reset", "HEAD", "--", *add_paths], cwd=repo_root, check=True)
        if attempt == 3:
            raise RuntimeError("Failed pushing outputs to GitHub main after 3 attempts.")

    return False


def main():
    ap = argparse.ArgumentParser(description="Run WhatIfShorts V1 or V2 natively inside Kaggle Cloud")
    ap.add_argument("--pipeline", choices=("v1", "v2"), default=os.environ.get("WHATIF_PIPELINE", "v2"))
    ap.add_argument("--count", type=int, default=int(os.environ.get("WHATIF_COUNT", "1") or "1"))
    ap.add_argument("--topic", type=str, default=os.environ.get("WHATIF_TOPIC", ""))
    ap.add_argument("--repo-dir", type=str, default=DEFAULT_REPO_ROOT)
    ap.add_argument("--skip-git-push", action="store_true")
    args = ap.parse_args()

    cfg = PIPELINE_CONFIG[args.pipeline]
    repo_root = os.path.abspath(args.repo_dir)
    pipe_dir = os.path.join(repo_root, cfg["folder"])
    os.environ["TZ"] = "Asia/Kolkata"

    kaggle_token = read_secret("KAGGLE_API_TOKEN")
    gh_token = read_secret("GH_PAT") or read_secret("GITHUB_PAT")
    setup_kaggle_token(kaggle_token)
    ensure_system_tools()
    ensure_python_packages(os.path.join(pipe_dir, "requirements.txt"))
    remote = setup_rclone_from_secrets(kaggle_token)

    hist_before = "/tmp/whatif_hist_before.json"
    hist_new = "/tmp/whatif_hist_new.json"
    cloud_out = "/tmp/whatif_cloud_out"
    work_dir = "/tmp/video_work_cloud"
    os.makedirs(cloud_out, exist_ok=True)
    os.makedirs(work_dir, exist_ok=True)

    notify_py = os.path.join(pipe_dir, "cloud_notify.py")
    hist_path = os.path.join(repo_root, cfg["history_rel"])

    subprocess.run([
        sys.executable, notify_py, "snapshot-history",
        "--history-path", hist_path, "--out", hist_before,
    ], check=True)

    run_env = {
        **os.environ,
        "TZ": "Asia/Kolkata",
        "WHATIF_OUTPUT_DIR": cloud_out,
        "WHATIF_WORK_DIR": work_dir,
        "WHATIF_REQUIRE_AI_FRAMES": "1",
    }
    cmd = [sys.executable, os.path.join(pipe_dir, "run_daily.py"), "--count", str(args.count), "--bundle-only", "--require-gpu", "--in-kaggle"]
    if args.topic and args.topic.strip():
        cmd += ["--topic", args.topic.strip()]

    print(f"[Run] Executing {args.pipeline.upper()} pipeline in Kaggle GPU container...", flush=True)
    subprocess.run(cmd, cwd=pipe_dir, env=run_env, check=True)

    subprocess.run([
        sys.executable, notify_py, "extract-new",
        "--before", hist_before, "--after", hist_path, "--out", hist_new,
    ], check=True)
    run_date = subprocess.check_output([
        sys.executable, notify_py, "latest-date", "--history-path", hist_path,
    ], text=True).strip()

    day_dir = os.path.join(repo_root, cfg["daily_runs_dir"], run_date)
    drive_dst = f"{remote}:{cfg['drive_folder']}/{run_date}"
    print(f"[Drive] Syncing {day_dir} -> {drive_dst}/...", flush=True)
    subprocess.run(["rclone", "copy", day_dir, drive_dst, "--transfers=2", "-v"], check=True)

    if not args.skip_git_push:
        push_changes_to_github(repo_root, cfg, hist_new, run_date, gh_token)

    summary = {"pipeline": args.pipeline, "run_date": run_date, "drive_dst": drive_dst}
    with open(hist_new) as f:
        summary["videos"] = json.load(f).get("videos", [])
    out_summary_dir = "/kaggle/working" if os.path.isdir("/kaggle/working") else cloud_out
    with open(os.path.join(out_summary_dir, "cloud_run_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(f"[DONE] Cloud run finished -> {drive_dst}/ ({len(summary['videos'])} video(s))", flush=True)


if __name__ == "__main__":
    main()
