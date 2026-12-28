# Cabo

<img src="static/icon.svg" alt="Cabo lighthouse" width="84">

*Formerly Focus Guard.*

Manual and scheduled focus sessions built with Tauri 2, Svelte 5, and a standalone Rust systemd service for Linux. The interface runs unprivileged. The service restricts control to the installing user account and applies blocking rules system-wide.

The interface defaults to English and lets you switch between **English** and **Español** in **Settings → Language**, updating the system tray menu and desktop notifications on Linux.

In **Blocks → Always**, choose **Pause 30 min** beside a site to temporarily suspend its permanent block. Choose **Resume** to restore it early. Session rules remain active, and strict sessions disable pause controls.

## Appearance

In **Settings → Accent color**, choose **Cabo** or use Navy, Ivory, Terracotta, and Sea green individually. The palette adapts to light and dark modes and preserves pure black in True Black.

[Cabo on widescreen](design/previews/cabo-1440p.png) · [Light mode](design/previews/cabo-claro.png) · [True Black](design/previews/cabo-oled.png)

## Installation on Arch Linux and CachyOS x86_64

Download the [latest installer](https://github.com/HumbleDev-tech/focus-guard/releases/latest/download/install-arch.sh), review it, and run it from the download folder as your desktop user.

```bash
bash install-arch.sh
```

Administrator privileges are required. The installer adds the signing key to the pacman keyring, appends the `focusguard` repository to `/etc/pacman.conf` (kept under that name for seamless upgrades from Focus Guard), and installs Cabo and `cabo.service`. The key fingerprint is `74CD 22F9 B3C0 F443 2844 B544 9B84 747E 93C4 A56A`. Pacman trusts this key globally. Verify the fingerprint through an independent channel before installing.

Updates arrive through your usual update manager or `sudo pacman -Syu`. Quit from the system tray and reopen Cabo to load the new binary. Unattended updates are not configured. To uninstall, run `sudo pacman -R cabo`. To remove the repository as well, delete the `[focusguard]` section from `/etc/pacman.conf` and run `sudo pacman-key --delete 74CD22F9B3C0F4432844B5449B84747E93C4A56A`.

### Upgrading from Focus Guard 2.x

The `cabo` package declares `provides`, `conflicts`, and `replaces` for `focus-guard`. Upgrading with `sudo pacman -Syu` automatically replaces the package, copies `/etc/focus-guard-rs.conf` to `/etc/cabo.conf`, migrates `/var/lib/focus-guard-rs/{session,permanent,plan}.json` to `/var/lib/cabo/`, and enables `cabo.service`.

Because the Tauri application identifier changed to `com.humbledev.cabo`, interface preferences (accent color, theme, and language) reset to the defaults (`Cabo`, `System`, `English`). If you used the legacy Python version, end any active blocks before migrating; its rules are not imported. If you installed a development launcher, remove it from `~/.local/share/applications` before opening the new version.

## Arch Release Publishing

On Arch x86_64 with `base-devel`, build tooling, GnuPG, and GitHub CLI, update the version in `package.json`, `package-lock.json`, `linux/Cargo.toml`, the Tauri config files, and `PKGBUILD`. Run `packaging/arch/build.sh` to build and sign with the maintainer's local key. Test the package, push the commit to `main`, and run `packaging/arch/publish.sh`. Every release marked as `latest` must include the package and signed repository databases (`focusguard.db` and `focusguard.files`). Use separate pre-releases (not marked `latest`) for Android. Keep an encrypted private backup of the signing key outside the repository.

## Manual Linux Build

You need Node, stable Rust, the Tauri 2 build dependencies, and a regular `/etc/hosts` file. From the project root, run as a normal user:

```bash
npm ci
npm run tauri build -- --no-bundle
linux/install.sh
linux/launcher.sh
```

If Rust is installed inside the project, activate the local toolchain before building:

```bash
export RUSTUP_HOME="$PWD/.tools/rustup" CARGO_HOME="$PWD/.tools/cargo" PATH="$PWD/.tools/cargo/bin:$PATH"
```

To replace an active and enabled legacy service (`focus-guard-rs.service` or the [previous Python version](https://github.com/HumbleDev-tech/focus-guard/tree/legacy-python)), end its blocks and replace the `linux/install.sh` step with:

```bash
cargo build --locked --release --manifest-path linux/Cargo.toml
pkexec "$PWD/linux/switch.sh"
```

## Usage and Recovery

Open Cabo, add domains in **Blocks**, and start a session from **Home**. With an empty list, only the timer runs. In flexible mode, you can edit sites or end the session early. The service rejects edits and cancellations during a strict session. Active sessions continue when you close the window and are restored after a reboot.

The base domain plus the `www`, `m`, `mobile`, `music`, and `app` variants are included automatically. Add other subdomains explicitly. Caching, open connections, or DNS resolvers that bypass `/etc/hosts` can circumvent blocking. This does not protect against an administrator. Android support is still pending.

Check the service with `systemctl status cabo`. If it is interrupted, run `sudo systemctl restart cabo` to reconcile blocks. Wait until a session ends before disabling the service. In case of permanent failure, stop the service and use `sudoedit` to remove only the block between `# BEGIN Cabo` and `# END Cabo` in `/etc/hosts`, including both markers.

## Schedule and System Tray on Linux

In **Schedule**, you can save a weekly time window, choose start days, and span overnight into the next day. Local device time is used. Saving copies the current **In session** site list; save the schedule again to update that copy. If the scheduled window has already begun, the session may start immediately. It does not replace an active session. Once an active session ends, the remaining scheduled time is applied if still in range. Canceling a flexible scheduled session prevents it from restarting during the same window.

The service runs the schedule even when the interface is closed. On KDE, closing the window minimizes Cabo to the system tray. For notifications, install `notify-send` (`libnotify`), keep the app or tray icon running, and enable notifications in **Settings**. Quitting from the tray stops notifications. Building with tray support requires the Ayatana AppIndicator development library.

## Development and Testing

In the browser, the timer is simulated without modifying the system. Rust tests run against temporary files.

```bash
npm run check
npm run build
npx playwright install chromium --only-shell
npm test
cargo test --manifest-path linux/Cargo.toml
```

## Always-On Blocks

In **Blocks → Always → Add site**, search among 36 built-in domains or enter a custom one. Each selection applies immediately system-wide and is saved to `/var/lib/cabo/permanent.json`. No sites are selected by default. The systemd service reapplies the list at boot without requiring a desktop login. Remove a domain from the list to stop blocking it indefinitely.

The **In session** list stays separate. If a domain appears on both lists, it remains blocked as long as either list requires it. A strict session disables editing on both lists until it ends. Schedules only copy sites from the **In session** list. The built-in catalog and custom domains work without any external network requests.
