#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ -x .tools/cargo/bin/cargo ]]; then
  export RUSTUP_HOME="$PWD/.tools/rustup" CARGO_HOME="$PWD/.tools/cargo" PATH="$PWD/.tools/cargo/bin:$PATH"
fi
if [[ ${1:-} != --package-only ]]; then
  npm ci
  npm run check
  npm run tauri build -- --no-bundle
  cargo test --manifest-path linux/Cargo.toml --locked
  cargo build --manifest-path linux/Cargo.toml --locked --release
fi
cd packaging/arch
export GNUPGHOME="$HOME/.local/share/focus-guard-signing"
key=74CD22F9B3C0F4432844B5449B84747E93C4A56A
export PKGDEST="$PWD/out"
mkdir -p "$PKGDEST"
makepkg --force --clean --noconfirm --nosign
pkg=$(makepkg --packagelist)
cd out
gpg --yes --local-user "$key" --detach-sign "$pkg"
if [[ -f focusguard.db.tar.gz ]] && tar -tf focusguard.db.tar.gz | grep -q '^focus-guard-'; then
  repo-remove focusguard.db.tar.gz focus-guard
fi
repo-add focusguard.db.tar.gz "$pkg"
for ext in db files; do
  cp --remove-destination "focusguard.$ext.tar.gz" "focusguard.$ext"
  gpg --yes --local-user "$key" --detach-sign "focusguard.$ext"
done
pacman -Qip "$pkg"
