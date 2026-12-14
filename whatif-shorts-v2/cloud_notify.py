"""Cloud CI helper for slot checks, rclone config setup, and Gmail status emails."""
import argparse
import datetime
import json
import os
import re
import smtplib
from email.message import EmailMessage
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
BUNDLE_PAT = re.compile(r"^(?:(?:\d{4}-\d{2}-\d{2}-)?Video\d+|V\d+)(?:_|$)", re.IGNORECASE)


def now_ist():
    return datetime.datetime.now(IST)


def check_slot(event_name, daily_runs_dir, current_ist=None):
    """Decide whether this CI invocation should generate a video.

    Manual ``workflow_dispatch`` triggers always run. Scheduled triggers act as a
    cloud backup for the user's Mac: morning runs verify <1 video exists today;
    evening runs verify <2 videos exist today.
    """
    current_ist = current_ist or now_ist()
    date_str = current_ist.strftime("%Y-%m-%d")
    if event_name != "schedule":
        return True, f"Manual trigger ({event_name}) for {date_str}"

    day_dir = os.path.join(daily_runs_dir, date_str)
    existing = 0
    if os.path.isdir(day_dir):
        existing = sum(
            1
            for name in os.listdir(day_dir)
            if os.path.isdir(os.path.join(day_dir, name)) and BUNDLE_PAT.match(name)
        )

    expected = 1 if current_ist.hour < 15 else 2
    if existing >= expected:
        return False, (
            f"Skipping scheduled cloud run for {date_str}: "
            f"{existing} video(s) already exist (target for hour {current_ist.hour:02d} IST: {expected})."
        )
    return True, (
        f"Running scheduled cloud fallback for {date_str}: "
        f"found {existing}/{expected} existing video(s)."
    )


def load_latest_video(history_path):
    if not history_path or not os.path.exists(history_path):
        return None
    with open(history_path) as f:
        data = json.load(f)
    videos = data.get("videos", [])
    return videos[-1] if videos else None


def find_video_size_mb(entry, daily_runs_dir=None, output_dir=None):
    if not entry:
        return None
    fname = entry.get("file", "")
    candidates = []
    if output_dir and fname:
        candidates.append(os.path.join(output_dir, fname))
    date_str = entry.get("date")
    if daily_runs_dir and date_str and fname:
        day_dir = os.path.join(daily_runs_dir, date_str)
        if os.path.isdir(day_dir):
            for sub in os.listdir(day_dir):
                candidates.append(os.path.join(day_dir, sub, fname))
    for path in candidates:
        if os.path.exists(path):
            return os.path.getsize(path) / 1e6
    return None


def build_email(
    stage,
    run_url="",
    event_name="",
    topic="",
    history_path=None,
    daily_runs_dir=None,
    output_dir=None,
    drive_status="skipped",
    drive_folder="Video Pipe V2 shorts",
    repo_tree_base="",
    current_ist=None,
):
    """Build subject and plain-text body for triggered, completed, or failed emails."""
    ts = (current_ist or now_ist()).strftime("%Y-%m-%d %H:%M IST")
    trig_label = "Manual Run Workflow" if event_name == "workflow_dispatch" else f"Cloud Schedule ({event_name or 'cron'})"

    if stage == "triggered":
        subject = f"[WhatIfShorts V2] Generation Triggered ({ts})"
        lines = [
            "WhatIfShorts V2 studio video generation has started.",
            "",
            f"Time (IST): {ts}",
            f"Trigger:    {trig_label}",
            f"Topic:      {topic.strip() if topic and topic.strip() else 'Auto-picked from unused topic pool / AI generator'}",
        ]
        if run_url:
            lines.append(f"Live Logs:  {run_url}")
        return subject, "\n".join(lines) + "\n"

    if stage == "failed":
        subject = f"[WhatIfShorts V2] Generation Failed ({ts})"
        lines = [
            "WhatIfShorts V2 studio video generation encountered an error.",
            "",
            f"Time (IST): {ts}",
            f"Trigger:    {trig_label}",
            "Local Setup: Unchanged",
        ]
        if run_url:
            lines.append(f"Error Logs: {run_url}")
        return subject, "\n".join(lines) + "\n"

    entry = load_latest_video(history_path) or {}
    fname = entry.get("file", "Video")
    title = entry.get("title", "Untitled Short")
    vid_topic = entry.get("topic", topic or "Unknown")
    date_str = entry.get("date", "")
    model = entry.get("model", "")
    desc = entry.get("description", "")
    size_mb = find_video_size_mb(entry, daily_runs_dir=daily_runs_dir, output_dir=output_dir)

    subject = f"[WhatIfShorts V2] Completed: {fname} — {title}"
    lines = [
        "Your WhatIfShorts V2 video is ready!",
        "",
        f"File:       {fname}" + (f" ({size_mb:.1f} MB)" if size_mb is not None else ""),
        f"Title:      {title}",
        f"Topic:      {vid_topic}",
        f"Model:      {model}" if model else None,
        f"Completed:  {ts}",
        f"Drive:      Uploaded to Google Drive -> {drive_folder}/{date_str}/" if drive_status == "uploaded" else "Drive:      Skipped (RCLONE_GDRIVE_CONF secret not configured)",
        f"GitHub:     {repo_tree_base.rstrip('/')}/daily_runs_v2/{date_str}" if (repo_tree_base and date_str) else None,
        f"Run Logs:   {run_url}" if run_url else None,
        "",
        "Description:",
        desc,
    ]
    clean_lines = [line for line in lines if line is not None]
    return subject, "\n".join(clean_lines) + "\n"


def send_gmail(subject, body, gmail_user, gmail_app_password, recipient=None, smtp_cls=smtplib.SMTP_SSL):
    """Send an email over Gmail SMTP SSL, skipping gracefully when unconfigured."""
    gmail_user = (gmail_user or "").strip()
    gmail_app_password = (gmail_app_password or "").strip()
    to_addr = (recipient or "").strip() or gmail_user
    if not gmail_user or not gmail_app_password:
        print("Email skipped (GMAIL_USER / GMAIL_APP_PASSWORD secret not configured).")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = gmail_user
    msg["To"] = to_addr
    msg.set_content(body)

    import time as _time
    for attempt in range(2):
        try:
            with smtp_cls("smtp.gmail.com", 465, timeout=30) as srv:
                srv.login(gmail_user, gmail_app_password)
                srv.send_message(msg)
            print(f"Email sent -> {to_addr}: {subject}")
            return True
        except Exception as e:
            if attempt == 0:
                _time.sleep(2)
            else:
                print(f"Email warning (non-fatal): {e}")
                return False


def write_rclone_config(conf_text, out_path):
    """Write rclone config securely and return the first configured remote name."""
    text = (conf_text or "").strip()
    if not text:
        return ""
    m = re.search(r"^\[([^\]]+)\]", text, flags=re.MULTILINE)
    if not m:
        raise ValueError("Invalid rclone config: missing [remote] section header.")
    remote_name = m.group(1).strip()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        f.write(text + "\n")
    os.chmod(out_path, 0o600)
    return remote_name


def _write_gh_output(pairs):
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if not gh_out:
        return
    with open(gh_out, "a") as f:
        for k, v in pairs.items():
            f.write(f"{k}={v}\n")


def _entry_key(entry):
    return (
        str(entry.get("created_at", "")),
        str(entry.get("file", "")),
        str(entry.get("topic", "")),
    )


def snapshot_history(history_path, out_path):
    """Persist pre-run history entries so post-run merges avoid git conflicts."""
    data = {"videos": []}
    if history_path and os.path.exists(history_path):
        with open(history_path) as f:
            data = json.load(f)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(data, f, indent=2)
    return len(data.get("videos", []))


def extract_new_entries(before_path, after_path, out_path):
    """Extract history entries added since ``before_path`` into ``out_path``."""
    before_videos = []
    if before_path and os.path.exists(before_path):
        with open(before_path) as f:
            before_videos = json.load(f).get("videos", [])
    after_videos = []
    if after_path and os.path.exists(after_path):
        with open(after_path) as f:
            after_videos = json.load(f).get("videos", [])

    seen = {_entry_key(v) for v in before_videos}
    added = [v for v in after_videos if _entry_key(v) not in seen]
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"videos": added}, f, indent=2)
    return len(added)


def merge_history(history_path, catalog_path, new_entries_path):
    """Merge ``new_entries_path`` onto ``history_path`` and rebuild ``catalog_path``."""
    base = {"videos": []}
    if history_path and os.path.exists(history_path):
        with open(history_path) as f:
            base = json.load(f)
    new_items = []
    if new_entries_path and os.path.exists(new_entries_path):
        with open(new_entries_path) as f:
            new_items = json.load(f).get("videos", [])

    videos = list(base.get("videos", []))
    seen = {_entry_key(v) for v in videos}
    merged_count = 0
    for item in new_items:
        k = _entry_key(item)
        if k not in seen:
            videos.append(item)
            seen.add(k)
            merged_count += 1

    base["videos"] = videos
    os.makedirs(os.path.dirname(os.path.abspath(history_path)), exist_ok=True)
    with open(history_path, "w") as f:
        json.dump(base, f, indent=2)

    lines = ["# Generated Videos Log\n\n"]
    for v in videos:
        desc = str(v.get("description", "")).replace("\n", " ")
        lines.append(f"## {v.get('file', '')} — {v.get('title', '')}\n")
        lines.append(f"- **Topic:** {v.get('topic', '')}\n")
        lines.append(f"- **Created:** {v.get('created_at', '')}\n")
        lines.append(f"- **Description:** {desc}\n\n")
    with open(catalog_path, "w") as f:
        f.writelines(lines)
    return merged_count


def main():
    ap = argparse.ArgumentParser(description="Cloud workflow helper for WhatIfShorts")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_slot = sub.add_parser("should-skip-slot")
    p_slot.add_argument("--event", required=True)
    p_slot.add_argument("--daily-runs-dir", required=True)
    p_slot.add_argument("--always-run", action="store_true", help="Run scheduled triggers even if prior videos exist today")

    p_mail = sub.add_parser("send-email")
    p_mail.add_argument("--stage", choices=("triggered", "completed", "failed"), required=True)
    p_mail.add_argument("--event", default="")
    p_mail.add_argument("--topic", default="")
    p_mail.add_argument("--run-url", default="")
    p_mail.add_argument("--history-path", default="")
    p_mail.add_argument("--daily-runs-dir", default="")
    p_mail.add_argument("--output-dir", default="")
    p_mail.add_argument("--drive-status", default="skipped")
    p_mail.add_argument("--drive-folder", default="Video Pipe V2 shorts")
    p_mail.add_argument("--repo-tree-base", default="")

    p_date = sub.add_parser("latest-date")
    p_date.add_argument("--history-path", required=True)

    p_rc = sub.add_parser("write-rclone-conf")
    p_rc.add_argument("--out", required=True)

    p_snap = sub.add_parser("snapshot-history")
    p_snap.add_argument("--history-path", required=True)
    p_snap.add_argument("--out", required=True)

    p_ext = sub.add_parser("extract-new")
    p_ext.add_argument("--before", required=True)
    p_ext.add_argument("--after", required=True)
    p_ext.add_argument("--out", required=True)

    p_merge = sub.add_parser("merge-history")
    p_merge.add_argument("--history-path", required=True)
    p_merge.add_argument("--catalog-path", required=True)
    p_merge.add_argument("--new-entries", required=True)

    args = ap.parse_args()

    if args.cmd == "should-skip-slot":
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if os.path.isfile(os.path.join(root, "cloud_runner", "WHATIF_V1_V2_PAUSED")):
            should_run, reason = False, "WhatIfShorts V1/V2 paused"
        elif args.always_run:
            should_run, reason = True, f"Primary cloud schedule active ({args.event})"
        else:
            should_run, reason = check_slot(args.event, args.daily_runs_dir)
        print(reason)
        _write_gh_output({"should_run": "true" if should_run else "false"})
        return

    if args.cmd == "latest-date":
        entry = load_latest_video(args.history_path) or {}
        print(entry.get("date") or now_ist().strftime("%Y-%m-%d"))
        return

    if args.cmd == "write-rclone-conf":
        remote = write_rclone_config(os.environ.get("RCLONE_GDRIVE_CONF", ""), args.out)
        print(remote)
        _write_gh_output({"remote": remote})
        return

    if args.cmd == "snapshot-history":
        count = snapshot_history(args.history_path, args.out)
        print(f"Snapshotted {count} history entries.")
        return

    if args.cmd == "extract-new":
        count = extract_new_entries(args.before, args.after, args.out)
        print(f"Extracted {count} new history entry(ies).")
        return

    if args.cmd == "merge-history":
        count = merge_history(args.history_path, args.catalog_path, args.new_entries)
        print(f"Merged {count} new history entry(ies) onto base history.")
        return

    if args.cmd == "send-email":
        subj, body = build_email(
            stage=args.stage,
            run_url=args.run_url,
            event_name=args.event,
            topic=args.topic,
            history_path=args.history_path,
            daily_runs_dir=args.daily_runs_dir,
            output_dir=args.output_dir,
            drive_status=args.drive_status,
            drive_folder=args.drive_folder,
            repo_tree_base=args.repo_tree_base,
        )
        send_gmail(
            subj,
            body,
            os.environ.get("GMAIL_USER", ""),
            os.environ.get("GMAIL_APP_PASSWORD", ""),
            os.environ.get("NOTIFY_EMAIL", ""),
        )


if __name__ == "__main__":
    main()
