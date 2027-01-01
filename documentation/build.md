# Building the CoreSec Linux ISO

The ISO is built with Arch Linux **archiso** (`mkarchiso` from `archiso 92-1`) inside
an Arch build chroot. Building requires root (loop mounts/chroot), about 15–20 GiB
of free disk space for the chroot, work tree, package cache and output, and a
reasonably fast internet connection on first build (the package cache is reused on
later builds).

## 1. Reference build environment used for 1.0

| Component | Value |
|---|---|
| Host | Windows 11 + WSL2 (Kali Linux), root inside WSL |
| Arch build chroot | `/opt/coresec/archroot` (official Arch Linux bootstrap) |
| Archiso | `archiso 92-1` |
| Official Arch ISO input | `archlinux-2026.12.01-x86_64.iso` |
| ISO SHA-256 | `f8afaefe7db7f33017f6b510526f565867b4482977c68e8b2d3b6471f274f468` |
| Bootstrap SHA-256 | `9aae9261f3cbbbec396f73ca0173834f0f451e33679ad753f1a80a0dec7eeb0c` |
| Signature | Good signature from Pierre Schmitz `<pierre@archlinux.org>`, key fingerprint `3E80CA1A8B89F69CBA57D98A76A5EF9054449A5C` |
| KVM/QEMU | QEMU 11.1.3 with `/dev/kvm`, OVMF 4M UEFI firmware, SeaBIOS |

The verification transcript is kept at `/opt/coresec/downloads/iso.verified`
(outside the repository). Always verify the checksum **and** the GPG signature of
the official Arch ISO before using it:

```bash
sha256sum -c archlinux-2026.12.01-x86_64.iso.sha256
gpg --keyserver keyserver.ubuntu.com --recv-keys 3E80CA1A8B89F69CBA57D98A76A5EF9054449A5C
gpg --verify archlinux-2026.12.01-x86_64.iso.sig archlinux-2026.12.01-x86_64.iso
```

`scripts/wsl/01-download-arch.sh` and `scripts/wsl/00-install-host-tools.sh` record
the helper steps used to prepare the WSL host, and the build chroot was populated
from the verified official ISO bootstrap and `pacman` with the `archiso`, `grub`,
`freetype2`, `ttf-dejavu`, `terminus-font` and `tzdata` packages. Mutating hosts
(Ubuntu/Debian/Fedora) can use the same approach with any Arch bootstrap/rootfs;
the build script itself only needs a root-owned Arch chroot with `mkarchiso`.

## 2. One-command build

From the repository root inside WSL/Linux:

```bash
sudo bash scripts/build-iso.sh
```

Environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `CORESEC_ARCHROOT` | `/opt/coresec/archroot` | Arch build chroot |
| `CORESEC_BUILD_LOG` | `/opt/coresec/build-iso.log` | mkarchiso log path (host path) |
| `CORESEC_KERNEL_PARAMS` | *(empty)* | Extra live kernel parameters for test builds (e.g. `console=tty0 console=ttyS0,115200` for automated serial console testing) |

The script (`set -Eeuo pipefail`):

1. **Prepares the chroot** — bind-mounts `/proc`, `/sys`, `/dev`, `/run` into the
   build chroot if not already mounted, copies `/etc/resolv.conf` if needed.
2. **Resets the work/profile** — cleans everything under
   `/opt/coresec/work` except the profile directory, copies `archiso/profile/`
   into it and replaces `grub/theme/` with `themes/grub/coresec/`.
3. **Stages the CoreSec payload into `airootfs/`**:
   * branding (`branding/derived/` → `/usr/share/coresec/branding` and
     `/etc/coresec/branding`), app icons, nine CoreSec applications into
     `/usr/share/coresec/applications/`;
   * wrappers in `/usr/bin/coresec-*`, helpers in `/usr/local/bin/`
     (`coresec-live-init`, `coresec-install-core`, `coresec-first-run`);
   * desktop entries into `/usr/share/applications/`;
   * CoreSec icon/cursor theme into `/usr/share/icons/CoreSec`;
   * Inter, Space Grotesk, JetBrains Mono (+ OFL texts) into
     `/usr/share/fonts/coresec/`, original wallpapers into
     `/usr/share/backgrounds/coresec/` and `/usr/share/wallpapers/CoreSec/`;
   * Plasma colour schemes, look-and-feel theme, layout template, launcher applet,
     dynamic wallpaper plugin, SDDM theme, Konsole profile/colours and GRUB theme
     into their standard system paths;
   * shell configuration, skel defaults, autostart entry, symlinks and icons;
   * documentation into `/usr/share/doc/coresec-os/`.
4. **Handles package-owned `/etc` files safely** — `/etc/hosts`, `/etc/issue`,
   `/etc/bash.bashrc`, `/etc/default/grub`, `/etc/os-release` and
   `/usr/lib/os-release` are owned by packages (`filesystem`, `bash`, `grub`) and
   would be rejected by pacman as file conflicts if placed in `airootfs` before
   pacstrap. They are staged under `/etc/coresec/overrides/` and applied by
   `customize_airootfs.sh` after packages are installed, then removed.
5. **Runs mkarchiso** inside the chroot:
   `mkarchiso -v -w /opt/coresec/work -o /opt/coresec/out /opt/coresec/work/profile`
   (output is tee'd to the build log). `mkarchiso` pacstraps the 800+ package
   closure of `packages.x86_64`, runs `customize_airootfs.sh`, builds the squashfs
   with zstd level 10, sets up Syslinux (BIOS) and GRUB (UEFI + mixed BIOS/UEFI
   EFI boot image), and creates the hybrid ISO.
6. **Publishes artifacts** — copies `coresec-1.0-x86_64.iso`, its `.sha256`,
   `coresec-1.0-pkglist.x86_64.txt` and `build-iso.log` into `build/`.

## 3. Output artifacts (`build/`)

| File | Description |
|---|---|
| `coresec-1.0-x86_64.iso` | Hybrid BIOS + UEFI live/install ISO |
| `coresec-1.0-x86_64.iso.sha256` | SHA-256 checksum |
| `coresec-1.0-pkglist.x86_64.txt` | Exact installed package list with versions |
| `build-iso.log` | Full mkarchiso + customize log of the published build |
| `verification.txt` | VM test + checksum summary produced after verification |

## 4. archiso profile details

* `archiso/profile/profiledef.sh`:
  * `iso_name="coresec"`, `iso_label="CORESEC_LINUX_1_0"`, `iso_version="1.0"`,
    `install_dir="coresec"`;
  * `bootmodes=('bios.syslinux' 'uefi.grub')`;
  * `airootfs_image_type="squashfs"`, `zstd -Xcompression-level 10`;
  * `file_permissions` locks down `/etc/sudoers.d/10-coresec-live` (0440),
    `/root` (0750), helpers and wrappers (0755).
* `archiso/profile/packages.x86_64`: base, kernel, firmware/ucode, storage tools,
  GRUB/efibootmgr/os-prober, networking (NetworkManager, wpa_supplicant, wireless-regdb),
  Bluetooth/BlueZ, PipeWire/WirePlumber, power/udisks, KDE Plasma (`plasma-meta`),
  SDDM, Konsole, Dolphin, Firefox, Noto/DejaVu fonts, Python + PyQt6 + psutil,
  zsh with syntax-highlighting/autosuggestions. Full list is authoritative in the file.
* `archiso/profile/airootfs/etc/mkinitcpio.conf.d/archiso.conf`: archiso hooks
  needed to locate and mount the ISO (`archiso`, `archiso_loop_mnt`, block,
  filesystems, keyboard). PXE hooks are intentionally omitted for local-medium
  builds so no unused PXE helpers are required.
* `archiso/profile/airootfs/root/customize_airootfs.sh` (runs in the chroot):
  applies the package-owned `/etc` overrides; ensures desktop groups; generates
  `en_US.UTF-8`; creates the SDDM greeter system user/dirs; creates live user
  `coresec` (uid 1000, zsh, wheel etc., password `coresec`); seeds `/home/coresec`;
  creates runtime directories; refreshes desktop/icon/font/mime caches.
* `archiso/profile/airootfs/etc/sddm.conf.d/10-coresec-live.conf` + `00-coresec-theme.conf`:
  CoreSec theme, autologin `coresec` into `plasma`, live only.
* `archiso/profile/airootfs/etc/sudoers.d/10-coresec-live`: live-only NOPASSWD for
  `coresec`; never copied to an installed system.
* `coresec-live-init` also writes a safe live `powerdevilrc` (no auto-suspend,
  dimming, blanking or locking), removes any legacy Plasma 5 power profile, and
  runs `coresec-effects --auto` before SDDM so virtual machines/software
  rendering start directly in the static Performance profile.
* `/etc/systemd/system/coresec-live-init.service` + `multi-user.target.wants` symlink,
  `display-manager.service -> sddm.service`, `default.target -> graphical.target`.

## 5. Boot configuration

* **GRUB (UEFI + mixed mode)**: `archiso/profile/grub/grub.cfg` loads the five
  theme `.pf2` fonts with quoted paths, sets `gfxmode=1920x1080,1280x800,1024x768,auto`,
  then `set theme=($root)/boot/grub/theme/theme.txt`. Entries: Live Desktop,
  Copy to RAM (`toram`), screen reader (`accessibility=on`), UEFI Shell (if present),
  UEFI Firmware Settings, shutdown, reboot. `timeout=10`, default `coresec`.
* **Syslinux (BIOS)**: `archiso/profile/syslinux/archiso_head.cfg` uses
  `vesamenu.c32` with `splash.png` and the violet/neon palette, followed by
  `archiso_sys.cfg`, `archiso_sys-linux.cfg`, `archiso_tail.cfg`.
* Kernel/initramfs live under `/coresec/boot/x86_64/` on the ISO; rootfs at
  `/coresec/x86_64/airootfs.sfs`.

## 6. Reproducibility, caching and troubleshooting

* **Package cache**: `mkarchiso` uses the chroot's
  `/var/cache/pacman/pkg`. First build downloads the closure; subsequent builds
  reuse cached packages and are much faster.
* **Rolling release**: Arch mirrors change continuously. To reproduce the exact
  1.0 package set, install from the archived package versions listed in
  `build/coresec-1.0-pkglist.x86_64.txt` (e.g. from the Arch Linux Archive) or
  simply use the shipped ISO. The build script itself is fully versioned in this
  repository.
* **File conflicts from `/etc`**: if pacstrap fails with
  `filesystem: /... exists in filesystem`, a package-owned file was staged
  directly. Keep package-owned files in the `/etc/coresec/overrides/` mechanism.
* **Release vs test builds**: `CORESEC_KERNEL_PARAMS` is empty for release
  builds. Only add `console=tty0 console=ttyS0,115200` (and similar) for test
  builds. Never commit debug flags such as `systemd.log_level=debug`,
  `systemd.show_status=1` or `rd.udev.log_priority=7` into
  `archiso/profile/grub/grub.cfg` or the Syslinux configs: they flood the serial
  console and slow boot.
* **Power configuration**: ship only Plasma 6 `powerdevilrc` in
  `configuration/skel/.config/`. Do not add a Plasma 5
  `powermanagementprofilesrc`; PowerDevil 6 migrates its millisecond-era idle
  values and can auto-suspend a VM seconds after login. `coresec-live-init` also
  removes any stale `powermanagementprofilesrc` from the live home directory.
* **initramfs warnings**: warnings about missing GPU firmware are normal on Arch
  (`linux-firmware` split). Errors about `ipconfig`, `nbd-client` or `nfsmount`
  mean the PXE hooks are enabled in the live initramfs drop-in; remove the
  `archiso_pxe_*` hooks (already done in this repository) or add
  `mkinitcpio-nfs-utils` and `nbd` to `packages.x86_64`.
* **Package list not copied**: mkarchiso writes the package list under
  `work/iso/coresec/pkglist.x86_64.txt`; the build script copies it to
  `build/coresec-1.0-pkglist.x86_64.txt`.
* **Chroot mounts lingering**: `mount | grep /opt/coresec/archroot` lists active
  bind mounts; unmount before moving the chroot.

## 7. Manual rebuild of only the profile

```bash
sudo chroot /opt/coresec/archroot /usr/bin/env -i \
  HOME=/root TERM=xterm PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C \
  mkarchiso -v -w /opt/coresec/work -o /opt/coresec/out /opt/coresec/work/profile
```

The automated wrapper is preferred because it re-stages `airootfs` from the
version-controlled project files every time.
