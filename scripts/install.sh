#!/usr/bin/env bash
set -e

echo "=== Focus-Guard Installer for Linux ==="

if [ "$EUID" -ne 0 ]; then
  echo "Error: Please run as root (sudo ./scripts/install.sh)"
  exit 1
fi

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="/usr/share/focus-guard"

echo "1. Installing package files to ${APP_DIR}..."
rm -rf "${APP_DIR}/focus_guard"
mkdir -p "${APP_DIR}"
cp -r "$SOURCE_DIR/focus_guard" "${APP_DIR}/"
find "${APP_DIR}/focus_guard" -name "__pycache__" -type d -exec rm -rf {} +

echo "2. Setting up executables in /usr/bin..."
chmod 755 \
  "${APP_DIR}/focus_guard/daemon/focus_daemon.py" \
  "${APP_DIR}/focus_guard/client/main.py" \
  "${APP_DIR}/focus_guard/client/cli.py"
ln -sf "${APP_DIR}/focus_guard/daemon/focus_daemon.py" /usr/bin/focus-guard-daemon
ln -sf "${APP_DIR}/focus_guard/client/main.py" /usr/bin/focus-guard-tray
ln -sf "${APP_DIR}/focus_guard/client/cli.py" /usr/bin/focus-guard-cli

echo "3. Installing icon and desktop entry..."
install -Dm644 "$SOURCE_DIR/focus_guard/resources/focus-guard.svg" /usr/share/icons/hicolor/scalable/apps/focus-guard.svg
install -Dm644 "$SOURCE_DIR/focus_guard/resources/focus-guard.desktop" /usr/share/applications/focus-guard.desktop

echo "4. Setting up configuration in /etc/focus-guard..."
mkdir -p /etc/focus-guard
if [ ! -f /etc/focus-guard/config.json ]; then
  install -m644 "$SOURCE_DIR/focus_guard/config/default_config.json" /etc/focus-guard/config.json
  echo "   Default config copied to /etc/focus-guard/config.json"
else
  echo "   Preserving existing /etc/focus-guard/config.json"
fi

echo "5. Installing systemd service..."
install -Dm644 "$SOURCE_DIR/systemd/focus-guard.service" /etc/systemd/system/focus-guard.service
systemctl daemon-reload
systemctl enable focus-guard.service
systemctl restart focus-guard.service

echo ""
echo "=== Installation Complete! ==="
systemctl status focus-guard.service --no-pager || true
echo ""
echo "Launch the tray applet as your normal user:"
echo "   focus-guard-tray &"
