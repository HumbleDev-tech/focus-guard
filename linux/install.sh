#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $(id -u) == 0 ]]; then echo 'Run as a normal user.' >&2; exit 1; fi
for legacy in focus-guard.service focus-guard-rs.service; do
  if systemctl is-active --quiet "$legacy" || systemctl is-enabled --quiet "$legacy"; then
    echo "Legacy service $legacy is active or enabled. End its blocks and disable it before installing Cabo." >&2
    exit 1
  fi
done
[[ -f /etc/hosts && ! -L /etc/hosts ]] || exit 1
if mountpoint -q /etc/hosts; then echo 'A bind-mounted hosts file is not supported.' >&2; exit 1; fi
if [[ -x ../.tools/cargo/bin/cargo ]]; then
  export RUSTUP_HOME="$PWD/../.tools/rustup" CARGO_HOME="$PWD/../.tools/cargo" PATH="$PWD/../.tools/cargo/bin:$PATH"
fi
cargo build --locked --release
unit=$(mktemp)
trap 'rm -f "$unit"' EXIT
sed "s/@UID@/$(id -u)/" cabo.service > "$unit"
sudo install -Dm755 target/release/cabo-service /usr/local/libexec/cabo-service
sudo install -Dm644 "$unit" /etc/systemd/system/cabo.service
sudo systemctl daemon-reload
sudo systemctl enable cabo.service
sudo systemctl restart cabo.service
systemctl is-active cabo.service
