#!/usr/bin/env bash
# CoreSec Linux - reproducible Archiso ISO builder (run inside WSL).
# CoreSec Linux 1.0 "Aurora" ΓÇö reproducible Archiso ISO builder (run inside WSL).
#
# Stages the complete CoreSec Linux payload (branding, wallpapers, icon + cursor
# themes, Plasma look-and-feel, dynamic wallpaper, panel applet, SDDM theme,
# Konsole theme, CoreSec apps, shell experience, configs and boot theme) into
# an archiso profile and builds the hybrid BIOS + UEFI live/install ISO inside
# the Arch build chroot at /opt/coresec/archroot with mkarchiso.
#
# Usage:  scripts/build-iso.sh
# Env:    CORESEC_ARCHROOT (default /opt/coresec/archroot)
# =============================================================================
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AR="${CORESEC_ARCHROOT:-/opt/coresec/archroot}"
CHROOT_WORK="/opt/coresec/work"
CHROOT_OUT="/opt/coresec/out"
WORK="$AR$CHROOT_WORK"
OUT="$AR$CHROOT_OUT"
PROFILE="$WORK/profile"
AI="$PROFILE/airootfs"
START_TS=$(date +%s)

say()  { printf '\033[1;35m[coresec-build]\033[0m %s\n' "$*"; }
step() { printf '\n\033[1;36m== %s ==\033[0m\n' "$*"; }
die()  { printf '\033[1;31m[coresec-build] ERROR:\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run as root inside WSL (archiso build requires root)"
[ -d "$AR" ] || die "Arch build chroot not found at $AR"
[ -x "$AR/usr/bin/mkarchiso" ] || die "mkarchiso is not installed inside $AR"
[ -f "$ROOT/archiso/profile/profiledef.sh" ] || die "project layout is incomplete (archiso/profile missing)"
for tool in rsync chroot mountpoint; do
    command -v "$tool" >/dev/null 2>&1 || die "missing host tool: $tool"
done

# ---------------------------------------------------------------------------
# 1. Build chroot virtual filesystems
# ---------------------------------------------------------------------------
step "Preparing Arch build chroot"
for pair in "proc:proc" "sys:sys" "dev:dev" "run:run"; do
    d="${pair%%:*}"; t="${pair##*:}"
    target="$AR/$d"
    mkdir -p "$target"
    if ! mountpoint -q "$target" 2>/dev/null; then
        if [ "$d" = "proc" ]; then
            mount -t proc proc "$target"
        else
            mount --bind "/$t" "$target"
        fi
        say "mounted $target"
    fi
done
[ -s "$AR/etc/resolv.conf" ] || cp -L /etc/resolv.conf "$AR/etc/resolv.conf"

# ---------------------------------------------------------------------------
# 2. Clean previous output / work (keep profile directory itself)
# ---------------------------------------------------------------------------
step "Preparing work directories"
mkdir -p "$WORK" "$OUT"
find "$WORK" -mindepth 1 -maxdepth 1 ! -name profile -exec rm -rf -- {} +
rm -rf "$PROFILE"
rm -f "$OUT/coresec-"*.iso "$OUT/coresec-"*.sha256
rsync -a "$ROOT/archiso/profile/" "$PROFILE/"
# Optional extra kernel parameters for test builds (e.g. "console=tty0 console=ttyS0,115200"
# to capture the complete boot log on a VM serial port). Empty for release builds.
if [ -n "${CORESEC_KERNEL_PARAMS:-}" ]; then
    printf '\nkernel_params_x86_64="%s"\n' "$CORESEC_KERNEL_PARAMS" >> "$PROFILE/profiledef.sh"
    say "kernel params: $CORESEC_KERNEL_PARAMS"
fi
rm -rf "$PROFILE/grub/theme"
mkdir -p "$PROFILE/grub/theme"
rsync -a "$ROOT/themes/grub/coresec/" "$PROFILE/grub/theme/"

# ---------------------------------------------------------------------------
# 3. Stage the CoreSec payload into the profile's airootfs overlay
# ---------------------------------------------------------------------------
step "Staging CoreSec brand assets"
install -d -m 755 "$AI/usr/share/coresec/branding" "$AI/usr/share/coresec/app-icons"
rsync -a "$ROOT/branding/derived/" "$AI/usr/share/coresec/branding/"
rsync -a --include='*.png' --exclude='*' "$ROOT/applications/icons/" "$AI/usr/share/coresec/app-icons/"
# The applications also look in /etc/coresec/branding as a secondary location.
install -d -m 755 "$AI/etc/coresec"
rsync -a "$ROOT/branding/derived/" "$AI/etc/coresec/branding/"

step "Staging CoreSec applications"
APPS_DST="$AI/usr/share/coresec/applications"
install -d -m 755 "$APPS_DST"
for d in "$ROOT"/applications/*/; do
    name="$(basename "$d")"
    [ "$name" = "icons" ] && continue
    [ -d "$d" ] || continue
    install -d -m 755 "$APPS_DST/$name"
    rsync -a --exclude '__pycache__' --exclude '*.pyc' "$d" "$APPS_DST/$name/"
done
# Namespace marker for the shared corelib package.
: > "$APPS_DST/corelib/__init__.py"
find "$APPS_DST" -type d -exec chmod 755 {} +
find "$APPS_DST" -type f -exec chmod 644 {} +

step "Staging wrappers, desktop entries and local tools"
install -d -m 755 "$AI/usr/bin" "$AI/usr/local/bin"
for f in "$ROOT"/configuration/bin/*; do
    [ -f "$f" ] || continue
    install -m 755 "$f" "$AI/usr/bin/$(basename "$f")"
done
for f in "$ROOT"/configuration/local-bin/*; do
    [ -f "$f" ] || continue
    install -m 755 "$f" "$AI/usr/local/bin/$(basename "$f")"
done
# The installer backend ships in airootfs as well for simple manual invocation,
# and SELinux-free labels are irrelevant here.
install -m 755 "$ROOT/scripts/installer/coresec-install-core" "$AI/usr/local/bin/coresec-install-core"
install -d -m 755 "$AI/opt/coresec-glass"
install -m 755 "$ROOT/applications/glass/coresec_glass.py" "$AI/opt/coresec-glass/coresec_glass.py"
install -d -m 755 "$AI/usr/share/applications"
install -m 644 "$ROOT"/configuration/applications/*.desktop "$AI/usr/share/applications/"

step "Staging icon and cursor theme"
install -d -m 755 "$AI/usr/share/icons"
rm -rf "$AI/usr/share/icons/CoreSec"
rsync -a "$ROOT/icons/CoreSec/" "$AI/usr/share/icons/CoreSec/"
find "$AI/usr/share/icons/CoreSec" -type d -exec chmod 755 {} +
find "$AI/usr/share/icons/CoreSec" -type f -exec chmod 644 {} +

step "Staging CoreSec fonts and original wallpapers"
install -d -m 755 "$AI/usr/share/fonts/coresec" "$AI/usr/share/backgrounds/coresec"
install -m 644 "$ROOT/branding/fonts/Inter.ttf" "$ROOT/branding/fonts/JetBrainsMono.ttf" \
    "$ROOT/branding/fonts/SpaceGrotesk.ttf" "$ROOT/branding/fonts/OFL-Inter.txt" \
    "$ROOT/branding/fonts/OFL-JetBrainsMono.txt" "$ROOT/branding/fonts/OFL-SpaceGrotesk.txt" \
    "$AI/usr/share/fonts/coresec/"
install -m 644 "$ROOT/wallpapers/static/coresec-landscape.jpg" "$AI/usr/share/backgrounds/coresec/"
install -m 644 "$ROOT"/wallpapers/static/coresec-lock* "$AI/usr/share/backgrounds/coresec/"
# Expose only the selected desktop wallpaper in Plasma's wallpaper collection.
install -d -m 755 "$AI/usr/share/wallpapers/CoreSec"
install -m 644 "$ROOT/wallpapers/static/coresec-landscape.jpg" "$AI/usr/share/wallpapers/CoreSec/"

step "Staging Plasma, SDDM, Konsole and GRUB themes"
# Plasma colour schemes
install -d -m 755 "$AI/usr/share/color-schemes"
install -m 644 "$ROOT"/themes/plasma/color-schemes/*.colors "$AI/usr/share/color-schemes/"
# Global look-and-feel theme
install -d -m 755 "$AI/usr/share/plasma/look-and-feel"
rm -rf "$AI/usr/share/plasma/look-and-feel/org.coresec.aurora"
rsync -a "$ROOT/themes/plasma/look-and-feel/org.coresec.aurora/" "$AI/usr/share/plasma/look-and-feel/org.coresec.aurora/"
# Panel layout template
install -d -m 755 "$AI/usr/share/plasma/layout-templates"
rm -rf "$AI/usr/share/plasma/layout-templates/org.coresec.aurora.desktop"
rsync -a "$ROOT/themes/plasma/layout-templates/org.coresec.aurora.desktop/" \
    "$AI/usr/share/plasma/layout-templates/org.coresec.aurora.desktop/"
# CoreSec panel applets (launcher button, navigation, glass clock, status capsule, compact identity pill)
install -d -m 755 "$AI/usr/share/plasma/plasmoids"
for pd in "$ROOT"/themes/plasma/plasmoids/org.coresec.*/; do
    [ -d "$pd" ] || continue
    pn="$(basename "$pd")"
    rm -rf "$AI/usr/share/plasma/plasmoids/$pn"
    rsync -a "$pd" "$AI/usr/share/plasma/plasmoids/$pn/"
done
# CoreSec liquid-glass desktop theme (panel background + blur masks); completed from Plasma's default theme at build time
install -d -m 755 "$AI/usr/share/plasma/desktoptheme"
rm -rf "$AI/usr/share/plasma/desktoptheme/coresec-glass"
rsync -a "$ROOT/themes/plasma/desktoptheme/coresec-glass/" "$AI/usr/share/plasma/desktoptheme/coresec-glass/"

# Living dynamic wallpaper plugin
install -d -m 755 "$AI/usr/share/plasma/wallpapers"
rm -rf "$AI/usr/share/plasma/wallpapers/org.coresec.dynamic"
rsync -a "$ROOT/themes/plasma/wallpapers/org.coresec.dynamic/" \
    "$AI/usr/share/plasma/wallpapers/org.coresec.dynamic/"
# SDDM greeter theme
install -d -m 755 "$AI/usr/share/sddm/themes"
rm -rf "$AI/usr/share/sddm/themes/coresec"
rsync -a "$ROOT/themes/sddm/coresec/" "$AI/usr/share/sddm/themes/coresec/"
# Konsole profile + colourscheme (system copy and per-user skel copy)
install -d -m 755 "$AI/usr/share/konsole"
install -m 644 "$ROOT/themes/konsole/CoreSec.profile" "$ROOT/themes/konsole/CoreSec.colorscheme" "$AI/usr/share/konsole/"
# GRUB theme for installed systems (used by coresec-install-core in the target)
install -d -m 755 "$AI/usr/share/grub/themes"
rm -rf "$AI/usr/share/grub/themes/coresec"
rsync -a "$ROOT/themes/grub/coresec/" "$AI/usr/share/grub/themes/coresec/"
# Normalise permissions on theme files
for d in "$AI/usr/share/plasma" "$AI/usr/share/sddm" "$AI/usr/share/grub" "$AI/usr/share/konsole" "$AI/usr/share/backgrounds" "$AI/usr/share/wallpapers"; do
    [ -d "$d" ] || continue
    find "$d" -type d -exec chmod 755 {} +
    find "$d" -type f -exec chmod 644 {} +
done
chmod 755 "$AI/usr/share/plasma/look-and-feel/org.coresec.aurora" 2>/dev/null || true

step "Staging system configuration, skel and shell experience"
# Package-owned /etc files (hosts, issue, bash.bashrc, default/grub and
# /usr/lib/os-release) must NOT be placed in airootfs before pacstrap, or
# pacman rejects the transaction with file conflicts. They are staged as
# overrides and applied by customize_airootfs.sh after packages are installed.
OV="$AI/etc/coresec/overrides"
install -d -m 755 "$OV"
install -m 644 "$ROOT/configuration/etc/os-release" "$OV/os-release"
install -m 644 "$ROOT/configuration/etc/hosts" "$OV/hosts"
install -m 644 "$ROOT/configuration/etc/issue" "$OV/issue"
install -m 644 "$ROOT/configuration/etc/bash.bashrc" "$OV/bash.bashrc.fragment"
install -m 644 "$ROOT/configuration/etc/default/grub" "$OV/default-grub"
install -m 644 "$ROOT/configuration/etc/pacman.conf" "$OV/pacman.conf"
install -m 644 "$ROOT/packaging/signing/coresec.gpg" "$OV/coresec.gpg"
install -m 644 "$ROOT/packaging/signing/coresec-trusted" "$OV/coresec-trusted"
rsync -a --exclude '/os-release' --exclude '/hosts' --exclude '/issue' \
    --exclude '/bash.bashrc' --exclude '/default/grub' --exclude '/pacman.conf' \
    --exclude '/xdg/autostart-coresec-welcome.desktop' \
    --exclude '/xdg/autostart-coresec-glass.desktop' \
    "$ROOT/configuration/etc/" "$AI/etc/"
install -d -m 755 "$AI/etc/xdg/autostart"
install -m 644 "$ROOT/configuration/etc/xdg/autostart-coresec-welcome.desktop" \
    "$AI/etc/xdg/autostart/coresec-welcome.desktop"
# Start the CoreSec liquid-glass overlay automatically in the live desktop.
install -m 644 "$ROOT/configuration/etc/xdg/autostart-coresec-glass.desktop" \
    "$AI/etc/xdg/autostart/coresec-glass.desktop"

# Shell theme, aliases, welcome, coresec-info and ASCII logo
install -d -m 755 "$AI/etc/coresec/shell"
rsync -a "$ROOT/configuration/shell/" "$AI/etc/coresec/shell/"
find "$AI/etc/coresec/shell" -type f -exec chmod 644 {} +
chmod 755 "$AI/etc/coresec/shell/coresec-welcome" "$AI/etc/coresec/shell/coresec-info"

# Per-user defaults copied by useradd / live-init into new homes
install -d -m 755 "$AI/etc/skel"
rsync -a "$ROOT/configuration/skel/" "$AI/etc/skel/"
find "$AI/etc/skel" -type d -exec chmod 755 {} +
find "$AI/etc/skel" -type f -exec chmod 644 {} +

# Live-only sudoers rule (the installer removes it from installed systems)
install -d -m 750 "$AI/etc/sudoers.d"
install -m 440 "$ROOT/archiso/profile/airootfs/etc/sudoers.d/10-coresec-live" \
    "$AI/etc/sudoers.d/10-coresec-live"

# Fix ownership-independent permissions on /etc overrides
chmod 644 "$AI/etc/motd" "$AI/etc/locale.conf" "$AI/etc/vconsole.conf" \
    "$AI/etc/hostname" 2>/dev/null || true
chmod 644 "$AI/etc/coresec/overrides/"* 2>/dev/null || true
chmod 755 "$AI/etc/skel/Desktop" "$AI/etc/skel/Desktop/"*.desktop 2>/dev/null || true
chmod 755 "$AI/etc/skel/.config" "$AI/etc/skel/.config/coresec" "$AI/etc/skel/.local" \
    "$AI/etc/skel/.local/share" "$AI/etc/skel/.local/share/konsole" 2>/dev/null || true
chmod 644 "$AI/etc/skel/.config/"*.conf "$AI/etc/skel/.config/"*rc "$AI/etc/skel/.config/coresec/"* 2>/dev/null || true
chmod 755 "$AI/etc/coresec/shell/coresec-welcome" "$AI/etc/coresec/shell/coresec-info"

step "Staging documentation"
if [ -d "$ROOT/documentation/html" ]; then
    install -d -m 755 "$AI/usr/share/doc/coresec-os"
    rsync -a "$ROOT/documentation/html/" "$AI/usr/share/doc/coresec-os/html/"
    find "$AI/usr/share/doc/coresec-os" -type d -exec chmod 755 {} +
    find "$AI/usr/share/doc/coresec-os" -type f -exec chmod 644 {} +
elif [ -d "$ROOT/documentation" ]; then
    install -d -m 755 "$AI/usr/share/doc/coresec-os"
    rsync -a --exclude 'html' "$ROOT/documentation/" "$AI/usr/share/doc/coresec-os/"
    find "$AI/usr/share/doc/coresec-os" -type d -exec chmod 755 {} +
    find "$AI/usr/share/doc/coresec-os" -type f -exec chmod 644 {} +
fi

# Live-only files that must never be overwritten by the general config sync
install -m 644 "$ROOT/archiso/profile/airootfs/etc/sddm.conf.d/10-coresec-live.conf" \
    "$AI/etc/sddm.conf.d/10-coresec-live.conf"
install -m 644 "$ROOT/archiso/profile/airootfs/etc/mkinitcpio.conf.d/archiso.conf" \
    "$AI/etc/mkinitcpio.conf.d/archiso.conf"
install -m 644 "$ROOT/archiso/profile/airootfs/etc/coresec/live" "$AI/etc/coresec/live"
chmod 755 "$AI/root/customize_airootfs.sh"

step "Profile ready"
say "profile: $PROFILE"
say "packages: $(grep -cE '^[a-zA-Z0-9@._+-]+$' "$PROFILE/packages.x86_64")"
say "airootfs files: $(find "$AI" \( -type f -o -type l \) | wc -l)"
say "squashfs: $(grep '^airootfs_image_tool_options' "$PROFILE/profiledef.sh" || true)"

# ---------------------------------------------------------------------------
# 4. Build the ISO with mkarchiso inside the Arch chroot
# ---------------------------------------------------------------------------
step "Running mkarchiso (this takes a while; package cache is reused)"
mkdir -p "$OUT"
BUILD_LOG="${CORESEC_BUILD_LOG:-/opt/coresec/build-iso.log}"
say "build log: $BUILD_LOG"
set +e
chroot "$AR" /usr/bin/env -i \
    HOME=/root TERM=xterm PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C \
    /usr/bin/mkarchiso -v -w "$CHROOT_WORK" -o "$CHROOT_OUT" "$CHROOT_WORK/profile" \
    2>&1 | tee "$BUILD_LOG"
rc=${PIPESTATUS[0]}
set -e
if [ "$rc" -ne 0 ]; then
    die "mkarchiso failed with exit code $rc (see $BUILD_LOG)"
fi

# ---------------------------------------------------------------------------
# 5. Publish the ISO and checksum into the project build/ directory
# ---------------------------------------------------------------------------
step "Publishing ISO"
ISO_SRC="$(find "$OUT" -maxdepth 1 -name 'coresec-*.iso' -type f | sort | tail -n1)"
[ -n "$ISO_SRC" ] && [ -s "$ISO_SRC" ] || die "mkarchiso finished but no ISO was found in $OUT"
ISO_NAME="$(basename "$ISO_SRC")"
install -d -m 755 "$ROOT/build"
cp -f "$ISO_SRC" "$ROOT/build/$ISO_NAME"
( cd "$ROOT/build" && sha256sum "$ISO_NAME" > "$ISO_NAME.sha256" )
# Keep a copy of the verified package list and build log alongside build artifacts.
cp -f "$OUT"/*.txt "$ROOT/build/" 2>/dev/null || true
if [ -f "$WORK/iso/coresec/pkglist.x86_64.txt" ]; then
    cp -f "$WORK/iso/coresec/pkglist.x86_64.txt" "$ROOT/build/coresec-1.0-pkglist.x86_64.txt"
fi
cp -f "$BUILD_LOG" "$ROOT/build/build-iso.log" 2>/dev/null || true

ELAPSED=$(( $(date +%s) - START_TS ))
step "Done in $((ELAPSED / 60))m $((ELAPSED % 60))s"
ls -lh "$ROOT/build/$ISO_NAME" "$ROOT/build/$ISO_NAME.sha256"
cat "$ROOT/build/$ISO_NAME.sha256"
say "Final ISO: $ROOT/build/$ISO_NAME"
