#!/usr/bin/env bash
set -e

if [ "$EUID" -ne 0 ]; then
  echo "Error: Please run as root (sudo ./scripts/uninstall.sh)"
  exit 1
fi

echo "=== Uninstalling Focus-Guard ==="

echo "1. Stopping and disabling systemd service..."
systemctl stop focus-guard.service 2>/dev/null || true
systemctl disable focus-guard.service 2>/dev/null || true
rm -f /etc/systemd/system/focus-guard.service
systemctl daemon-reload

echo "2. Cleaning /etc/hosts blocks..."
# Use python if available, with sed fallback for 100% safety
python3 -c "
import sys; sys.path.insert(0, '/opt/focus-guard')
try:
    from focus_guard.daemon.hosts_manager import HostsManager
    HostsManager('/etc/hosts').remove_block()
    print('Hosts file cleaned via HostsManager.')
except Exception:
    pass
" 2>/dev/null || true

# Direct sed cleanup fallback
if grep -q "FOCUS-GUARD-BLOCK-START" /etc/hosts 2>/dev/null; then
    sed -i '/### FOCUS-GUARD-BLOCK-START/,/### FOCUS-GUARD-BLOCK-END/d' /etc/hosts
    echo "Hosts file cleaned via sed fallback."
fi

echo "3. Removing application files..."
rm -rf /opt/focus-guard
rm -f /usr/bin/focus-guard-daemon /usr/bin/focus-guard-tray /usr/bin/focus-guard-cli
rm -f /usr/share/applications/focus-guard.desktop
rm -f /usr/share/icons/hicolor/scalable/apps/focus-guard.svg
rm -f /etc/xdg/autostart/focus-guard.desktop
rm -rf /run/focus-guard /run/focus-guard.sock
rm -f /etc/focus-guard/state.json
rm -rf /var/lib/focus-guard

echo "=== Focus-Guard has been completely uninstalled ==="
