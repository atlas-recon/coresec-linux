# Installing CoreSec Linux 1.1 “Aurora”

> **WARNING:** Whole-disk mode erases every partition on the selected disk. Use it
> only for a dedicated disk. To preserve Windows and its existing partitions, use
> the UEFI free-space option and verify the selected unallocated range. Back up
> important files before either operation. The CoreSec live user has passwordless
> sudo on the live medium only.

## 1. Boot the live medium

The ISO is a hybrid image: write it to a USB stick with `dd`/Etcher/Rufus or attach
it to a virtual machine. It boots on **UEFI** (GRUB theme, Secure Boot disabled —
Archiso is not signed) and on legacy **BIOS** (Syslinux menu).

1. Boot the medium and choose **CoreSec Linux 1.1 “Aurora” — Live Desktop** (the
   default entry boots automatically after 10 seconds).
   Optional entries: **Copy to RAM** (`toram`, needs ≥ 6 GiB RAM), and **Live
   Desktop with screen reader** (`accessibility=on`, Speakup).
2. On UEFI systems with Secure Boot, disable Secure Boot or enroll the Archiso
   certificate; the live kernel is not signed by Microsoft.
3. The live medium autologins as:

   | Field | Value |
   |---|---|
   | Username | `coresec` |
   | Password | `coresec` |
   | Session | KDE Plasma 6 (Wayland) |

   The live account has passwordless `sudo` and auto-lock disabled. These
   conveniences **do not exist on the installed system**.
4. The CoreSec Welcome window opens on first login with quick launch buttons and
   readiness checks. Close it with **Close Welcome** when ready.

## 2. Virtual machine quick start (QEMU/KVM)

```bash
qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 4096 \
  -machine q35 -device virtio-vga,xres=1440,yres=900 \
  -drive file=CoreSec-test.qcow2,if=virtio,format=qcow2 \
  -drive file=coresec-1.0-x86_64.iso,media=cdrom,readonly=on \
  -boot order=d
```

On UEFI, add OVMF pflash drives. The repository's test harness wraps these
commands: see `tests/vm/vm.sh` and `documentation/testing.md`. The installer
ignores the live CD-ROM device and only lists writable fixed/removable disk
candidates (`/dev/vda`, `/dev/sda`, …) that are not the live boot medium.

### Hypervisor notes

* **QEMU/KVM**: use `-cpu host` (or `max`), `-smp 4 -m 4096`, and a standard VGA
  such as `-vga std` / `-device virtio-vga` / `-device qxl-vga`. The Linux
  console may print `virt/tdx: TDX not supported by the host platform` when TCG
  or a non-TDX CPU is used; this is a harmless kernel probe message, not an
  error, and boot continues normally.
* **VirtualBox**: choose **VBoxSVGA** as the graphics controller. Avoid
  **VMSVGA with 3D acceleration enabled** on Linux 6.17+ guests — that
  combination is known to glitch or freeze KWin, and the virtual GPU may print
  `Please switch to a supported graphics device` before falling back to software
  rendering. **VBoxSVGA** or **VMSVGA with 3D acceleration off** both work; the
  installer automatically selects the Performance effects profile either way.
* **VMware / Hyper-V**: give the guest at least 4 GB RAM and 4 vCPUs.
* VMs and software-rendered GPUs automatically run the **Performance** visual
  effects profile (static wallpaper, no blur/transitions/animations, 30 fps
  compositor cap). See `documentation/user-guide.md` §7.
* UEFI Secure Boot is not required; boot the ISO in UEFI or BIOS mode.

## 3. Start the graphical installer

* Double-click **Install CoreSec Linux** on the live desktop (a desktop launcher is
  created by the live environment), **or**
* open the Command Center (CoreSec emblem, top-left of the panel) →
  **CoreSec Installer** / **Install CoreSec Linux**, **or**
* run in a terminal: `coresec-installer`.

The wizard has four steps:

### Step 1 — Target disk

* **Target** offers two explicit modes: **Erase entire disk** (for a dedicated
  disk only) or **Use unallocated space** (for preserving existing partitions).
* Whole-disk mode lists candidate disks with size, model and bus type. It erases
  the selected disk only after the explicit confirmation switch is enabled.
* Free-space mode is offered only when booted in UEFI and a GPT disk has an
  existing FAT EFI System Partition plus at least 20 GiB of contiguous
  unallocated space. Choose the exact free-space region; the installer creates a
  new Linux root partition there and reuses the EFI partition without formatting
  it. Existing Windows partitions and EFI files are preserved.
* The live medium and read-only devices are excluded by backend safety checks.
* Select **Continue to account →**.

### Step 2 — Account

* **Hostname** (default `coresec`)
* **Username** (default `coresec`; lowercase letters, digits, `_`, `-`; cannot be
  `root`)
* **Password** and **Repeat password** (minimum 8 characters in the GUI)
* **Root password** (minimum 8 characters; needed for recovery/admin tasks)
* **Show passwords while typing** toggles echo.
* **Continue to system →** validates the fields and shows inline messages.

### Step 3 — Regional & input settings

* **Timezone** (IANA zone, e.g. `Europe/Berlin`, `UTC`)
* **Locale** (UTF-8 locale list; only common locales are offered to keep the
  installed system light; the backend can generate any valid locale)
* **Keyboard layout** (console/XKB keymap code, e.g. `us`, `de`, `gb`, `fr`)
* **Continue to review →**.

### Step 4 — Review & install

* Review the summary (target disk or free-space region, install mode, hostname,
  username, timezone, locale and keymap).
* Press **Install CoreSec Linux** and confirm the exact target. Whole-disk mode
  erases the selected disk; free-space mode creates a root partition only within
  the selected range and leaves the existing EFI partition unformatted.
* The progress area shows the current `::step::` stage (partition, format, mount,
  copy, configure, bootloader, done), the live log output and a progress bar.
* When the installation completes, the button changes to **Reboot now**. Remove
  the installation medium (or change boot order) and boot the disk.

## 4. What the installer does to the disk

Whole-disk mode creates this GPT layout:

| Partition | Size | Type | Filesystem | Mount |
|---|---|---|---|---|
| 1 | 1 MiB | BIOS boot (`ef02`) | none (GRUB core image) | — |
| 2 | 512 MiB | EFI System (`ef00`) | FAT32, label `CORESEC_ESP` | `/boot/efi` |
| 3 | rest | Linux (`8300`) | ext4, label `CORESEC_ROOT` | `/` |

Free-space mode is UEFI-only. It creates one ext4 Linux root partition inside
only the selected unallocated sectors and reuses the existing FAT EFI System
Partition. It does not wipe the partition table, format the EFI partition, or
write the Windows `EFI/BOOT` fallback path.

It then copies the live CoreSec Linux root filesystem to the target with `rsync`,
excluding virtual filesystems, home directories, package cache, and the live-only
files listed below. Inside a chroot it configures the base system, creates the
user and passwords, re-generates the initramfs without the archiso hook, installs
GRUB and writes `grub.cfg`.

### Removed from the installed system

* `/etc/coresec/live` (live marker)
* `/etc/sudoers.d/10-coresec-live` (live NOPASSWD rule)
* `/etc/sddm.conf.d/10-coresec-live.conf` (live autologin)
* `/etc/systemd/system/coresec-live-init.service` + enablement symlink
* `/usr/local/bin/coresec-live-init`, `/usr/local/bin/coresec-install-core`
* `/usr/bin/coresec-installer`, `/usr/share/coresec/applications/installer`,
  `/usr/share/applications/coresec-installer.desktop`
* `/etc/mkinitcpio.conf.d/archiso.conf` (archiso live initramfs hooks)
* live user `coresec` and `/home/coresec`
* `/boot/grub/grub.cfg` from the live layout is replaced by `grub-mkconfig`

### Created/enabled on the installed system

* New user in groups `wheel,audio,video,optical,storage,network,power,input,render,users`
  with shell `/bin/zsh`, home seeded from `/etc/skel`, and normal auto-lock.
* `/etc/sudoers.d/10-coresec`: `%wheel ALL=(ALL:ALL) ALL` (password required,
  validated with `visudo -cf`).
* SDDM theme `coresec`, **no autologin**; `sddm.service`, `NetworkManager.service`,
  `bluetooth.service`, `fstrim.timer` enabled; `display-manager.service` and
  `default.target` symlinks created.
* `/etc/hostname`, `/etc/hosts`, `/etc/localtime`, `/etc/locale.conf`,
  `/etc/locale.gen` (+ generated locale), `/etc/vconsole.conf`, X11 keymap,
  `/etc/fstab` by UUID and `/etc/resolv.conf` fallback DNS.
* initramfs for `linux` without archiso hooks.
* GRUB theme copied to `/boot/grub/themes/coresec`, `.pf2` fonts generated with
  `grub-mkfont`, `/etc/grub.d/09_coresec_fonts` loading them with quoted paths,
  GRUB installed for UEFI (`--bootloader-id=CoreSec`, NVRAM entry plus removable
  `EFI/BOOT/BOOTX64.EFI` fallback) and for BIOS (`i386-pc` on the BIOS boot
  partition). On BIOS-booted installs the removable UEFI fallback is still
  populated so the disk can also boot on UEFI.

## 5. Terminal / unattended usage of the backend

The graphical installer runs the same backend:

```bash
sudo coresec-install-core \
  --disk /dev/vda --hostname coresec --username alice \
  --timezone Europe/Berlin --locale en_US.UTF-8 --keymap us \
  --automatic --secrets-file /run/coresec-secrets
```

* `--secrets-file` contains `USER_PASSWORD=…` and `ROOT_PASSWORD=…`; it is read
  and deleted immediately.
* Without `--automatic` the backend prompts for missing values and requires
  typing exactly `INSTALL /dev/xxx` before touching the disk. Use
  `--mode whole-disk` for a dedicated disk, or `--mode free-space` with
  `--free-start-sector`, `--free-end-sector`, and `--efi-partition` for a
  previously validated UEFI/GPT free region.
* `--list-disks` prints `lsblk` JSON for disk enumeration.
* `--check` checks tool availability without touching disks.
* `--force` allows disks smaller than 8 GiB (tests only).

Exit codes: `0` success; non-zero on validation or installation failure, with the
failing command and line reported to stderr and `/tmp/coresec-install.log`.
The GUI writes secrets to a private `0600` temporary file created with
`tempfile.mkstemp()` (kept out of the process log) and removes it after
completion or cancellation.

## 6. First boot of the installed system

1. Remove the live medium and boot from the disk. The CoreSec GRUB theme appears
   with entries generated by `grub-mkconfig` (CoreSec Linux on `/dev/...`).
2. SDDM shows the CoreSec login theme. Log in as the user created during install
   (no autologin).
3. On first login, `coresec-first-run` applies the Aurora look-and-feel once and
   opens the Welcome app. `sudo` asks for the user's password; root login is
   available on TTYs with the root password set during installation.
4. Updates are real Arch updates: use **Update Manager** (`coresec-update`) or
   `sudo pacman -Syu` in a terminal.

## 7. Manual rollback / recovery

The installer does not shrink or move existing partitions. Whole-disk mode erases
the entire selected disk; free-space mode creates a root partition only within
the chosen unallocated range and reuses the existing EFI partition. If boot
recovery is needed, boot the live medium and use standard Arch tools (`mount
/dev/<root> /mnt`, `arch-chroot` is not installed on the live medium —
bind-mount `/dev /proc /sys /run` and use `chroot /mnt /bin/bash`). Keep backups.
