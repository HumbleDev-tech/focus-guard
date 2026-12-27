#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
profile=${1:-release}
[[ $profile == debug || $profile == release ]]
data=${XDG_DATA_HOME:-$HOME/.local/share}
install -D -s -m755 "src-tauri/target/$profile/focus-guard" "$HOME/.local/bin/focus-guard-rs"
install -Dm644 static/icon.svg "$data/icons/hicolor/scalable/apps/focus-guard-rs.svg"
mkdir -p "$data/applications"
cat > "$data/applications/focus-guard.desktop" <<DESKTOP
[Desktop Entry]
Name=Focus Guard
Comment=Sesiones de concentración
Type=Application
Exec="$HOME/.local/bin/focus-guard-rs"
Icon=focus-guard-rs
Terminal=false
Categories=Utility;
DESKTOP
