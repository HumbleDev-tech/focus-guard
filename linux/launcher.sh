#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
profile=${1:-release}
[[ $profile == debug || $profile == release ]]
data=${XDG_DATA_HOME:-$HOME/.local/share}
install -D -s -m755 "src-tauri/target/$profile/cabo" "$HOME/.local/bin/cabo"
install -Dm644 static/icon.svg "$data/icons/hicolor/scalable/apps/cabo.svg"
mkdir -p "$data/applications"
cat > "$data/applications/cabo.desktop" <<DESKTOP
[Desktop Entry]
Name=Cabo
Comment=Focus timer and website blocker
Comment[es]=Sesiones de concentración y bloqueo de sitios
Type=Application
Exec="$HOME/.local/bin/cabo"
Icon=cabo
StartupWMClass=cabo
Terminal=false
Categories=Utility;
DESKTOP
