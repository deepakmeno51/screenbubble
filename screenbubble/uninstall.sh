#!/usr/bin/env bash
# Removes ScreenBubble for the current user.  Use --purge to also delete settings and cache.
# Your recorded videos are never touched.
set -euo pipefail

APP_ID="screenbubble"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"

rm -rf "$DATA_HOME/$APP_ID"
rm -f  "$HOME/.local/bin/$APP_ID"
rm -f  "$DATA_HOME/applications/$APP_ID.desktop"
find "$DATA_HOME/icons/hicolor" -name "$APP_ID.*" -delete 2>/dev/null || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA_HOME/applications" >/dev/null 2>&1 || true

if [ "${1:-}" = "--purge" ]; then
    rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/ScreenBubble" "${XDG_CACHE_HOME:-$HOME/.cache}/screenbubble"
    echo "Settings and cache removed."
fi
echo "ScreenBubble was removed."
