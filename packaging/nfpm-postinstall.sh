#!/bin/sh
if command -v systemctl >/dev/null 2>&1; then
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl try-restart focus-guard.service >/dev/null 2>&1 || true
fi

echo ":: Focus-Guard installed."
echo ":: Enable and start the daemon with:"
echo "     sudo systemctl enable --now focus-guard.service"
echo ":: Start the tray applet from your app launcher or run: focus-guard-tray &"
