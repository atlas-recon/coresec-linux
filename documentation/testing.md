# CoreSec Linux 1.0 “Aurora” — Testing Guide

This document describes how CoreSec Linux is tested in virtual machines, what
the automated harness covers, and what a tester should verify manually. Only
tests that were actually executed are reported in
[`verification.md`](verification.md).

> **Safety:** every test in this guide uses disposable virtual disks under the
> VM work directory. Never point `tests/vm/vm.sh` or the ISO at a physical disk.

## 1. Test matrix

| Area | What is checked | How |
|---|---|---|
| Artifact integrity | ISO boots only when SHA-256 matches `.sha256` | `sha256sum -c build/coresec-1.0-x86_64.iso.sha256` |
| UEFI boot | OVMF → GRUB themed menu → live kernel → SDDM autologin → Plasma desktop | `tests/vm/vm.sh` + QMP screenshots |
| BIOS boot | SeaBIOS → Syslinux menu → same live desktop | `tests/vm/vm.sh` (BIOS mode) |
| Boot diagnostics | No failed systemd units, no kernel oops, no suspend during idle | serial console + `journalctl -b` |
| Desktop liveness | Panel, desktop icons, wallpaper rendered; no black screen | QMP `screendump` |
| Idle stability | Guest stays responsive for several minutes; no suspend / logout | serial console + `journalctl -f` |
| Idle resources | `kwin_wayland`, `plasmashell`, `Xorg` greeter CPU usage | `top -b -n2`, `ps` over serial |
| CoreSec apps | Monitor, Network, Update, Theme, Effects, Settings, Welcome, Terminal, Files launch without tracebacks | serial + `ps` + screenshots |
| Installer (optional) | `coresec-install-core` completes to a bootable qcow2 disk | VM with a blank qcow2 disk |
| Installed system (optional) | Boots installed disk to SDDM/Plasma without live-only artifacts | second VM boot from disk |

## 2. QEMU/KVM harness

`tests/vm/vm.sh` wraps QEMU/KVM with QMP, VNC and a serial log:

```bash
# Start the live ISO in UEFI mode with a disposable disk
CORESEC_ISO=build/coresec-1.0-x86_64.iso \
VM_VGA=virtio VM_SERIAL_SOCK=1 \
  bash tests/vm/vm.sh start live-uefi uefi cd /opt/coresec/vm/disks/uefi.qcow2

# Take a screenshot (QMP screendump, writes a PPM and optional PNG via qmp.py)
bash tests/vm/vm.sh shot live-uefi /tmp/live-uefi.png

# Stop and remove the VM process
bash tests/vm/vm.sh stop live-uefi
```

Useful environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `CORESEC_ISO` | staged ISO in archroot | ISO under test |
| `CORESEC_VM_ROOT` | `/opt/coresec/vm` | VM runtime directories |
| `VM_MEM` / `VM_CPUS` | `4096` / `4` | Guest RAM (MiB) and vCPUs |
| `VM_VGA` | `virtio` | `virtio`, `std`, `qxl`, or a QEMU `-vga` value |
| `VM_SERIAL_SOCK` | `0` | `1` exposes a bidirectional serial socket (`serial.sock`) |
| `VM_EXTRA` | *(empty)* | Extra QEMU arguments |

For serial-console testing, boot a test ISO built with
`CORESEC_KERNEL_PARAMS="console=tty0 console=ttyS0,115200 loglevel=4"` so the
guest prints to `ttyS0`. Production ISOs are built **without** serial console
parameters and without any `systemd.log_level=debug` / `rd.udev.log_priority=7`
debug flags.

### Interactive checks over serial + QMP

The test session logs in on the serial console as `coresec` / `coresec`
(passwordless `sudo` on the live medium) and drives the graphical session with
QMP mouse/keyboard events while capturing `screendump` screenshots:

1. Wait for the `login:` prompt on serial.
2. Log in and run `journalctl -b -p warning --no-pager`, `systemctl --failed`,
   `pgrep -af 'sddm|Xorg|kwin_wayland|plasmashell'`.
3. Take a QMP screenshot to verify the SDDM greeter and, after autologin, the
   Plasma desktop.
4. Watch `journalctl -b -f` for at least 2–3 minutes of idle time to prove the
   guest does not suspend, log out, crash or freeze.
5. Run `top -b -n2 -d2` in the guest and check that idle CPU is low on the
   Performance profile.

QMP helper (`tests/vm/qmp.py`):

```bash
python3 tests/vm/qmp.py /path/qmp.sock shot /tmp/screen.png
python3 tests/vm/qmp.py /path/qmp.sock move 640 400 --width 1280 --height 800
python3 tests/vm/qmp.py /path/qmp.sock click left
python3 tests/vm/qmp.py /path/qmp.sock key ctrl+esc
python3 tests/vm/qmp.py /path/qmp.sock quit
```

## 3. What “smooth VM boot” means

Two guest-side problems were found during VM testing and fixed; testers should
verify both stay fixed:

1. **No auto-suspend after login.** Earlier builds shipped a legacy Plasma 5
   `~/.config/powermanagementprofilesrc` with idle values in seconds-era numbers
   (e.g. `1800`). PowerDevil 6 migrates that file assuming milliseconds, turning
   it into a ~1.8 s auto-suspend, so the VM was suspended by
   `org_kde_powerde` ~2.5 s after Plasma started and appeared “frozen” (QEMU’s
   `-global ICH9-LPC.disable_s3=1` blocks the actual S3 transition, leaving the
   display stuck). CoreSec Linux now ships a native Plasma 6 `powerdevilrc` (no
   auto-suspend on AC; 900 s on battery), deletes any migrated legacy file at
   live login, and disables dimming/blanking/locking on the live medium.
   Verification: `journalctl -b | grep -E 'Reached target Sleep|System Suspend'`
   must return nothing, and `powerdevil` must not log a suspend request.
2. **No software-rendered animation load.** VMs and GPUs without a real render
   node run the **Performance** visual-effects profile automatically
   (`coresec-effects --auto`), which switches to a static wallpaper, disables
   blur/contrast and KWin transitions, turns off the animated splash, and caps
   KWin at 30 fps. It is applied during live init before SDDM and again on first
   login. Real GPUs keep **Balanced**.
3. **No splash/desktop animation freeze on llvmpipe.** The SDDM theme no longer
   runs a full-screen scale animation, and only renders a handful of letter and
   particle decorations.

## 4. Hypervisor-specific notes

* **QEMU/KVM** — recommended: `-machine q35 -cpu host -smp 4 -m 4096`, VGA
  `std`, `virtio-vga` or `qxl-vga`, `-nic user,model=virtio-net-pci`. A serial
  line such as `virt/tdx: TDX not supported by the host platform` is a harmless
  kernel capability probe and **not** a boot failure.
* **VirtualBox** — select **VBoxSVGA** as the graphics controller, or **VMSVGA
  with 3D acceleration disabled**. VMSVGA with 3D enabled on Linux 6.17+ guests
  is known to glitch/freeze; the kernel may print `Please switch to a supported
  graphics device` before falling back. The guest still boots and CoreSec
  automatically uses the Performance profile.
* **VMware / Hyper-V** — allocate at least 4 GB RAM and 4 vCPUs.
* **UEFI and BIOS** — both are supported; UEFI uses the themed GRUB menu, BIOS
  uses the Syslinux menu.
* Secure Boot is not required.

## 5. Manual smoke checklist

After boot, confirm on screen / over serial:

- [ ] Themed GRUB/Syslinux menu is readable and “Boot CoreSec Linux” is selected
      by default.
- [ ] Branded bootsplash → SDDM greeter with CoreSec background, logo and
      `CORESEC LINUX` caption → automatic login into Plasma.
- [ ] Plasma desktop shows the CoreSec static wallpaper, top panel with the
      CoreSec emblem, launcher/menu, task manager, system tray and clock.
- [ ] Clicking the panel emblem opens the CoreSec launcher/Command Center.
- [ ] `coresec-info`, `coresec-help`, `coresec-effects --print-auto` and
      `cat ~/.config/coresec/effects.conf` show the expected values.
- [ ] CoreSec apps launch: `coresec-monitor`, `coresec-network`,
      `coresec-update`, `coresec-theme`, `coresec-effects`, `coresec-settings`,
      `coresec-welcome-app`, `coresec-installer`; Dolphin and Konsole open with
      the CoreSec profile/theme.
- [ ] `systemctl --failed` is empty or only shows non-critical live-medium
      units; `journalctl -b -p warning` has no recurring crash loops.
- [ ] Leave the desktop idle for several minutes: no suspend, logout, freeze or
      rising CPU load.
- [ ] NetworkManager reports connectivity, PipeWire/audio devices exist,
      Bluetooth service is enabled, `udisks2` is running, display settings open.

## 6. Installer test (optional)

Attach a blank qcow2 disk (≥24 GiB) as a second virtio disk, boot the live ISO,
and either run `coresec-installer` and complete the wizard in the VM or run the
backend non-interactively (see [`installation.md`](installation.md) §5). After
it finishes, power off, detach the ISO, and boot the disk in UEFI and BIOS modes
to confirm the installed system reaches SDDM and Plasma with no live-only
autologin, passwordless sudo or live user.

## 7. Rebuild test-only ISO with serial console

```bash
cd /opt/coresec/project
CORESEC_KERNEL_PARAMS="console=tty0 console=ttyS0,115200 loglevel=4" \
  scripts/build-iso.sh
```

Then produce the release ISO with an empty `CORESEC_KERNEL_PARAMS` (the default)
and verify `build/coresec-1.0-x86_64.iso.sha256`.
