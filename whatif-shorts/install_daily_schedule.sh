#!/usr/bin/env bash
set -euo pipefail

# Installs a macOS LaunchAgent that automatically runs run_daily.py twice daily
# (09:00 AM and 06:00 PM) -> 2 fresh videos/day saved to /Users/apple/Desktop/Video'sPipeOutput
PLIST_PATH="$HOME/Library/LaunchAgents/com.mohak.whatifshorts.daily.plist"
PROJ_DIR="/Users/apple/Desktop/Videos'sPipe/whatif-shorts"
LOG_DIR="$PROJ_DIR/logs"
mkdir -p "$LOG_DIR" "$HOME/Library/LaunchAgents"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.mohak.whatifshorts.daily</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PROJ_DIR/.venv/bin/python</string>
        <string>$PROJ_DIR/run_daily.py</string>
        <string>--count</string>
        <string>1</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$PROJ_DIR</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Hour</key><integer>9</integer>
            <key>Minute</key><integer>0</integer>
        </dict>
        <dict>
            <key>Hour</key><integer>18</integer>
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

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"
echo "Daily schedule installed (09:00 & 18:00 -> 2 videos/day)!"
launchctl list | grep whatifshorts || true
