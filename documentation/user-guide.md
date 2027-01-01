# CoreSec Linux 1.0 “Aurora” — User Guide

## 1. Signing in

* **Live medium:** SDDM auto-logs in the `coresec` user (`coresec` / `coresec`).
  The live session uses Plasma 6 Wayland and never auto-locks.
* **Installed system:** SDDM shows the CoreSec login theme. Sign in with the user
  and password created during installation. Locking (`Meta+L`), logout, reboot
  and shutdown use standard Plasma/SDDM dialogs styled with the CoreSec Aurora
  theme.

## 2. The desktop

* **Top panel (CoreSec Aurora layout):**
  * CoreSec emblem launcher (custom panel applet `org.coresec.launcher`) — opens
    the **CoreSec Command Center**.
  * Pinned launchers: Command Center, CoreSec Console, Dolphin Files, Theme
    Manager, System Monitor, Update Manager.
  * Window task list, digital clock, virtual-desktop pager, system tray and
    show-desktop.
* **Living wallpaper:** the `org.coresec.dynamic` plugin draws the original CoreSec
  orbital artwork and layers a soft violet/neon aurora glow, pulsing rings around
  the CoreSec emblem, floating CoreSec letters and drifting violet/green
  particles. Wallpaper settings (right-click desktop → *Configure Desktop and
  Wallpaper*) can switch style to **Aurora**, **Pulse** or **Letter Rain** and
  adjust intensity, glow, particles, letters and emblem pulse.
* **CoreSec icons and cursors** are selected in Plasma settings; the CoreSec
  cursor theme includes an animated busy spinner.
* **Splash screen:** the CoreSec Aurora splash shows the real CoreSec emblem,
  animated glow lines and progress shimmer.

### Plasma desktop tips

* `Super` opens KRunner for searching applications, files and settings.
* `Super + Left/Right` tiles windows; `Super + D` shows the desktop; KWin adds
  smooth window transitions according to the active visual-effects profile.
* Right-click the desktop for wallpaper configuration and the desktop toolbox.

## 3. The Command Center (application hub)

Open it with the CoreSec emblem in the top-left of the panel or with
`coresec-launcher`.

* **Quick launch cards** for every CoreSec application: Welcome, System Monitor,
  Network Monitor, Update Manager, Theme Manager, Visual Effects, Settings,
  Console, Files, and Installer (live medium only).
* **System applications** grid: Dolphin, Konsole, Kate, Gwenview, Ark, KCalc,
  Firefox, KDE System Settings, Discover-free package helpers, plus a searchable
  list of installed `.desktop` applications that can be launched directly.
* **Quick actions**: open a terminal, open the home folder, lock the screen,
  log out, reboot or shut down using the real Plasma/session tools.
* The hub is a normal Qt window with the CoreSec sidebar, cards and palette; close
  it and reopen from the panel any time.

## 4. CoreSec applications

### CoreSec System Monitor (`coresec-monitor`)
Real live data read from `/proc`, `psutil` and system files: CPU usage and per-core
load, memory/swap, disk usage and I/O, network throughput, load average, uptime,
top processes and process control (signal/terminate where your permissions
allow). Refreshes continuously and can be paused.

### CoreSec Network Monitor (`coresec-network`)
Shows real interfaces, addresses, active default route, DNS configuration,
per-interface traffic counters and rates, and a connectivity check
(`nmcli networking connectivity check`). Wi-Fi management uses NetworkManager
(`nmcli device wifi list`, rescan/connect) and prompts for a password through a
small face.

### CoreSec Update Manager (`coresec-update`)
A graphical front end for real pacman operations against the configured Arch
repositories. It checks pending updates (`pacman -Qu`) and performs full system
upgrades (`pacman -Syu`) with live log output. The sync action also runs a full
`-Syu`; it never leaves a sync-only partial-upgrade state. If package mirrors are
unreachable, it reports the real error.

### CoreSec Theme Manager (`coresec-theme`)
Applies CoreSec look-and-feel pieces through standard Plasma tools and config:
wallpapers in `/usr/share/backgrounds/coresec`, dynamic wallpaper styles and
intensity, colour schemes `CoreSecAurora` / `CoreSecDaylight` (dark and light),
CoreSec icon and cursor themes, Konsole profile, and quick switching between the
dark Aurora palette and the Daylight palette. Changes are stored in your user
configuration and can be reverted with Plasma’s System Settings.

### CoreSec Visual Effects Manager (`coresec-effects`)
Three profiles written to `~/.config/coresec/effects.conf` and applied to real
KWin/Plasma settings via `kwriteconfig6` and DBus reloads:

| Profile | Intended for | Characteristics |
|---|---|---|
| Cinematic | Strong GPUs | Full motion: richer aurora/particle field, glow, blur, KWin effects, animated splash, terminal typing |
| Balanced (default on real GPUs) | Typical machines with a working hardware GPU driver | Smooth 60 fps animation, blur, animated wallpaper, terminal typing |
| Performance (automatic on VMs / software rendering) | Virtual machines, llvmpipe / virtual display adapters, low-RAM systems | Still wallpaper (no particles/letters), no blur, no window transitions/effects, no splash animation, no terminal typing, 30 fps cap |

Fine-grained toggles (wallpaper motion intensity, particles, floating letters,
letter rain, glow, blur/contrast, window effects, splash, terminal typing, UI
animations) are saved immediately. From a terminal:

```
coresec-effects --profile cinematic|balanced|performance   # force a profile
coresec-effects --auto        # detect the hardware and apply the right profile
coresec-effects --print-auto  # print the profile auto-detection would choose
```

`coresec-effects --auto` runs automatically during live boot (before SDDM) and
on first login:

* **Virtual machines** (systemd-detect-virt / DMI, e.g. QEMU/KVM, VirtualBox,
  VMware, Hyper-V) and **software rendering** (no `/dev/dri` render node, or a
  virtual/framebuffer display adapter such as bochs, cirrus, simpledrm, vmwgfx)
  select **Performance**. Hardware GPUs select **Balanced**.
* Override the detection with `CORESEC_EFFECTS_PROFILE=balanced` (or
  `cinematic` / `performance`) in the environment when launching the session or
  `coresec-effects --auto`.

### CoreSec Settings (`coresec-settings`)
A hub for real KDE control modules and tools: Display & Monitor, Audio (Plasma
volume / `pavucontrol`), Network via `nmcli` or System Settings, Bluetooth
(`bluetoothctl` / KDE BlOSC), Power & Battery, Users & Accounts, Keyboard &
Locale, Default Applications, and links to the CoreSec Theme and Effects
Managers. Every button launches the real installed module or tool.

### CoreSec Welcome (`coresec-welcome-app`)
Opens on first login (until closed once). Pages:

* **Welcome** — tour of the desktop and quick actions (open terminal, open
  Command Center, open Theme Manager).
* **Quick Launch** — big buttons for all CoreSec apps.
* **Readiness** — honest live checks: Plasma session/desktop info, graphics
  renderer, NetworkManager connectivity, PipeWire audio services, pacman
  version, and installer availability on the live medium.

The footer checkbox *Show CoreSec Welcome on next login* controls whether the
welcome window appears again; closing normally records `~/.config/coresec/.welcomed`.

### CoreSec Installer (`coresec-installer`, live only)
See `documentation/installation.md`. Not present on installed systems.

## 5. Terminal experience

Open **CoreSec Console** from the panel, Command Center, or with
`coresec-terminal` (Konsole with the CoreSec profile: JetBrains Mono, Aurora
colours, 6 % opacity).

* New interactive bash and zsh shells source the CoreSec prompt, aliases and the
  animated welcome screen. The prompt uses two violet/neon-green lines with the
  current directory, git branch/status, time and exit-code colouring on failure.
* `coresec-welcome` — replay the welcome screen with CoreSec logo art and typing
  animation. `coresec-welcome --fast` skips typing; `coresec-welcome --quiet`
  prints nothing. Set `CORESEC_NO_WELCOME=1` in the environment to suppress it.
* `coresec-info` — full branded system overview with the real CoreSec logo,
  kernel, uptime, Plasma version, session type, window manager, terminal/shell,
  package count, CPU, memory, disk, GPU, network and hostname. `--short` prints
  one line; `--no-color` or `NO_COLOR=1` disables colours.
* `coresec-help` — command and alias reference.

### Aliases and helpers

| Alias | Action |
|---|---|
| `update`, `install`, `remove`, `search`, `info`, `clean`, `pclean`, `mirror-rank` | pacman / paccache / reflector (with `sudo` where needed) |
| `ll`, `la`, `l`, `ls` | colourised directory listings |
| `ports`, `listening` | `ss -tulpn` / `ss -tuln` |
| `myip` | global IPv4/IPv6 addresses |
| `gs`, `ga`, `gc`, `gp`, `gl` | git shortcuts |
| `..`, `...`, `....` | parent directories |
| `welcome`, `monitor`, `netmon`, `updater`, `theme`, `effects`, `sysmon`, `csec-update`, `coresec` | CoreSec tools |

## 6. File manager, updates and system maintenance

* **Files:** `coresec-files` / Dolphin with standard Arch file operations,
  archive support (Ark), image previews (Gwenview), terminal panel and Places.
* **Updates and packages:** The ISO configures official Arch mirrors and the
  signed CoreSec repository. Install CoreSec's updateable desktop payload once
  with `sudo pacman -Syu coresec-release`; thereafter `sudo pacman -Syu` updates
  CoreSec and Arch packages together. Install ordinary packages with a full
  transaction such as `sudo pacman -Syu git` (or update first, then
  `sudo pacman -S git`). Avoid `pacman -Sy git`, which can leave an unsupported
  partial-upgrade state. Pacman verifies signatures (`SigLevel = Required
  DatabaseOptional`).
* **Networking / Bluetooth / Audio / Display / Power:** standard
  NetworkManager, BlueZ, PipeWire/PipeWire-Pulse/WirePlumber, KDE KScreen and
  power-profiles-daemon. They remain accessible through Plasma applets,
  System Settings, and CoreSec Settings.
* **USB drives** are mounted through udisks2/GVFS and shown in Dolphin.

## 7. Performance on weak hardware or VMs

CoreSec Linux detects virtual machines and software-rendered graphics and
automatically applies the **Performance** effects profile, so Plasma boots with
a static CoreSec wallpaper, no blur/contrast, no KWin transitions, no splash
animation and a 30 fps compositor cap. This is chosen before the display manager
starts and again on first login, so you do not have to configure anything.

You can also switch profiles manually at any time: **CoreSec Visual Effects
Manager → Performance** or `coresec-effects --profile performance` (or
`--profile balanced` / `--profile cinematic`). This saves the profile, updates
KWin and the living wallpaper state, and everything remains a fully working Arch
+ Plasma desktop.

Power settings are also VM-friendly: the shipped Plasma 6 `powerdevilrc` does
not auto-suspend while on AC power (including live media and VMs); on battery it
suspends only after 15 minutes of idle time. The system never auto-locks the live
session, and display dimming/blanking can be changed in System Settings → Power
Management. Plasma 5 `powermanagementprofilesrc` files are intentionally not
shipped because PowerDevil 6 migrates their millisecond-era idle values and could
suspend a machine seconds after login.

## 8. Getting help and logs

* `coresec-info`, `coresec-help`, `journalctl -b`, `systemctl --failed`
* Installer log: `/tmp/coresec-install.log`
* CoreSec live init marker: `/run/coresec-live-init.done`
* Plasma/QML errors: `journalctl --user -b -u plasma-plasmashell` and
  `journalctl --user -b -u plasma-kwin_wayland`
* Documentation on the ISO/installed system: `/usr/share/doc/coresec-os/`
  (and `documentation/` in the source tree).
