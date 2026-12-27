#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $(id -u) == 0 ]]; then echo 'Ejecuta como usuario normal.' >&2; exit 1; fi
if systemctl is-active --quiet focus-guard.service || systemctl is-enabled --quiet focus-guard.service; then
 echo 'El servicio anterior está activo o habilitado. Finaliza sus bloqueos y desactívalo antes de instalar.' >&2
 exit 1
fi
[[ -f /etc/hosts && ! -L /etc/hosts ]] || exit 1
if mountpoint -q /etc/hosts; then echo 'No se admite un montaje individual de hosts.' >&2; exit 1; fi
if [[ -x ../.tools/cargo/bin/cargo ]]; then
 export RUSTUP_HOME="$PWD/../.tools/rustup" CARGO_HOME="$PWD/../.tools/cargo" PATH="$PWD/../.tools/cargo/bin:$PATH"
fi
cargo build --locked --release
unit=$(mktemp)
trap 'rm -f "$unit"' EXIT
sed "s/@UID@/$(id -u)/" focus-guard-rs.service > "$unit"
sudo install -Dm755 target/release/focus-guard-service /usr/local/libexec/focus-guard-service
sudo install -Dm644 "$unit" /etc/systemd/system/focus-guard-rs.service
sudo systemctl daemon-reload
sudo systemctl enable focus-guard-rs.service
sudo systemctl restart focus-guard-rs.service
systemctl is-active focus-guard-rs.service
