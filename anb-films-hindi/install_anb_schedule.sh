#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$BASE_DIR/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.mohak.anbfilms.hindi.plist"
LOG_DIR="$BASE_DIR/logs"
PY_BIN="$REPO_ROOT/whatif-shorts/.venv/bin/python"

if [ ! -x "$PY_BIN" ]; then
  PY_BIN="$BASE_DIR/.venv/bin/python"
fi

mkdir -p "$LOG_DIR" "$HOME/Library/LaunchAgents" "/Users/apple/Desktop/ANBFilmsOutput"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.mohak.anbfilms.hindi</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PY_BIN</string>
        <string>$BASE_DIR/run_story_daily.py</string>
        <string>--count</string>
        <string>1</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$BASE_DIR</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Hour</key><integer>11</integer>
            <key>Minute</key><integer>0</integer>
        </dict>
        <dict>
            <key>Hour</key><integer>20</integer>
            <key>Minute</key><integer>0</integer>
        </dict>
    </array>
    <key>StandardOutPath</key>
    <string>$LOG_DIR/daily.stdout.log</string>
    <key>StandardErrorPath</key>
    <string>$LOG_DIR/daily.stderr.log</string>
</dict>
</plist>
EOF

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Loaded $PLIST -> 11:00 AM and 08:00 PM IST daily (+2h after WhatIfShorts)."
