# Focus-Guard

![Focus-Guard](focus_guard/resources/icon-active.svg)

Simple system-level website blocker and focus regulator for Linux (KDE Plasma 6 / Wayland).

Focus-Guard pairs a privileged `systemd` daemon (writing delimited `0.0.0.0` / `::` entries in `/etc/hosts`) with an unprivileged native Qt/Breeze tray applet and CLI.

## Features

- **Blocked Sites:** Single or batch domain addition with RFC validation, subdomain/sibling expansion, and confirmation-phrase friction before deleting during active protection.
- **Selective Lock:** Lock a chosen subset of sites temporarily or indefinitely (indefinite locks persist across restarts).
- **Boot Cooldown:** Automatically blocks distractions after startup (calculated via `/proc/stat` `btime`, with `/proc/uptime` fallback).
- **Night Curfew:** Scheduled overnight lock (default `23:15`–`07:00`) with optional emergency 15-minute unlock verified server-side.
- **Focus Sessions & Breaks:** 25 min, 50 min, or indefinite focus locks, plus 15/30/45 min daytime breaks that pause and resume active sessions.
- **CLI & Tray:** Native KDE/Breeze desktop UI (`focus-guard-tray`) and headless CLI (`focus-guard-cli`).
- **100% Offline:** Zero telemetry, zero network ports, zero remote calls.

## Installation

### Arch Linux / CachyOS (AUR — auto-updates via `paru -Syu` / `yay -Syu`)

```bash
paru -S focus-guard
# or: yay -S focus-guard
sudo systemctl enable --now focus-guard.service
```

Launch from your app menu or run `focus-guard-tray &`.

### Debian / Ubuntu / Fedora (GitHub Releases)

Download the latest `.deb` or `.rpm` from [GitHub Releases](https://github.com/HumbleDev-tech/focus-guard/releases):

```bash
# Debian / Ubuntu
sudo apt install ./focus-guard_*_all.deb

# Fedora
sudo dnf install ./focus-guard-*.noarch.rpm

# Then enable the daemon
sudo systemctl enable --now focus-guard.service
```

### From Source (dev mode or manual install)

```bash
git clone https://github.com/HumbleDev-tech/focus-guard.git
cd focus-guard

# Preview safely in /tmp without touching /etc/hosts or systemd
./scripts/run_dev.sh

# Or install system-wide (requires python-pyqt6 and qt6-svg on Arch)
sudo ./scripts/install.sh
```

To uninstall a manual installation: `sudo ./scripts/uninstall.sh`.

## CLI Usage

```bash
focus-guard-cli status
focus-guard-cli lock --minutes 25
focus-guard-cli lock
focus-guard-cli bypass --minutes 15
focus-guard-cli cancel-bypass
focus-guard-cli unlock
```

## Configuration

Stored at `/etc/focus-guard/config.json`:

```json
{
  "version": "1.0.0",
  "socket_path": "/run/focus-guard/focus-guard.sock",
  "hosts_path": "/etc/hosts",
  "boot_cooldown": {
    "enabled": true,
    "duration_minutes": 30
  },
  "curfew": {
    "enabled": true,
    "start_time": "23:15",
    "end_time": "07:00"
  },
  "bypasses": {
    "enabled": true,
    "allow_during_curfew": false,
    "emergency_phrase": "i need an emergency unlock"
  },
  "blocked_domains": [
    "x.com", "twitter.com", "instagram.com", "reddit.com",
    "youtube.com", "tiktok.com", "facebook.com", "twitch.tv", "netflix.com"
  ],
  "redirect_ipv4": "0.0.0.0",
  "redirect_ipv6": "::"
}
```

## Important: Browser DNS-over-HTTPS (DoH)

Browsers with DoH / Secure DNS bypass `/etc/hosts`. To ensure reliable blocking:
- **Firefox:** `Settings` → `Privacy & Security` → `DNS over HTTPS` → **Off** or **Default Protection** (Focus-Guard also adds the `use-application-dns.net` canary domain for Firefox).
- **Chrome / Chromium / Brave:** `Settings` → `Privacy and security` → `Security` → Disable **Use secure DNS** (or use the OS provider).

## Privacy & Security Model

- **Local files only:** `/etc/focus-guard/config.json`, `/var/lib/focus-guard/state.json` (mode `0600`), `/run/focus-guard/focus-guard.sock` (mode `0666`), and `~/.config/autostart/focus-guard.desktop` (if autostart is enabled).
- **Delimited `/etc/hosts` block:** Only manages entries inside `### FOCUS-GUARD-BLOCK-START - DO NOT EDIT MANUALLY ###` and `### FOCUS-GUARD-BLOCK-END ###`.
- **Cooperative friction model:** The daemon runs as `root` with `systemd` hardening and rejects system UIDs (`1–999`), verifies the emergency phrase server-side for `emergency_bypass`, and exposes no network ports. Because it is designed for personal focus rather than hostile-user lockdown, your own desktop user can still modify configuration via the socket or CLI.

## Automated Releases (GitHub Actions + AUR)

Pushing a version tag (`git tag v1.0.1 && git push --tags`) triggers [.github/workflows/release.yml](.github/workflows/release.yml):
1. Runs the unit test suite (`QT_QPA_PLATFORM=offscreen`).
2. Builds `.deb` and `.rpm` packages with `nFPM` and publishes a GitHub Release with `sha256sums.txt`.
3. If the `AUR_SSH_PRIVATE_KEY` repository secret is configured (with the matching public key added to your `aur.archlinux.org` account), computes the real tarball SHA256, updates `PKGBUILD` and `.SRCINFO`, and pushes the release to AUR automatically.

## License

MIT — see [LICENSE](LICENSE).
