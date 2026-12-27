#!/bin/bash
# Run with pkexec from the project after building the service.
set -euo pipefail
cd "$(dirname "$0")"
uid=${PKEXEC_UID:-${SUDO_UID:-}}
[[ $EUID == 0 && $uid =~ ^[1-9][0-9]*$ ]]
[[ -f /etc/hosts && ! -L /etc/hosts && -x target/release/focus-guard-service ]]
if mountpoint -q /etc/hosts || grep -qi 'focus.guard' /etc/hosts; then echo 'Revisa los bloqueos existentes.' >&2; exit 1; fi
systemctl is-active --quiet focus-guard.service
systemctl is-enabled --quiet focus-guard.service
install -Dm755 target/release/focus-guard-service /usr/local/libexec/focus-guard-service
sed "s/@UID@/$uid/" focus-guard-rs.service > /etc/systemd/system/focus-guard-rs.service
systemctl daemon-reload
rollback(){
 systemctl disable --now focus-guard-rs.service || true
 systemctl enable --now focus-guard.service
}
trap rollback ERR
systemctl disable --now focus-guard.service
systemctl enable --now focus-guard-rs.service
sleep 1
systemctl is-active focus-guard-rs.service
test -S /run/focus-guard-rs/control
trap - ERR
