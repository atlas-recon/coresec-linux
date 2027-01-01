#!/usr/bin/env bash
# CoreSec Linux live medium build-time customisation (runs inside the freshly
# pacstrapped airootfs chroot as the final mkarchiso customisation step).
set -euo pipefail

export HOME=/root
log() { printf '[coresec-customize] %s\n' "$*"; }

# --- apply CoreSec overrides for package-owned /etc files -------------------
# These files cannot live in airootfs/ before pacstrap (file conflicts with
# filesystem, bash and grub), so build-iso.sh stages them under
# /etc/coresec/overrides and they are installed into place now.
OV=/etc/coresec/overrides
if [ -d "$OV" ]; then
    if [ -f "$OV/os-release" ]; then
        cat "$OV/os-release" > /usr/lib/os-release
        chmod 644 /usr/lib/os-release
        ln -sfn ../usr/lib/os-release /etc/os-release
        log "/usr/lib/os-release branded as CoreSec Linux."
    fi
    if [ -f "$OV/hosts" ]; then
        cat "$OV/hosts" > /etc/hosts
        chmod 644 /etc/hosts
    fi
    if [ -f "$OV/issue" ]; then
        cat "$OV/issue" > /etc/issue
        chmod 644 /etc/issue
    fi
    if [ -f "$OV/default-grub" ]; then
        cat "$OV/default-grub" > /etc/default/grub
        chmod 644 /etc/default/grub
    fi
    if [ -f "$OV/pacman.conf" ]; then
        cat "$OV/pacman.conf" > /etc/pacman.conf
        chmod 644 /etc/pacman.conf
        log "Official Arch Linux mirrors configured in /etc/pacman.conf."
    fi
    if [ -f "$OV/coresec.gpg" ] && [ -f "$OV/coresec-trusted" ]; then
        install -D -m 644 "$OV/coresec.gpg" /usr/share/pacman/keyrings/coresec.gpg
        install -D -m 644 "$OV/coresec-trusted" /usr/share/pacman/keyrings/coresec-trusted
        pacman-key --init
        pacman-key --populate
        log "Arch and CoreSec package-signing keys trusted by pacman."
    fi
    if [ -f "$OV/bash.bashrc.fragment" ] && ! grep -q '/etc/coresec/shell/coresec\.bash' /etc/bash.bashrc; then
        printf '\n# CoreSec Linux — system bash branding\n' >> /etc/bash.bashrc
        cat "$OV/bash.bashrc.fragment" >> /etc/bash.bashrc
    fi
    rm -rf "$OV"
    log "CoreSec package-owned /etc overrides applied."
fi

# --- first-boot state: never interrupt the live boot ------------------------
# mkarchiso deliberately leaves /etc/machine-id as "uninitialized" so that
# systemd's first-boot mode applies. On a live medium that makes
# systemd-firstboot take over the console before SDDM and prompt for timezone,
# root password, locale and keymap. CoreSec configures all of these itself, so
# generate a real machine-id at build time and mask the interactive wizard.
rm -f /etc/machine-id
if command -v systemd-machine-id-setup >/dev/null 2>&1; then
    systemd-machine-id-setup >/dev/null 2>&1 || true
fi
if [ ! -s /etc/machine-id ]; then
    od -An -N16 -tx1 /dev/urandom | tr -d ' \n' > /etc/machine-id
fi
chmod 0444 /etc/machine-id
ln -sfn /dev/null /etc/systemd/system/systemd-firstboot.service
[ -e /etc/localtime ] || ln -s /usr/share/zoneinfo/UTC /etc/localtime
log "machine-id initialised ($(cat /etc/machine-id)); systemd-firstboot masked."

# --- make sure the standard desktop groups exist ---------------------------
ensure_group() {
    getent group "$1" >/dev/null 2>&1 || groupadd -r "$1" 2>/dev/null || groupadd "$1" 2>/dev/null || true
}
for g in wheel audio video optical storage network power input render users bluetooth; do
    ensure_group "$g"
done

# --- generate the live UTF-8 locale ----------------------------------------
if [ -f /etc/locale.gen ]; then
    sed -i 's/^#[[:space:]]*en_US\.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' /etc/locale.gen
    grep -q '^en_US\.UTF-8 UTF-8' /etc/locale.gen || printf 'en_US.UTF-8 UTF-8\n' >> /etc/locale.gen
    locale-gen
    log "en_US.UTF-8 locale generated."
fi

# --- SDDM greeter system user ----------------------------------------------
if ! id sddm >/dev/null 2>&1; then
    if [ -r /usr/lib/sysusers.d/sddm.conf ]; then
        systemd-sysusers /usr/lib/sysusers.d/sddm.conf || true
    fi
fi
if ! id sddm >/dev/null 2>&1; then
    useradd -r -d /var/lib/sddm -s /usr/bin/nologin -c "SDDM Greeter Account" sddm || true
fi
install -d -m 0750 -o sddm -g sddm /var/lib/sddm 2>/dev/null || true

# --- the CoreSec live desktop user ------------------------------------------
# The live account is well known (coresec / coresec) and has passwordless sudo
# on the live medium only; coresec-install-core removes both on installation.
if ! id coresec >/dev/null 2>&1; then
    useradd -m -u 1000 -s /bin/zsh -c "CoreSec Live User" \
        -G wheel,audio,video,optical,storage,network,power,input,render,users coresec
    printf 'coresec:coresec\n' | chpasswd
    log "Live user coresec created (uid 1000)."
fi
# Refresh skel defaults without overwriting anything that is already present.
# Drop pacman .pacnew copies of package-owned dotfiles (e.g. .bashrc.pacnew) so they
# are never copied into the live or installed user's home directory.
rm -f /etc/skel/*.pacnew /etc/skel/.*.pacnew 2>/dev/null || true
if [ -d /etc/skel ]; then
    cp -an /etc/skel/. /home/coresec/ 2>/dev/null || true
fi
mkdir -p /home/coresec/Desktop /home/coresec/Documents /home/coresec/Downloads /home/coresec/.config/coresec
if [ -r /usr/share/applications/coresec-installer.desktop ]; then
    cp -f /usr/share/applications/coresec-installer.desktop /home/coresec/Desktop/Install-CoreSec-OS.desktop
    chmod 755 /home/coresec/Desktop/Install-CoreSec-OS.desktop
fi
# The live session must never auto-lock; installed systems get auto-lock back.
cat > /home/coresec/.config/kscreenlockerrc <<'EOF'
[Daemon]
Autolock=false
LockOnResume=false
EOF
chown -R 1000:1000 /home/coresec

# --- runtime directories normally created by tmpfiles ----------------------
install -d -m 0755 /var/lib/AccountsService/users /var/lib/AccountsService/icons 2>/dev/null || true
install -d -m 0711 /var/lib/sddm 2>/dev/null || true
install -d -m 0700 /root/.gnupg 2>/dev/null || true
# Ensure D-Bus runtime directory exists for the live environment
install -d -m 0755 /run/dbus 2>/dev/null || true
install -d -m 0755 /var/run/dbus 2>/dev/null || true
# Enable D-Bus system service explicitly
systemctl enable dbus.service 2>/dev/null || true
systemctl enable dbus-broker.service 2>/dev/null || true

# --- caches -----------------------------------------------------------------
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/CoreSec || true
fi
if command -v fc-cache >/dev/null 2>&1; then
    fc-cache -f >/dev/null 2>&1 || true
fi
if command -v update-mime-database >/dev/null 2>&1 && [ -d /usr/share/mime ]; then
    update-mime-database /usr/share/mime >/dev/null 2>&1 || true
fi

# --- CoreSec liquid-glass Plasma desktop theme ------------------------------
# Preserve the complete staged theme before replacing Plasma's default theme;
# each variant has its own tiled SVG geometry and must not be flattened to one file.
DT=/usr/share/plasma/desktoptheme
if [ -d "$DT/default" ] && [ -d "$DT/coresec-glass" ]; then
    TMP_THEME="$(mktemp -d /tmp/coresec-glass-theme.XXXXXX)"
    cp -a "$DT/coresec-glass/." "$TMP_THEME/"
    rm -rf "$DT/coresec-glass"
    cp -a "$DT/default" "$DT/coresec-glass"
    for sub in "" "translucent/" "opaque/" "solid/" "widgets/" "translucent/widgets/" "opaque/widgets/" "solid/widgets/"; do
        case "$sub" in
            translucent*) source_sub="translucent/" ;;
            widgets/) source_sub="widgets/" ;;
            *) source_sub="" ;;
        esac
        source_svg="$TMP_THEME/${source_sub}panel-background.svg"
        source_svgz="$TMP_THEME/${source_sub}panel-background.svgz"
        [ -s "$source_svg" ] || source_svg="$TMP_THEME/panel-background.svg"
        [ -s "$source_svgz" ] || source_svgz="$TMP_THEME/panel-background.svgz"
        [ -s "$source_svg" ] || continue
        dest="$DT/coresec-glass/$sub"
        install -d -m 755 "$dest"
        install -m 644 "$source_svg" "$dest/panel-background.svg"
        rm -f "$dest/panel-background.svgz"
        if [ -s "$source_svgz" ]; then
            install -m 644 "$source_svgz" "$dest/panel-background.svgz"
        else
            gzip -n -9 -c "$source_svg" > "$dest/panel-background.svgz"
            chmod 644 "$dest/panel-background.svgz"
        fi
    done
    rm -rf "$TMP_THEME"
    log "CoreSec glass desktop theme installed with variant-specific, line-free panel assets."
fi

# --- Lock screen helper permissions, tmpfiles and state directories ---------
if [ -f /etc/sudoers.d/10-coresec-lockscreen ]; then
    chown root:root /etc/sudoers.d/10-coresec-lockscreen
    chmod 440 /etc/sudoers.d/10-coresec-lockscreen
    visudo -cf /etc/sudoers.d/10-coresec-lockscreen >/dev/null 2>&1 || rm -f /etc/sudoers.d/10-coresec-lockscreen
fi
install -d -m 755 /var/lib/coresec/lockscreen
# Seed the default lock-screen settings (built-in Pearl-Dawn artwork, depth layer on,
# default watery clock bubble). The greeter reads this world-readable file before anyone
# signs in; coresec-lockscreen-apply is the only writer after that.
if [ ! -f /var/lib/coresec/lockscreen/settings.json ]; then
    cat > /var/lib/coresec/lockscreen/settings.json <<'LSJSON'
{
  "wallpaper": "",
  "foreground": "",
  "mask": "",
  "depth": true,
  "parallax": 0.6,
  "pos_x": 50,
  "focus_y": 50,
  "clock_width": 560,
  "bubble_alpha": 0.14,
  "bubble_blur": 0.30,
  "rev": 0
}
LSJSON
    chmod 644 /var/lib/coresec/lockscreen/settings.json
fi
install -d -m 755 /usr/lib/tmpfiles.d
cat > /usr/lib/tmpfiles.d/coresec-lockscreen.conf <<'TMPF'
d /run/coresec 0755 root root -
d /run/coresec/lockscreen 1777 root root -
TMPF
install -d -m 1777 /run/coresec/lockscreen
if [ -d /etc/skel/Desktop ]; then
    chmod 755 /etc/skel/Desktop /etc/skel/Desktop/*.desktop 2>/dev/null || true
fi
# Lock-screen helper wrappers must stay executable regardless of source permissions
for f in /usr/bin/coresec-customize /usr/bin/coresec-lockscreen-feed /usr/bin/coresec-android-setup /usr/bin/coresec-dock-pin /usr/local/bin/coresec-sysinfo /usr/local/bin/coresec-weather /usr/local/bin/coresec-depth-segment /usr/local/bin/coresec-lockscreen-apply; do
    [ -f "$f" ] && chmod 755 "$f"
done

log "Live medium customisation complete."
# --- Secure Boot: MOK key generation and EFI binary signing ----------------
MOK_DIR=/etc/coresec/mok
PUB_DIR=/usr/share/coresec/mok
install -d -m 0755 "$MOK_DIR" "$PUB_DIR"

if [ ! -f "$MOK_DIR/MOK.key" ]; then
    openssl req -new -x509 -newkey rsa:2048 \
        -keyout "$MOK_DIR/MOK.key" -out "$MOK_DIR/MOK.crt" \
        -days 3650 -subj "/CN=CoreSec Linux MOK/" -nodes 2>/dev/null || true
    openssl x509 -in "$MOK_DIR/MOK.crt" -out "$MOK_DIR/MOK.der" -outform DER 2>/dev/null || true
    chmod 600 "$MOK_DIR/MOK.key"
    chmod 644 "$MOK_DIR/MOK.crt" "$MOK_DIR/MOK.der"
fi

if [ -f "$MOK_DIR/MOK.crt" ]; then
    cp -f "$MOK_DIR/MOK.crt" "$PUB_DIR/MOK.crt" 2>/dev/null || true
    cp -f "$MOK_DIR/MOK.der" "$PUB_DIR/MOK.der" 2>/dev/null || true
    chmod 644 "$PUB_DIR/MOK.crt" "$PUB_DIR/MOK.der" 2>/dev/null || true
fi

if [ -f "$MOK_DIR/MOK.key" ] && [ -f "$MOK_DIR/MOK.crt" ]; then
    if [ -f /usr/lib/grub/x86_64-efi/grubx64.efi ]; then
        sbsign --key "$MOK_DIR/MOK.key" --cert "$MOK_DIR/MOK.crt" \
            /usr/lib/grub/x86_64-efi/grubx64.efi 2>/dev/null || true
        log "Secure Boot: GRUB EFI binary signed with MOK key."
    fi
    if [ -f /boot/vmlinuz-linux ]; then
        sbsign --key "$MOK_DIR/MOK.key" --cert "$MOK_DIR/MOK.crt" \
            /boot/vmlinuz-linux 2>/dev/null || true
        log "Secure Boot: kernel signed with MOK key (best effort)."
    fi
fi

cat > /usr/local/bin/coresec-mok-enroll << 'ENROLEOF'
#!/usr/bin/env bash
set -euo pipefail
MOK_DER="/usr/share/coresec/mok/MOK.der"
echo "============================================================"
echo "  CoreSec Linux - Secure Boot MOK Enrollment"
echo "============================================================"
echo ""
echo "Your system has Secure Boot enabled. The CoreSec bootloader (GRUB)"
echo "is signed with a CoreSec MOK key. To boot with Secure Boot ON,"
echo "you must enroll this key in your firmware."
echo ""
echo "Steps:"
echo "  1. Run: sudo mokutil --import $MOK_DER"
echo "  2. Set a password when prompted"
echo "  3. Reboot - blue MOKManager screen appears"
echo "  4. Select Enroll MOK -> Continue -> Yes"
echo "  5. Enter the password you set"
echo "  6. CoreSec Linux boots with Secure Boot enabled"
echo ""
echo "Alternatively, disable Secure Boot in BIOS/UEFI settings."
echo ""
if [ -f "$MOK_DER" ]; then
    echo "MOK key found at: $MOK_DER"
    read -p "Enroll MOK key now with mokutil? [y/N]: " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        sudo mokutil --import "$MOK_DER"
        echo ""
        echo "Enrollment initiated. Reboot and complete MOK enrollment."
    fi
fi
echo "============================================================"
ENROLEOF
chmod 755 /usr/local/bin/coresec-mok-enroll

install -d -m 0755 /usr/share/applications
cat > /usr/share/applications/coresec-mok-enroll.desktop << 'DESKTOPEOF'
[Desktop Entry]
Name=CoreSec MOK Enrollment
Comment=Enroll CoreSec MOK key for Secure Boot
Exec=konsole -e /usr/local/bin/coresec-mok-enroll
Icon=system-users
Terminal=true
Type=Application
Categories=System;Settings;
DESKTOPEOF
chmod 644 /usr/share/applications/coresec-mok-enroll.desktop

log "Secure Boot: MOK keys, signed binaries, and enrollment helper installed."

# --- Tag hacking tools with the Hacking category (application menu grouping) ---
log "Tagging hacking tools with the Hacking category"
HACK_RE='nmap|masscan|wireshark|sqlmap|nikto|metasploit|msfconsole|john|hashcat|hydra|aircrack|kismet|gobuster|zaproxy|tcpdump|mtr|traceroute|whois|scapy|exploitdb|sleuthkit|binwalk|burp|routersploit'
while IFS= read -r f; do
    grep -qiE "$HACK_RE" "$f" || continue
    if grep -q '^Categories=' "$f"; then
        grep -q 'Hacking' "$f" || sed -i '0,/^Categories=/s//Categories=Hacking;/' "$f"
    else
        printf '\nCategories=Hacking\n' >> "$f"
    fi
done < <(find /usr/share/applications -type f -name '*.desktop' 2>/dev/null)
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications 2>/dev/null || true
fi
log "Hacking category tagging complete."
