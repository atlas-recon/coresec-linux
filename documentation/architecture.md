# CoreSec Linux 1.0 “Aurora” — Architecture

CoreSec Linux is an Arch Linux based distribution built with **archiso**, shipped as a
hybrid BIOS + UEFI live/install ISO with a branded **KDE Plasma 6 Wayland** desktop,
a graphical installer and a family of CoreSec applications. Every system feature is
a real Arch Linux component — pacman, systemd, NetworkManager, PipeWire, BlueZ,
udisks2, KDE Plasma, SDDM and GRUB. Branding, applications and automation sit on
top of the standard Arch stack; nothing is simulated.

> Protecting What Matters.

## 1. Layers

| Layer | What it provides | Where it lives |
|---|---|---|
| Base system | Arch Linux packages, kernel, initramfs, systemd, pacman | `archiso/profile/packages.x86_64`, `archiso/profile/pacman.conf` |
| Branding | Original CoreSec logos, palette, OFL fonts, wallpapers, boot art | `branding/`, `wallpapers/`, `icons/`, `animations/` |
| Desktop theme | Plasma global theme, colours, layout template, splash, SDDM, Konsole, GRUB | `themes/` |
| Desktop experience | Panel launcher, dynamic living wallpaper, first-run automation | `themes/plasma/`, `configuration/local-bin/coresec-first-run` |
| CoreSec applications | Nine PyQt6 apps and a shared Qt design system | `applications/` |
| Shell experience | bash/zsh configuration, aliases, typing welcome, `coresec-info` | `configuration/shell/`, `configuration/bin/` |
| Installer | Branded GUI wizard and a real disk installer backend | `applications/installer/`, `scripts/installer/coresec-install-core` |
| Live medium | archiso profile, live-only configuration and init service | `archiso/profile/airootfs/` |
| Build & tests | Reproducible ISO builder, VM test harness | `scripts/build-iso.sh`, `tests/` |

## 2. Boot and live-session flow

```
UEFI firmware ──► GRUB (CoreSec theme, BIOS+UEFI) ─┐
BIOS firmware ──► Syslinux vesamenu (CoreSec art) ─┤
                                                     ▼
                      /coresec/boot/x86_64/vmlinuz-linux
                      /coresec/boot/x86_64/initramfs-linux.img
                      (archiso hooks locate the ISO via archisosearchuuid)
                                                     ▼
                      /coresec/x86_64/airootfs.sfs  (squashfs, zstd)
                      overlayfs / (writable tmpfs/overlay)
                                                     ▼
                      systemd default.target = graphical.target
                        └─ coresec-live-init.service (oneshot, before display-manager)
                             • ensures live user coresec (uid 1000, zsh, wheel)
                             • sets live password coresec, groups, skel defaults
                             • creates Desktop installer shortcut
                             • disables live auto-lock, sets hostname coresec-live
                        └─ display-manager.service -> sddm.service
                             • SDDM theme “coresec”, Autologin User=coresec Session=plasma
                             • X11 greeter, Wayland Plasma session (plasma.desktop)
                                                     ▼
                      Plasma 6 Wayland desktop
                        • top panel built from org.coresec.aurora.desktop layout template
                        • org.coresec.launcher applet opens /usr/bin/coresec-launcher
                        • org.coresec.dynamic wallpaper (aurora / pulse / rain)
                        • /etc/xdg/autostart/coresec-welcome.desktop -> coresec-first-run
                          applies Aurora look-and-feel once, then opens CoreSec Welcome
```

Live-only pieces (autologin fragment, passwordless sudo for user `coresec`, live init
service, installer files, archiso initramfs drop-in, live marker `/etc/coresec/live`)
are excluded by the installer and removed from the target system.

## 3. Branding and theming

### Palette

| Token | Value | Use |
|---|---|---|
| Core black | `#050505` | backgrounds, lock/login/boot surfaces |
| Pure white | `#FFFFFF` | primary text on dark |
| Aurora violet | `#8B5CF6` | primary accent, focus rings, selection |
| Aurora violet hi | `#B9A7FF` / `#C084FC` | highlighted labels, gradients |
| Neon green | `#39FF14` | secondary accent, status, success |
| Surface | `#111111` | cards, panels, inputs |

### Artwork and fonts

* The supplied CoreSec source logo is used unmodified for derived light/colour
  emblems and logos (`branding/source/`, `branding/derived/`).
* Fonts are Inter, Space Grotesk and JetBrains Mono under the SIL Open Font License;
  license texts are shipped in `branding/fonts/` and installed to
  `/usr/share/fonts/coresec/`.
* Original wallpapers in `wallpapers/static/`:
  `coresec-minimal.png`, `coresec-neon-abstract.png`, `coresec-letter-rain.png`,
  `coresec-orbital.jpg`, `coresec-professional-light.png`.
* Terminal logo art: `configuration/shell/coresec-logo.ansi` rendered from the real
  CoreSec light logo.

### Desktop surfaces

| Surface | Implementation |
|---|---|
| Plasma global theme | `themes/plasma/look-and-feel/org.coresec.aurora` — defaults, colour schemes, icon/cursor selection, splash, default layout, previews |
| Colour schemes | `themes/plasma/color-schemes/CoreSecAurora.colors`, `CoreSecDaylight.colors` |
| Panel layout | `themes/plasma/layout-templates/org.coresec.aurora.desktop` — top panel with `org.coresec.launcher` applet, icon tasks, clock, pager, system tray, show-desktop |
| Launcher applet | `themes/plasma/plasmoids/org.coresec.launcher` — the real CoreSec emblem button, launches `coresec-launcher` |
| Living wallpaper | `themes/plasma/wallpapers/org.coresec.dynamic` — Plasma 6 `WallpaperItem` plugin with aurora glow, floating letters, particles and letter-rain styles |
| Splash | `themes/plasma/look-and-feel/org.coresec.aurora/contents/splash/Splash.qml` |
| SDDM login theme | `themes/sddm/coresec` — pure Qt Quick greeter (real logo, glass card, animations) |
| Konsole | `themes/konsole/CoreSec.profile`, `CoreSec.colorscheme` — Aurora palette, JetBrains Mono, 6 % opacity |
| GRUB | `themes/grub/coresec` — original CoreSec boot artwork, generated `.pf2` fonts, violet/neon menu |
| Syslinux | `archiso/profile/syslinux/splash.png` + palette in `archiso_head.cfg` |
| Icon theme | `icons/CoreSec/` — complete icon theme plus CoreSec application icons in `/usr/share/icons/CoreSec` |
| Cursor theme | `icons/CoreSec/cursors/` — XCursor theme derived from the CoreSec palette incl. animated watch |
| Notifications / lock / logout | Plasma + SDDM `Main.qml` lock/logout/shutdown/reboot buttons styled with the CoreSec Aurora palette |
| GTK apps | Use the active system icon theme where available; CoreSec icons carry `Inherits=breeze,hicolor` so GTK/Qt apps fall back cleanly |

Animations are implemented with GPU-conscious Qt Quick / QML primitives (opacity,
transforms, small particle counts) and the QSS design system; the optional
Compton/KWin effects and animation profile can be switched with
`coresec-effects --profile cinematic|balanced|performance` (stored in
`~/.config/coresec/effects.conf`). Profiles control Plasma splash, KWin effects,
wallpaper motion intensity and terminal typing speed.

## 4. Applications

All CoreSec applications are PyQt6 programs in `applications/<name>/` sharing
`applications/corelib/coresec_ui.py` (palette tokens, QSS stylesheet, glass cards,
sidebar navigation, stat tiles, buttons, typography, status pills). Launchers in
`/usr/bin/coresec-*` execute the installed scripts from
`/usr/share/coresec/applications/`.

| Application | Command | Purpose |
|---|---|---|
| Command Center | `coresec-launcher` | Branded application hub: all CoreSec tools plus curated system apps, installed app search/launch, quick actions (terminal, files, settings, lock/logout via system tools) |
| System Monitor | `coresec-monitor` | Live CPU, memory, swap, disk, network, load, processes from `/proc` + psutil; kill/signal actions where permitted |
| Network Monitor | `coresec-network` | Real interfaces, addresses, routes, DNS, traffic counters, Wi-Fi scan/connect, connectivity checks via NetworkManager (`nmcli`) and kernel counters |
| Update Manager | `coresec-update` | Real pacman operations: refresh databases, check updates (`checkupdates` + `pacman -Qu`), review pending updates, install them in a terminal-backed worker with log |
| Theme Manager | `coresec-theme` | Applies built-in wallpapers, dynamic wallpaper style/config, Plasma colour scheme, light/dark Aurora, icon/cursor themes via Plasma/pacman-safe tools |
| Visual Effects Manager | `coresec-effects` | Cinematic / Balanced / Performance profiles and toggles for wallpaper motion, particles, letter rain, KWin effects, terminal typing, UI animations |
| CoreSec Settings | `coresec-settings` | Hub for display/sound/network/Bluetooth/power/locale/keyboard/account tools (KDE System Settings modules, `nmcli`, `bluetoothctl`, `pavucontrol`) |
| CoreSec Welcome | `coresec-welcome-app` | First-login tour, quick launch grid, live readiness checks (graphics, network, audio, package manager, installer) |
| CoreSec Installer | `coresec-installer` (live only) | Four-step disk installer wizard: disk + confirmation, account, regional settings, review/progress/log/reboot |

Shell-level tools:

* `coresec-terminal` — Konsole with the CoreSec profile.
* `coresec-files` — Dolphin file manager.
* `coresec-info` — branded live system overview from real kernel/proc/pacman data.
* `coresec-help` — command and alias quick reference.
* `coresec-welcome` — animated typing welcome screen in interactive shells.
* Aliases: `update`, `install`, `remove`, `search`, `info`, `clean`, `pclean`,
  `mirror-rank`, `ll/la/l`, `ports`, `myip`, `listening`, `gs/gl`, `welcome`,
  `monitor`, `netmon`, `updater`, `theme`, `effects`.

## 5. Shell and first-run automation

* `configuration/etc/bash.bashrc` fragment is appended to the packaged
  `/etc/bash.bashrc` by `customize_airootfs.sh`; `/etc/profile.d/coresec.sh` and
  `/etc/zsh/{zshenv,zshrc}` source `/etc/coresec/shell/coresec-env.sh`.
* `/etc/coresec/shell/coresec.bash` and `coresec.zsh` provide the two-line violet /
  neon-green prompt, history settings, syntax highlighting (zsh), autosuggestions
  and invoke the animated welcome screen (suppress with `CORESEC_NO_WELCOME=1`,
  skip typing with `coresec-welcome --fast`).
* `/etc/skel` seeds default Plasma, Konsole and CoreSec configuration for new users.
* `coresec-first-run` (autostart, hidden desktop entry) applies the Aurora
  look-and-feel once (marker `~/.config/coresec/.aurora-applied`) and opens the
  Welcome app until the user closes it (`~/.config/coresec/.welcomed`).

## 6. Installer architecture

```
coresec_installer.py (PyQt6, runs as live user)
   │  validates fields, writes secrets to a 0600 temp file outside the repo
   │  runs: sudo coresec-install-core --disk … --secrets-file … --automatic
   ▼
/usr/local/bin/coresec-install-core (bash, root)
   1. refuses partitions, CD-ROMs, zram, the live boot medium and < 8 GiB disks
   2. wipes and partitions the chosen disk (GPT: 1 MiB BIOS boot, 512 MiB FAT32 ESP,
      rest ext4 root)
   3. mkfs.fat / mkfs.ext4, mounts at /mnt/coresec-target
   4. rsync -aHAXx live root → target, excluding /proc /sys /dev /run /tmp /mnt
      /media /home /root, live-only files and the package cache
   5. writes fstab by UUID and a temporary resolv.conf
   6. runs a chroot script that:
        • sets hostname, hosts, timezone, locale (+ locale-gen), keymap, vconsole
        • removes live artifacts and user coresec, creates the chosen user (zsh, wheel)
        • sets user and root passwords via chpasswd
        • installs %wheel sudoers (password required) and validates with visudo
        • enforces SDDM theme, no autologin, enables SDDM/NetworkManager/Bluetooth/fstrim
        • regenerates initramfs without the archiso hook
        • generates CoreSec GRUB theme fonts, installs GRUB for UEFI and BIOS
          (removable fallback), writes grub.cfg with the CoreSec theme
   7. syncs, unmounts and exits
```

The backend also exposes `--list-disks`, `--check`, `--force` and an interactive
prompt mode used for manual/terminal installation and testing.

## 7. Filesystem map on the installed system

| Path | Content |
|---|---|
| `/etc/coresec/` | shell scripts, branding, `effects.conf` defaults |
| `/usr/share/coresec/applications/` | bundled CoreSec Python apps |
| `/usr/share/{{icons,plasma,sddm,konsole,grub,fonts,backgrounds,wallpapers}}` | themes, icons, fonts, wallpapers |
| `/usr/bin/coresec-*` | user-facing wrappers |
| `/usr/local/bin/coresec-first-run` | first-login bootstrap (the installer is removed) |
| `/boot/efi` | FAT32 ESP with GRUB (`EFI/CoreSec` + removable `EFI/BOOT`) |
| `/boot/grub` | GRUB modules, `grub.cfg`, CoreSec theme and fonts on installed system |
| `/home/<user>` | user profile seeded from `/etc/skel` |

## 8. Non-goals and honesty

* CoreSec Linux does **not** implement a fake antivirus, fake firewall, fake “security
  score” or simulated telemetry. Real security is inherited from Arch Linux:
  official signed repositories, Polkit, sudo, systemd hardening, NetworkManager,
  and the standard Arch update process exposed by Update Manager.
* PXE/network boot is not a supported deployment mode; the live medium is designed
  for ISO/USB/VM boot with local squashfs.
* Bit-for-bit reproducible ISO builds are not guaranteed because Arch is a rolling
  release; the exact package set of each build is recorded in the shipped
  `pkglist` file.
