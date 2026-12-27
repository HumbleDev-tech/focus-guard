#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -z "$(git status --porcelain)" && "$(git rev-parse HEAD)" == "$(git rev-parse origin/main)" ]]
version=$(node -p 'require("../../package.json").version')
pkg=out/focus-guard-$version-1-x86_64.pkg.tar.zst
export GNUPGHOME="$HOME/.local/share/focus-guard-signing"
for asset in "$pkg" out/focusguard.{db,files}; do
 gpg --verify "$asset.sig" "$asset"
done
gh release create "v$version" --target "$(git rev-parse HEAD)" --latest --title "Focus Guard $version · Arch Linux" --notes-file "$version.md" install-arch.sh focus-guard.asc "$pkg" "$pkg.sig" out/focusguard.{db,db.sig,files,files.sig}
