#!/usr/bin/env bash
set -euo pipefail

# Free, zero-GitHub-credits local macOS LaunchAgent schedulers:
#   1) com.mohak.whatifshorts.v2    -> 2x daily V2 Shorts (08:30 & 20:30 IST + 30m wake catch-up gate)
#   2) com.mohak.whatifshorts.daily -> 1x daily V1 Shorts (06:00 IST + 60m wake catch-up gate)
# Both wrap execution with `caffeinate -dimsu` so idle sleep never stalls Kaggle polling.

ROOT="/Users/apple/Desktop/Videos'sPipe"
VENV_PY="$ROOT/whatif-shorts/.venv/bin/python"
V2_DIR="$ROOT/whatif-shorts-v2"
V1_DIR="$ROOT/whatif-shorts"
V2_LOGS="$V2_DIR/logs"
V1_LOGS="$V1_DIR/logs"
LA_DIR="$HOME/Library/LaunchAgents"
GUI_UID="gui/$(id -u)"

mkdir -p "$V2_LOGS" "$V1_LOGS" "$LA_DIR"

V2_PLIST="$LA_DIR/com.mohak.whatifshorts.v2.plist"
cat > "$V2_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.mohak.whatifshorts.v2</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/caffeinate</string>
        <string>-dimsu</string>
        <string>$VENV_PY</string>
        <string>$V2_DIR/ensure_daily_v2.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$V2_DIR</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
        <key>TZ</key>
        <string>Asia/Kolkata</string>
    </dict>
    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Hour</key><integer>8</integer>
            <key>Minute</key><integer>30</integer>
        </dict>
        <dict>
            <key>Hour</key><integer>20</integer>
            <key>Minute</key><integer>30</integer>
        </dict>
    </array>
    <key>StartInterval</key>
    <integer>1800</integer>
    <key>StandardOutPath</key>
    <string>$V2_LOGS/daily_v2.stdout.log</string>
    <key>StandardErrorPath</key>
    <string>$V2_LOGS/daily_v2.stderr.log</string>
</dict>
</plist>
EOF

V1_PLIST="$LA_DIR/com.mohak.whatifshorts.daily.plist"
cat > "$V1_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.mohak.whatifshorts.daily</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/caffeinate</string>
        <string>-dimsu</string>
        <string>$VENV_PY</string>
        <string>$V2_DIR/ensure_daily_v1.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$V1_DIR</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
        <key>TZ</key>
        <string>Asia/Kolkata</string>
    </dict>
    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Hour</key><integer>6</integer>
            <key>Minute</key><integer>0</integer>
        </dict>
    </array>
    <key>StartInterval</key>
    <integer>3600</integer>
    <key>StandardOutPath</key>
    <string>$V1_LOGS/daily.stdout.log</string>
    <key>StandardErrorPath</key>
    <string>$V1_LOGS/daily.stderr.log</string>
</dict>
</plist>
EOF

for lbl in com.mohak.whatifshorts.v2 com.mohak.whatifshorts.daily; do
    launchctl bootout "$GUI_UID/$lbl" 2>/dev/null || true
done
launchctl bootstrap "$GUI_UID" "$V2_PLIST"
launchctl bootstrap "$GUI_UID" "$V1_PLIST"
echo "Installed & started zero-cost macOS schedules:"
launchctl list | grep -i whatifshorts || true
