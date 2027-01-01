#!/usr/bin/env python3
"""CoreSec Settings — branded hub for KDE Plasma system settings and real session controls."""
from __future__ import annotations

import os
import platform
import socket
import sys
import time
from pathlib import Path

import psutil
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    CODENAME, KVGrid, TAGLINE, VERSION, Card, CoreSecWindow, apply_style, kcm_available,
    launch_detached, load_tokens, make_button, make_label, open_system_settings, run_cmd, which,
)


def fmt_bytes(n: float) -> str:
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0 or unit == "TiB":
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TiB"


def uptime_text() -> str:
    s = int(time.time() - psutil.boot_time())
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    return (f"{d}d " if d else "") + f"{h}h {m}m"


# (title, blurb, kcm candidate module names, custom command or None)
SETTING_GROUPS = [
    ("Connectivity", [
        ("Network", "Wi-Fi, Ethernet, VPN and proxy profiles", ["kcm_networkmanagement", "kcm_network"], None),
        ("Bluetooth", "Pair and manage Bluetooth devices", ["kcm_bluetooth"], None),
        ("Sharing", "File sharing and remote desktop", ["kcm_kded", "kcm_share"], None),
        ("Firewall", "Plasma Firewall configuration", ["kcm_firewall"], None),
    ]),
    ("Display & hardware", [
        ("Display", "Resolution, scaling, orientation and multi-monitor", ["kcm_kscreen", "kcm_randr"], None),
        ("Audio", "PipeWire volumes, devices and output profiles", ["kcm_pulseaudio", "kcm_audio"], None),
        ("Power", "Power profiles, battery and sleep settings", ["kcm_powerdevilprofilesconfig", "kcm_powerdevil"], None),
        ("Input devices", "Mouse, touchpad and keyboard hardware", ["kcm_mouse", "kcm_touchpad", "kcm_keyboard"], None),
        ("Printers", "Local and network printers", ["kcm_printer_manager"], None),
        ("Removable storage", "Automount USB drives and devices", ["kcm_device_automounter", "kcm_deviceautomounter"], None),
    ]),
    ("Desktop appearance", [
        ("CoreSec Theme Manager", "Wallpapers, dynamic themes and colour schemes", [], ["coresec-theme"]),
        ("Visual Effects", "Animation profile and performance controls", [], ["coresec-effects"]),
        ("Global theme", "Plasma look and feel, icons and cursors", ["kcm_lookandfeel"], None),
        ("Colours & windows", "Colour schemes, window decorations and titlebars", ["kcm_colors", "kcm_kwindecoration"], None),
        ("Splash & boot", "Plasma splash screen and boot experience", ["kcm_splashscreens", "kcm_splash"], None),
        ("Login screen", "SDDM theme and login behaviour", ["kcm_sddm"], None),
        ("Workspace effects", "KWin compositor effects and transitions", ["kcm_kwin_effects"], None),
        ("Virtual desktops", "Desktop count, grid and switching", ["kcm_kwin_virtualdesktops"], None),
    ]),
    ("System", [
        ("Accounts & users", "User accounts, passwords and avatars", ["kcm_users", "kcm_useraccount"], None),
        ("Date & time", "Clock, time zone and automatic time sync", ["kcm_clock", "kcm_dateandtime"], None),
        ("Language & region", "Language, formats and keyboard layouts", ["kcm_regionandlang", "kcm_keyboard"], None),
        ("Shortcuts", "Global keyboard shortcuts, including Super for Command Center", ["kcm_keys"], None),
        ("Notifications", "Notification behaviour and do-not-disturb", ["kcm_notifications"], None),
        ("Default applications", "Preferred browser, editor and file manager", ["kcm_componentchooser"], None),
        ("Applications", "Installed programs and capabilities", ["kcm_applications"], None),
        ("About this system", "Hardware and CoreSec Linux release details", ["kcm_about-distro", "kcm_info"], None),
    ]),
]


class SettingsWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Settings",
            "CORESEC SETTINGS",
            "Settings",
            "One calm place to configure CoreSec Linux. Each control opens the real KDE Plasma control module.",
        )
        self._build_overview()
        self._build_system()
        self._build_session()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(5000)
        self._tick()

    # ------------------------------------------------------------------ quick hub
    def _build_overview(self):
        t = load_tokens()
        root = QVBoxLayout()
        root.setSpacing(14)

        hero = Card(margins=(22, 18, 22, 18), spacing=8, hi=True)
        row = QHBoxLayout()
        row.setSpacing(16)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(make_label("CoreSec Linux  ·  Control Centre", "Kicker", 5, 600, "JetBrains Mono", 2.2, color=t["accent_hi"]))
        col.addWidget(make_label("Everything in its right place.", "H1", 15, 600, "Space Grotesk", -0.3))
        col.addWidget(make_label(
            "CoreSec Settings is the launch pad for the real KDE Plasma control modules, plus the CoreSec theme and effects managers. "
            "Changes apply immediately and persist in your user configuration.", "CardSub", wrap=True))
        row.addLayout(col, 1)
        right = QVBoxLayout()
        right.setSpacing(6)
        self.hero_state = make_label("", "PillGreen")
        right.addWidget(self.hero_state, 0, Qt.AlignmentFlag.AlignRight)
        right.addWidget(make_label("ARCH LINUX BASE", "Dim", 5, 500, "JetBrains Mono", 1.2), 0, Qt.AlignmentFlag.AlignRight)
        row.addLayout(right)
        hero.v.addLayout(row)
        root.addWidget(hero)

        self.kcm_count_label = make_label("", "Muted", 7)
        root.addWidget(self.kcm_count_label)

        for group_title, items in SETTING_GROUPS:
            root.addWidget(make_label(group_title.upper(), "Kicker", 5, 600, "JetBrains Mono", 2.0))
            grid = QGridLayout()
            grid.setSpacing(12)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(2, 1)
            for i, (title, blurb, kcms, custom) in enumerate(items):
                grid.addWidget(self._setting_tile(title, blurb, kcms, custom), i // 3, i % 3)
            root.addLayout(grid)
            root.addSpacing(2)
        root.addStretch(1)
        self.overview = self.scroll_page(root)
        self.add_page("Quick access", self.overview, "◉")

    def _setting_tile(self, title: str, blurb: str, kcms: list[str], custom: list[str] | None) -> QFrame:
        t = load_tokens()
        card = QFrame()
        card.setObjectName("SettingTile")
        card.setStyleSheet(
            f"QFrame#SettingTile {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
            f"QFrame#SettingTile:hover {{ border-color: {t['accent']}; background: {t['surface2']}; }}"
        )
        card.setMinimumHeight(118)
        v = QVBoxLayout(card)
        v.setContentsMargins(16, 13, 16, 13)
        v.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(make_label(title, "CardTitle", 8, 600, "Space Grotesk"), 1)
        avail = bool(custom) or (kcm_available(kcms) is not None)
        if not avail and not which("systemsettings"):
            badge = make_label("UNAVAILABLE", "Pill")
        elif custom:
            badge = make_label("CORESEC", "PillGreen")
        else:
            badge = make_label("KDE", "Pill")
        top.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        sub = make_label(blurb, "CardSub", 7, wrap=True)
        sub.setMinimumHeight(32)
        v.addWidget(sub)
        v.addStretch(1)
        btn = make_button("Open", "ghost")
        btn.setStyleSheet(
            f"QPushButton {{ text-align: left; padding: 3px 0; background: transparent; border: none; color: {t['accent_hi']}; font-weight: 600; }}"
            f"QPushButton:hover {{ color: {t['accent2_text']}; }}"
        )
        btn.clicked.connect(lambda _=False, tc=title, k=kcms, c=custom: self._open(tc, k, c))
        v.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft)
        card.mouseReleaseEvent = lambda e, tc=title, k=kcms, c=custom: self._open(tc, k, c) if e.button() == Qt.MouseButton.LeftButton else None
        return card

    def _open(self, title: str, kcms: list[str], custom: list[str] | None):
        if custom:
            if which(custom[0]):
                launch_detached(custom)
                return
            QMessageBox.information(self, title, f"{custom[0]} is not available on this system.")
            return
        if open_system_settings(kcms):
            return
        if open_system_settings([]):
            return
        QMessageBox.information(
            self, title,
            "The KDE System Settings control module is not available.\n\n"
            "Open KDE System Settings directly from the application menu, or install the missing plasma-meta component.",
        )

    def _count_available(self) -> tuple[int, int]:
        total = available = 0
        for _, items in SETTING_GROUPS:
            for _, _, kcms, custom in items:
                total += 1
                if custom:
                    if which(custom[0]):
                        available += 1
                elif kcm_available(kcms) or which("systemsettings"):
                    available += 1
        return available, total

    # --------------------------------------------------------------- system page
    def _build_system(self):
        root = QVBoxLayout()
        root.setSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.os_card = Card(margins=(18, 16, 18, 16), spacing=8)
        self.os_card.set_header("CoreSec Linux", "Release and identity")
        self.kv_os = KVGrid()
        for key in ("Edition", "Version", "Base", "Desktop", "Session", "Hostname", "Kernel", "Machine", "Uptime"):
            self.kv_os.add(key, mono=key in ("Hostname", "Kernel"))
        self.os_card.v.addWidget(self.kv_os)
        grid.addWidget(self.os_card, 0, 0)

        self.hw_card = Card(margins=(18, 16, 18, 16), spacing=8)
        self.hw_card.set_header("Hardware", "Live values from the kernel")
        self.kv_hw = KVGrid()
        for key in ("Processor", "Memory", "Disk /", "GPU", "Network", "Battery", "Packages"):
            self.kv_hw.add(key)
        self.hw_card.v.addWidget(self.kv_hw)
        grid.addWidget(self.hw_card, 0, 1)

        self.tools_card = Card(margins=(18, 16, 18, 16), spacing=8)
        self.tools_card.set_header("CoreSec utilities", "Quick access to the tools built for CoreSec Linux")
        for label, cmd, desc in [
            ("Command Center", "coresec-launcher", "Application search and quick actions"),
            ("System Monitor", "coresec-monitor", "Live resource usage"),
            ("Network Monitor", "coresec-network", "Throughput and connections"),
            ("Update Manager", "coresec-update", "Pacman updates from Arch repositories"),
            ("Theme Manager", "coresec-theme", "Wallpapers and desktop styling"),
            ("Visual Effects", "coresec-effects", "Motion and performance profiles"),
            ("Install CoreSec Linux", "coresec-installer", "Guided installation to a disk"),
        ]:
            b = make_button(f"{label}   ·   {desc}", "ghost")
            b.setStyleSheet("QPushButton { text-align: left; padding: 7px 8px; border-radius: 8px; }")
            b.clicked.connect(lambda _=False, c=cmd: self._launch_tool(c))
            self.tools_card.v.addWidget(b)
        grid.addWidget(self.tools_card, 1, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        root.addLayout(grid)
        root.addStretch(1)
        self.system_page = self.scroll_page(root)
        self.add_page("System details", self.system_page, "▣")

    def _launch_tool(self, cmd: str):
        if which(cmd):
            launch_detached([cmd])
        else:
            QMessageBox.information(self, "CoreSec tool", f"{cmd} is not installed on this system.")

    # -------------------------------------------------------------- session page
    def _build_session(self):
        root = QVBoxLayout()
        root.setSpacing(12)
        card = Card(margins=(20, 18, 20, 18), spacing=10, hi=True)
        card.set_header("Session & power", "These actions use logind / PowerDevil on the running system")
        note = make_label(
            "Lock immediately with the Plasma lock screen. Log out returns to the CoreSec SDDM login screen. "
            "Sleep, restart and power off require the active session's permission and may prompt for authentication.",
            "CardSub", wrap=True)
        card.v.addWidget(note)
        grid = QGridLayout()
        grid.setSpacing(10)
        actions = [
            ("Lock screen", "lock", "primary", "Lock the current session immediately"),
            ("Log out", "logout", "secondary", "End this Plasma session"),
            ("Suspend", "suspend", "secondary", "Suspend to RAM"),
            ("Restart", "reboot", "secondary", "Restart the computer"),
            ("Power off", "poweroff", "danger", "Shut down the computer"),
        ]
        for i, (label, action, style, tip) in enumerate(actions):
            b = make_button(label, style)
            b.setToolTip(tip)
            b.setMinimumHeight(44)
            b.clicked.connect(lambda _=False, a=action, lb=label: self._session(a, lb))
            grid.addWidget(b, 0, i)
        card.v.addLayout(grid)
        root.addWidget(card)

        tips = Card(margins=(20, 18, 20, 18), spacing=8)
        tips.set_header("Session information", "From the live session environment")
        self.kv_session = KVGrid()
        for key in ("User", "Session type", "Desktop", "Display", "Wayland display", "Home directory", "Config directory"):
            self.kv_session.add(key, mono=key in ("Wayland display", "Home directory", "Config directory"))
        tips.v.addWidget(self.kv_session)
        root.addWidget(tips)
        root.addStretch(1)
        self.session_page = self.scroll_page(root)
        self.add_page("Session & power", self.session_page, "⏻")

    # ----------------------------------------------------------------- live ticks
    def _tick(self):
        avail, total = self._count_available()
        self.hero_state.setText("LIVE MEDIUM" if (Path("/etc/coresec/live").exists() or Path("/run/archiso").is_dir()) else "INSTALLED SYSTEM")
        self.kcm_count_label.setText(f"{avail} of {total} settings destinations are available on this system.")
        try:
            vm = psutil.virtual_memory()
            du = psutil.disk_usage("/")
            osr = {}
            for line in Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    osr[k] = v.strip().strip('"')
            live = Path("/etc/coresec/live").exists() or Path("/run/archiso").is_dir()
            self.kv_os.set("Edition", "Live medium · RAM + overlayfs" if live else "Installed system")
            self.kv_os.set("Version", f"{osr.get('VERSION', VERSION)} “{CODENAME}”")
            self.kv_os.set("Base", "Arch Linux (x86_64)")
            self.kv_os.set("Desktop", "KDE Plasma 6 · KWin")
            self.kv_os.set("Session", os.environ.get("XDG_SESSION_TYPE", "tty"))
            self.kv_os.set("Hostname", socket.gethostname())
            self.kv_os.set("Kernel", platform.release())
            self.kv_os.set("Machine", platform.machine())
            self.kv_os.set("Uptime", uptime_text())

            cpu = platform.processor() or "—"
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.lower().startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
            self.kv_hw.set("Processor", cpu)
            self.kv_hw.set("Memory", f"{fmt_bytes(vm.used)} used of {fmt_bytes(vm.total)} ({vm.percent:.0f}%)")
            self.kv_hw.set("Disk /", f"{fmt_bytes(du.used)} used of {fmt_bytes(du.total)} ({du.percent:.0f}%)")
            gpu = "—"
            rc, out, _ = run_cmd(["lspci"], timeout=3)
            if rc == 0:
                for line in out.splitlines():
                    if any(k in line.lower() for k in ("vga compatible", "3d controller", "display controller")):
                        gpu = line.split(": ", 1)[-1].strip()
                        break
            self.kv_hw.set("GPU", gpu)
            iface, gw = self._default_iface()
            self.kv_hw.set("Network", f"{iface} · gateway {gw}" if iface else "No default route")
            try:
                sw = psutil.swap_memory()
                self.kv_hw.set("Swap", f"{fmt_bytes(sw.used)} / {fmt_bytes(sw.total)}")
            except Exception:
                pass
            try:
                bat = psutil.sensors_battery()
                self.kv_hw.set("Battery", (f"{bat.percent:.0f}% · {'plugged in' if bat.power_plugged else 'on battery'}") if bat else "AC power")
            except Exception:
                self.kv_hw.set("Battery", "AC power")
            rc, out, _ = run_cmd(["pacman", "-Q"], timeout=5)
            pkg_count = len(out.splitlines()) if rc == 0 else 0
            self.kv_hw.set("Packages", f"{pkg_count} packages · pacman")

            # tool card keys
            if hasattr(self, "kv_session"):
                self.kv_session.set("User", f"{os.environ.get('USER', 'unknown')} ({os.getuid()})")
                self.kv_session.set("Session type", os.environ.get("XDG_SESSION_TYPE", "tty"))
                self.kv_session.set("Desktop", os.environ.get("XDG_CURRENT_DESKTOP", "—"))
                self.kv_session.set("Display", os.environ.get("DISPLAY", "—"))
                self.kv_session.set("Wayland display", os.environ.get("WAYLAND_DISPLAY", "—"))
                self.kv_session.set("Home directory", str(Path.home()))
                self.kv_session.set("Config directory", str(Path.home() / ".config"))
            # Keep swap line out of assumptions
            if "Swap" not in self.kv_hw.values:
                self.kv_hw.add("Swap", "—")
        except Exception:
            pass

    @staticmethod
    def _default_iface() -> tuple[str, str]:
        try:
            for line in Path("/proc/net/route").read_text().splitlines()[1:]:
                p = line.split()
                if len(p) > 3 and p[1] == "00000000" and int(p[3], 16) & 0x2:
                    gw = p[2]
                    g = ".".join(str(b) for b in bytes.fromhex(gw)[::-1])
                    return p[0], g
        except Exception:
            pass
        return "", ""

    def _session(self, action: str, label: str):
        if action == "lock":
            run_cmd(["loginctl", "lock-session"], timeout=4)
            return
        if action == "logout":
            r = QMessageBox.question(self, "Log out", "End the current CoreSec Linux session and return to the login screen?")
            if r != QMessageBox.StandardButton.Yes:
                return
            for cmd in (["qdbus6", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown.logout"], ["loginctl", "terminate-session", os.environ.get("XDG_SESSION_ID", "")]):
                if which(cmd[0]):
                    run_cmd(cmd, timeout=4)
                    if cmd[0] == "qdbus6":
                        rc, _, _ = run_cmd(cmd, timeout=4)
                        if rc == 0:
                            return
            return
        if action == "suspend":
            if which("systemctl"):
                run_cmd(["systemctl", "suspend"], timeout=6)
            return
        prompt = {"reboot": "Restart the computer now?", "poweroff": "Power off the computer now?"}.get(action)
        if not prompt:
            return
        r = QMessageBox.question(self, label, prompt)
        if r != QMessageBox.StandardButton.Yes:
            return
        method = {"reboot": ("reboot", "reboot"), "poweroff": ("powerOff", "poweroff")}[action]
        if which("qdbus6"):
            rc, _, _ = run_cmd(["qdbus6", "org.kde.Shutdown", "/Shutdown", f"org.kde.Shutdown.{method[0]}"], timeout=4)
            if rc == 0:
                return
        if which("systemctl"):
            run_cmd(["systemctl", method[1]], timeout=4)

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.Settings")
    apply_style(app, "CoreSec Settings")
    w = SettingsWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
