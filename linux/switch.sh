#!/bin/bash
# Run with pkexec from the project after building cabo-service.
set -euo pipefail
cd "$(dirname "$0")"
uid=${PKEXEC_UID:-${SUDO_UID:-}}
[[ $EUID == 0 && $uid =~ ^[1-9][0-9]*$ ]]
[[ -f /etc/hosts && ! -L /etc/hosts && -x target/release/cabo-service ]]
if mountpoint -q /etc/hosts || grep -qiE 'focus.guard|# BEGIN Cabo' /etc/hosts; then
  echo 'Check existing blocks first.' >&2
  exit 1
fi
legacy=focus-guard-rs.service
if ! systemctl is-active --quiet "$legacy" && ! systemctl is-enabled --quiet "$legacy"; then
  legacy=focus-guard.service
fi
systemctl is-active --quiet "$legacy"
systemctl is-enabled --quiet "$legacy"
install -Dm755 target/release/cabo-service /usr/local/libexec/cabo-service
sed "s/@UID@/$uid/" cabo.service > /etc/systemd/system/cabo.service
systemctl daemon-reload
rollback(){
  systemctl disable --now cabo.service || true
  systemctl enable --now "$legacy"
}
trap rollback ERR
systemctl disable --now "$legacy"
systemctl enable --now cabo.service
sleep 1
systemctl is-active cabo.service
test -S /run/cabo/control
trap - ERR
