#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=/opt/coresec/release
[ -d "$ROOT" ] || { echo "CoreSec release payload not found: $ROOT" >&2; exit 1; }

sync_tree() {
    local source="$1" destination="$2"
    [ -d "$source" ] || return 0
    install -d -m 755 "$destination"
    rsync -a --delete --exclude='__pycache__' --exclude='*.pyc' "$source/" "$destination/"
}

sync_tree "$ROOT/branding/derived" /usr/share/coresec/branding
sync_tree "$ROOT/branding/derived" /etc/coresec/branding
install -d -m 755 /usr/share/coresec/app-icons
rsync -a --delete --include='*.png' --exclude='*' "$ROOT/applications/icons/" /usr/share/coresec/app-icons/

install -d -m 755 /usr/share/coresec/applications
for source in "$ROOT"/applications/*/; do
    [ -d "$source" ] || continue
    case "$(basename "$source")" in
        icons|installer) continue ;;
    esac
    sync_tree "$source" "/usr/share/coresec/applications/$(basename "$source")"
done
: > /usr/share/coresec/applications/corelib/__init__.py
find /usr/share/coresec/applications -type d -exec chmod 755 {} +
find /usr/share/coresec/applications -type f -exec chmod 644 {} +

install -d -m 755 /usr/bin /usr/local/bin
for source in "$ROOT"/configuration/bin/*; do
    [ -f "$source" ] || continue
    [ "$(basename "$source")" = coresec-installer ] && continue
    install -m 755 "$source" "/usr/bin/$(basename "$source")"
done
for source in "$ROOT"/configuration/local-bin/*; do
    [ -f "$source" ] || continue
    [ "$(basename "$source")" = coresec-install-core ] && continue
    install -m 755 "$source" "/usr/local/bin/$(basename "$source")"
done
install -Dm755 "$ROOT/applications/glass/coresec_glass.py" /opt/coresec-glass/coresec_glass.py
install -d -m 755 /usr/share/applications
for source in "$ROOT"/configuration/applications/*.desktop; do
    [ -f "$source" ] || continue
    [ "$(basename "$source")" = coresec-installer.desktop ] && continue
    install -m 644 "$source" /usr/share/applications/
done

sync_tree "$ROOT/icons/CoreSec" /usr/share/icons/CoreSec
install -d -m 755 /usr/share/fonts/coresec /usr/share/backgrounds/coresec /usr/share/wallpapers/CoreSec
install -m 644 "$ROOT"/branding/fonts/Inter.ttf "$ROOT"/branding/fonts/JetBrainsMono.ttf \
    "$ROOT"/branding/fonts/SpaceGrotesk.ttf "$ROOT"/branding/fonts/OFL-Inter.txt \
    "$ROOT"/branding/fonts/OFL-JetBrainsMono.txt "$ROOT"/branding/fonts/OFL-SpaceGrotesk.txt \
    /usr/share/fonts/coresec/
rsync -a --delete --delete-excluded --include='coresec-landscape.jpg' --include='coresec-lock*' --exclude='*' \
    "$ROOT/wallpapers/static/" /usr/share/backgrounds/coresec/
rsync -a --delete --delete-excluded --include='coresec-landscape.jpg' --exclude='*' \
    "$ROOT/wallpapers/static/" /usr/share/wallpapers/CoreSec/
install -Dm644 "$ROOT/configuration/browser/firefox-policies.json" \
    /usr/lib/firefox/distribution/policies.json
install -Dm644 "$ROOT/configuration/browser/chromium-policies.json" \
    /etc/chromium/policies/managed/coresec-video.json
install -Dm644 "$ROOT/configuration/browser/chromium-policies.json" \
    /etc/opt/chrome/policies/managed/coresec-video.json
install -Dm644 "$ROOT/configuration/browser/chromium-policies.json" \
    /etc/brave/policies/managed/coresec-video.json

sync_tree "$ROOT/themes/plasma/look-and-feel/org.coresec.aurora" /usr/share/plasma/look-and-feel/org.coresec.aurora
sync_tree "$ROOT/themes/plasma/layout-templates/org.coresec.aurora.desktop" /usr/share/plasma/layout-templates/org.coresec.aurora.desktop
for source in "$ROOT"/themes/plasma/plasmoids/org.coresec.*/; do
    [ -d "$source" ] || continue
    sync_tree "$source" "/usr/share/plasma/plasmoids/$(basename "$source")"
done
sync_tree "$ROOT/themes/plasma/desktoptheme/coresec-glass" /usr/share/plasma/desktoptheme/coresec-glass
sync_tree "$ROOT/themes/plasma/wallpapers/org.coresec.dynamic" /usr/share/plasma/wallpapers/org.coresec.dynamic
sync_tree "$ROOT/themes/sddm/coresec" /usr/share/sddm/themes/coresec
install -d -m 755 /usr/share/color-schemes /usr/share/konsole /usr/share/grub/themes
install -m 644 "$ROOT"/themes/plasma/color-schemes/*.colors /usr/share/color-schemes/
install -m 644 "$ROOT/themes/konsole/CoreSec.profile" "$ROOT/themes/konsole/CoreSec.colorscheme" /usr/share/konsole/
sync_tree "$ROOT/themes/grub/coresec" /usr/share/grub/themes/coresec

install -D -m 644 "$ROOT/packaging/signing/coresec.gpg" /usr/share/pacman/keyrings/coresec.gpg
install -D -m 644 "$ROOT/packaging/signing/coresec-trusted" /usr/share/pacman/keyrings/coresec-trusted
pacman-key --populate coresec

sync_tree "$ROOT/configuration/shell" /etc/coresec/shell
install -m 755 /etc/coresec/shell/coresec-welcome /etc/coresec/shell/coresec-info
sync_tree "$ROOT/configuration/skel" /etc/skel
install -d -m 755 /etc/xdg/autostart
install -m 644 "$ROOT/configuration/etc/xdg/autostart-coresec-welcome.desktop" /etc/xdg/autostart/coresec-welcome.desktop
install -m 644 "$ROOT/configuration/etc/xdg/autostart-coresec-glass.desktop" /etc/xdg/autostart/coresec-glass.desktop

install -d -m 755 /usr/share/doc/coresec-os
rsync -a --delete --exclude='html' "$ROOT/documentation/" /usr/share/doc/coresec-os/
command -v fc-cache >/dev/null 2>&1 && fc-cache -f /usr/share/fonts/coresec >/dev/null 2>&1 || true
sync
printf 'CoreSec release %s deployed successfully. Log out and back in to reload Plasma assets.\n' \
    "$(sed -n 's/^pkgver=//p' "$ROOT/packaging/coresec-release/PKGBUILD" | head -n1)"
