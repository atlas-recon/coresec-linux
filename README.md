# CoreSec Linux 1.1 “Aurora”

> **Protecting What Matters.**

Public source repository: [atlas-recon/coresec-linux](https://github.com/atlas-recon/coresec-linux).

CoreSec Linux is a complete, bootable Arch Linux based desktop distribution by
**CoreSec Solutions**. It boots to a fully branded **KDE Plasma 6 (Wayland)**
desktop — boot loader, splash, SDDM login, Plasma shell, icons, cursors, fonts,
wallpaper, window decorations, Konsole, notifications and apps — and ships with
a branded graphical installer and a family of real PyQt6 CoreSec applications.

Everything underneath is genuine Arch Linux: pacman, systemd, NetworkManager,
PipeWire, BlueZ, udisks2, KDE Plasma, SDDM and GRUB. Nothing is simulated.

## Highlights

* **Hybrid BIOS + UEFI ISO** built with `archiso` (Syslinux menu on BIOS, themed
  GRUB on UEFI), live user `coresec`, optional “Copy to RAM” and screen-reader
  entries.
* **CoreSec Aurora desktop theme** — Plasma global theme, colour schemes
  (Aurora dark / Daylight light), layout template, splash screen, SDDM login
  theme, Konsole colours, CoreSec icon + XCursor theme, brand fonts
  (Inter, Space Grotesk, JetBrains Mono), GRUB theme and the single CoreSec Landscape desktop wallpaper.
* **Single bundled desktop wallpaper** — CoreSec Landscape. The dynamic
  wallpaper plugin can layer glass accents over that same image; imported
  personal or picture-of-the-day images are normalized to a safe 4K local copy.
* **CoreSec Command Center** — custom panel applet (`org.coresec.launcher`) and
  PyQt6 application hub.
* **CoreSec applications** — System Monitor, Network Monitor, Update Manager,
  Theme Manager, Visual Effects Manager (Cinematic / Balanced / Performance
  profiles), Settings hub, Welcome/readiness screen, Installer, Terminal.
* **CoreSec Console** — Konsole profile with animated typing welcome screen,
  branded zsh/bash prompt, aliases, `coresec-info`, `coresec-help`.
* **Real installer** — branded four-step PyQt6 wizard (`coresec-installer`) and
  bash backend (`coresec-install-core`) that partition GPT (BIOS boot + ESP +
  ext4 root), copy the system, configure it in a chroot, install GRUB for UEFI
  and BIOS, and strip every live-only artifact (autologin, passwordless sudo,
  live user, archiso initramfs hooks).
* **Reproducible build and VM test harness** — `scripts/build-iso.sh`, plus
  QEMU/KVM + QMP + serial-console helpers under `tests/vm/`.

## Repository layout

| Directory | Contents |
|---|---|
| `branding/` | CoreSec source logo, derived emblems, palette, OFL fonts, app icons, docs |
| `themes/` | Plasma look-and-feel, colour schemes, layout template, dynamic wallpaper, plasmoid, SDDM theme, Konsole theme, GRUB theme |
| `wallpapers/` | CoreSec Landscape desktop art, lock-screen assets and dynamic effects source |
| `icons/` | CoreSec icon theme and animated XCursor theme generator output |
| `animations/` | Animated cursor source frames (CoreSec busy spinner) and animation source art |
| `applications/` | Shared Qt design system and the nine CoreSec PyQt6 applications |
| `configuration/` | `/etc` overrides, shell configs, wrappers, skel dotfiles, desktop entries |
| `archiso/` | archiso profile (`profiledef.sh`, `packages.x86_64`, `airootfs/`, GRUB/Syslinux configs) |
| `scripts/` | `build-iso.sh`, installer backend, asset generators, WSL bootstrap helpers |
| `documentation/` | Architecture, build, installation, user guide, testing, verification |
| `build/` | Local build output (ignored; do not publish ISOs or SFS images) |
| `tests/` | VM harness (`vm.sh`, `qmp.py`, `serial.py`) and test logs/screenshots |

## Quick start

Verify the delivered image, then boot it in a VM or write it to a USB stick:

```bash
sha256sum -c build/coresec-1.1-x86_64.iso.sha256
```

Boot in QEMU/KVM (see `documentation/testing.md` for UEFI and full test details):

```bash
qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 4096 -machine q35 \
  -device virtio-vga,xres=1440,yres=900 \
  -drive file=CoreSec-test.qcow2,if=virtio,format=qcow2 \
  -drive file=build/coresec-1.1-x86_64.iso,media=cdrom,readonly=format=raw \
  -boot order=d
```

Live credentials: user `coresec`, password `coresec` (live medium only). Launch
**Install CoreSec Linux** from the desktop or Command Center to install to a dedicated
disk, or (on UEFI/GPT systems) into eligible unallocated space while preserving
existing partitions. Test in a VM first.

For package installs, use a full transaction such as `sudo pacman -Syu git`; avoid
`pacman -Sy <package>` partial upgrades.

## Package updates

The ISO configures official Arch Linux mirrors plus a signed CoreSec pacman
repository. On an installed CoreSec 1.1 system, install the CoreSec release
payload once with `sudo pacman -Syu coresec-release`; afterward `sudo pacman -Syu`
updates CoreSec desktop code and Arch packages together. For a normal package such
as Git, use `sudo pacman -Syu git` (or update first, then `sudo pacman -S git`);
avoid `pacman -Sy <package>` partial upgrades.

For an already-installed older image, fetch and inspect `scripts/enable-coresec-updates.sh` from this repository, then run it with `sudo bash`. It verifies the pinned signing-key fingerprint, configures official mirrors and the signed CoreSec feed, then performs a full update and installs `coresec-release`.

Pushes to `main` that change CoreSec apps, branding, configuration, themes, or release packaging automatically build and sign a newer `coresec-release` package and publish it to the pacman feed. On systems with the release package installed, `sudo pacman -Syu` picks up those desktop updates. Kernel, base Arch packages, and installer-only changes still require a new ISO.

## Documentation

* [Architecture](documentation/architecture.md)
* [Building the ISO](documentation/build.md)
* [Installation](documentation/installation.md)
* [User guide](documentation/user-guide.md)
* [Testing](documentation/testing.md)
* [Verification](documentation/verification.md)

## Build

```bash
sudo bash scripts/build-iso.sh
```

Requires a root-owned Arch Linux build chroot at `/opt/coresec/archroot` with
`archiso` installed (see `documentation/build.md`). The script stages everything
from this repository, runs `mkarchiso`, and publishes the ISO, checksum, package
list and full log into `build/`.

## Branding and credits

* CoreSec emblem and wordmark © CoreSec Solutions; source artwork supplied by
  CoreSec Solutions and used unmodified for derived assets.
* Fonts: **Inter**, **Space Grotesk**, **JetBrains Mono** — SIL Open Font
  License 1.1 (license texts in `branding/fonts/`).
* Arch Linux, KDE Plasma, and all included open-source components remain the
  property of their respective authors under their own licenses.

*CoreSec Linux — Protecting What Matters.*
