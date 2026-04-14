#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PLIST_TEMPLATE="$SCRIPT_DIR/launchd/com.example.feishu-social-sync.plist.template"
TARGET_PLIST="$HOME/Library/LaunchAgents/com.example.feishu-social-sync.plist"

mkdir -p "$HOME/Library/LaunchAgents"

sed "s|__PROJECT_DIR__|$SCRIPT_DIR|g" "$PLIST_TEMPLATE" > "$TARGET_PLIST"

launchctl bootout "gui/$(id -u)"/com.example.feishu-social-sync >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$TARGET_PLIST"
launchctl kickstart -k "gui/$(id -u)"/com.example.feishu-social-sync

echo "Installed LaunchAgent at $TARGET_PLIST"
