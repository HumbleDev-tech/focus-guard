#!/bin/sh
# Stop and disable only on full removal (deb: "remove", rpm: "0")
if [ "$1" = "remove" ] || [ "$1" = "0" ]; then
    if command -v systemctl >/dev/null 2>&1; then
        systemctl stop focus-guard.service >/dev/null 2>&1 || true
        systemctl disable focus-guard.service >/dev/null 2>&1 || true
    fi

    if [ -f /etc/hosts ] && grep -q "FOCUS-GUARD-BLOCK-START" /etc/hosts; then
        sed -i '/### FOCUS-GUARD-BLOCK-START/,/### FOCUS-GUARD-BLOCK-END/d' /etc/hosts
    fi
fi
