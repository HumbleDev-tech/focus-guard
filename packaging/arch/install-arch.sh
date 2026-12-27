#!/bin/bash
set -euo pipefail
if (( EUID )); then exec sudo bash "$0"; fi
[[ $(uname -m) == x86_64 && -n ${PKEXEC_UID:-${SUDO_UID:-}} ]] || { echo "Ejecuta como usuario de escritorio en Arch x86_64"; exit 1; }
if grep -q FOCUS-GUARD-BLOCK-START /etc/hosts; then echo "Finaliza el bloqueo de Python antes de instalar."; exit 1; fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
key=74CD22F9B3C0F4432844B5449B84747E93C4A56A
cat >"$work/key" <<'KEY'
-----BEGIN PGP PUBLIC KEY BLOCK-----

mDMEazB1XRYJKwYBBAHaRw8BAQdAX/rvyS5XijllY88RRGoYHc+QLmSvE/BlXFqJ
ZUnXuLG0QEZvY3VzIEd1YXJkIEFyY2ggUGFja2FnZXMgPGZvY3VzLWd1YXJkQHVz
ZXJzLm5vcmVwbHkuZ2l0aHViLmNvbT6IkAQTFgoAOBYhBHTNIvmzwPRDKES1RJuE
dH6TxKVqBQJrMHVdAhsDBQsJCAcCBhUKCQgLAgQWAgMBAh4BAheAAAoJEJuEdH6T
xKVqSbkBAI7kLUqzGsnSwWJhAsoVnXlie96ynYhwqZ2bmpY79MEkAP9ukDx5jp+Q
q4jK4h5qHsxfMfaAK0lWpIfJqK99TCveDQ==
=TZhg
-----END PGP PUBLIC KEY BLOCK-----
KEY
[[ $(gpg --homedir "$work" --show-keys --with-colons "$work/key" | awk -F: '$1=="fpr"{print $10;exit}') == "$key" ]]
pacman-key --add "$work/key"
pacman-key --lsign-key "$key"
cat >"$work/repo" <<'REPO'
[focusguard]
SigLevel = PackageRequired DatabaseRequired TrustedOnly
Server = https://github.com/HumbleDev-tech/focus-guard/releases/latest/download
REPO
# Refresh only this database. Leave the distro sync databases untouched.
printf '[options]\nArchitecture = auto\n' >"$work/conf"
cat "$work/repo" >>"$work/conf"
pacman --config "$work/conf" -Sy
if ! pacman-conf --repo-list | grep -Fxq focusguard; then
  printf '\n' >>/etc/pacman.conf
  cat "$work/repo" >>/etc/pacman.conf
fi
pacman -S --needed --noconfirm focusguard/focus-guard
/usr/bin/focus-guard-setup
