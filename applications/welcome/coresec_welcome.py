#!/usr/bin/env python3
"""CoreSec Welcome — first-login tour, quick launch and readiness checks for CoreSec Linux."""
from __future__ import annotations

import os
import platform
import shutil
import socket
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    CODENAME, TAGLINE, VERSION, Card, CoreSecWindow, KVGrid, apply_style, asset, is_live,
    launch_detached, load_tokens, make_button, make_label, run_cmd, which,
)

MARKER = Path.home() / ".config" / "coresec" / ".welcomed"


def pkg_version(pkg: str) -> str:
    if which("pacman"):
        rc, out, _ = run_cmd(["pacman", "-Q", pkg], timeout=3)
        if rc == 0 and out.strip():
            return out.strip().split()[-1]
        return "not installed"
    return "unknown"


def session_name() -> str:
    s = os.environ.get("XDG_SESSION_TYPE", "").strip()
    d = os.environ.get("XDG_CURRENT_DESKTOP", "").strip()
    return f"{d or 'Unknown desktop'} · {s or 'unknown session'}"


class WelcomeWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Welcome", "CORESEC WELCOME", "Welcome to CoreSec Linux",
            f"CoreSec Linux  ·  {TAGLINE}",
        )
        self._build_home()
        self._build_quick_launch()
        self._build_readiness()
        self._build_footer()

    # ---------------------------------------------------------------- home
    def _build_home(self):
        t = load_tokens()
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(14)

        hero = Card(hi=True, margins=(26, 22, 26, 22), spacing=10)
        row = QHBoxLayout()
        row.setSpacing(22)
        mark = QLabel()
        mark.setFixedSize(118, 118)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        em = asset("coresec-emblem-color.png") or asset("coresec-emblem-light.png")
        if em:
            pm = QPixmap(str(em)).scaled(118, 118, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            mark.setPixmap(pm)
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(6)
        col.addWidget(make_label("CORESEC LINUX  ·  GLASS", "Kicker", 5, 600, "JetBrains Mono", 2.2, color=t["accent_hi"]))
        col.addWidget(make_label("Protecting What Matters.", "H1", 17, 600, "Space Grotesk", -0.4))
        col.addWidget(make_label(
            "A complete Arch Linux desktop built around the real CoreSec identity: Plasma 6, the CoreSec liquid-glass palette, "
            "original wallpapers, custom apps and smooth motion that scales from laptops to workstations. "
            "Every tool here works with real system services — no mocked security features.", "Body", 9, wrap=True))
        row.addLayout(col, 1)
        hero.v.addLayout(row)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        b_launch = make_button("Open CoreSec Launcher", "primary")
        b_launch.clicked.connect(lambda: launch_detached(["coresec-launcher"]))
        actions.addWidget(b_launch)
        b_theme = make_button("Theme Manager")
        b_theme.clicked.connect(lambda: launch_detached(["coresec-theme"]))
        actions.addWidget(b_theme)
        b_fx = make_button("Visual Effects")
        b_fx.clicked.connect(lambda: launch_detached(["coresec-effects"]))
        actions.addWidget(b_fx)
        actions.addStretch(1)
        self.install_btn = None
        if is_live():
            self.install_btn = make_button("Install CoreSec Linux", "green")
            self.install_btn.clicked.connect(self._launch_installer)
            actions.addWidget(self.install_btn)
        hero.v.addLayout(actions)
        lay.addWidget(hero)

        grid = QGridLayout()
        grid.setSpacing(12)
        cards = [
            ("01", "Live desktop", "You are running the CoreSec live environment. Explore everything, then install to disk whenever you are ready.", "try"),
            ("02", "Your desktop", "The floating top bar holds the CoreSec launcher, the glass clock and the status capsule. The bottom dock holds the round CoreSec pill, pinned tools and running apps. Super opens search.", "plasma"),
            ("03", "Make it yours", "Switch desktop and lock-screen wallpapers, accent colours, dock and glass intensity in the CoreSec Customization Center. Pick Cinematic, Balanced or Performance motion for your GPU.", "style"),
            ("04", "Real updates", "Update Manager drives pacman against the official Arch repositories. Review the package list, then apply updates with confirmation.", "update"),
        ]
        for i, (num, title, body, _tag) in enumerate(cards):
            c = Card(margins=(18, 16, 18, 16), spacing=6)
            c.v.addWidget(make_label(num, "Kicker", 5, 700, "JetBrains Mono", 2.0, color=t["accent2_text"]))
            c.v.addWidget(make_label(title, "CardTitle"))
            c.v.addWidget(make_label(body, "CardSub", 7, wrap=True))
            grid.addWidget(c, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        self.add_page("Welcome", self.scroll_page(lay))

    def _launch_installer(self):
        if not is_live():
            QMessageBox.information(self, "CoreSec Installer", "The installer is available only from the live USB session.")
            return
        if not which("coresec-installer"):
            QMessageBox.critical(self, "CoreSec Installer", "The installer launcher is missing from this live image.")
            return
        if not launch_detached(["coresec-installer"]):
            QMessageBox.critical(self, "CoreSec Installer", "Could not start the installer. Check that the live desktop session is running correctly.")

    # ---------------------------------------------------------------- launcher
    def _build_quick_launch(self):
        t = load_tokens()
        lay = QVBoxLayout()
        lay.setSpacing(12)
        intro = Card(margins=(20, 16, 20, 16), spacing=4)
        intro.v.addWidget(make_label("Everything CoreSec, one click away", "CardTitle"))
        intro.v.addWidget(make_label(
            "These launch the real installed applications. KDE Plasma System Settings opens the full control centre for hardware, "
            "network, Bluetooth, audio, displays, power and accounts.", "CardSub", 7, wrap=True))
        lay.addWidget(intro)

        items = [
            ("CoreSec Launcher", "coresec-launcher", "Applications, search and session actions", "primary"),
            ("CoreSec Console", "coresec-terminal", "CoreSec zsh prompt, aliases and coresec-info", "secondary"),
            ("CoreSec Files", "coresec-files", "Dolphin file manager with CoreSec icons", "secondary"),
            ("CoreSec System Monitor", "coresec-monitor", "CPU, memory, disk, network and processes", "secondary"),
            ("CoreSec Network Monitor", "coresec-network", "Interfaces, throughput and connections", "secondary"),
            ("CoreSec Update Manager", "coresec-update", "Real pacman updates from Arch repositories", "secondary"),
            ("CoreSec Theme Manager", "coresec-theme", "Wallpapers, colour schemes, dynamic styles", "secondary"),
            ("CoreSec Visual Effects", "coresec-effects", "Cinematic, Balanced and Performance profiles", "secondary"),
            ("CoreSec Settings", "coresec-settings", "Hub for KDE System Settings modules", "secondary"),
            ("KDE System Settings", "systemsettings", "Full Plasma configuration", "secondary"),
            ("CoreSec Installer", "coresec-installer", "Install CoreSec Linux to a disk (live medium)", "green"),
        ]
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, (name, exe, desc, variant) in enumerate(items):
            if exe == "coresec-installer" and not is_live():
                continue
            c = Card(margins=(16, 14, 16, 14), spacing=5)
            c.v.addWidget(make_label(name, "CardTitle"))
            c.v.addWidget(make_label(desc, "CardSub", 6, wrap=True))
            btn = make_button("Launch", variant, tooltip=f"Run {exe}")
            if exe == "coresec-installer":
                btn.clicked.connect(self._launch_installer)
            else:
                btn.clicked.connect(lambda checked=False, e=exe: launch_detached([e]))
            c.v.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(c, i // 3, i % 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        self.add_page("Quick Launch", self.scroll_page(lay))

    # ---------------------------------------------------------------- readiness
    def _build_readiness(self):
        lay = QVBoxLayout()
        lay.setSpacing(12)
        card = Card(margins=(20, 18, 20, 18), spacing=10)
        card.set_header("System readiness", "Live checks against the running CoreSec Linux environment.")
        self.readiness = KVGrid(key_width=190)
        for k in ("Edition", "Environment", "Kernel", "Session", "KDE Plasma", "KWin / compositor", "SDDM theme",
                  "Shell", "Python / PyQt6", "Network", "Audio", "Package manager", "Installer"):
            self.readiness.add(k, "checking…", mono=k in ("Kernel", "KDE Plasma", "KWin / compositor"))
        card.v.addWidget(self.readiness)
        row = QHBoxLayout()
        btn = make_button("Re-check now", "primary")
        btn.clicked.connect(self._refresh_readiness)
        row.addWidget(btn)
        hint = make_label("Installed systems show the disk installer as unavailable by design.", "Muted", 6)
        row.addWidget(hint)
        row.addStretch(1)
        card.v.addLayout(row)
        lay.addWidget(card)
        lay.addStretch(1)
        self.add_page("Readiness", self.scroll_page(lay))
        self._refresh_readiness()

    def _refresh_readiness(self):
        r = self.readiness
        t = load_tokens()
        r.set("Edition", f"CoreSec Linux {VERSION} “{CODENAME}”  ·  {TAGLINE}")
        r.set("Environment", "Live medium (RAM + overlayfs)" if is_live() else "Installed system")
        r.set("Kernel", platform.release())
        r.set("Session", session_name())
        r.set("KDE Plasma", f"plasma-desktop {pkg_version('plasma-desktop')}  ·  plasma-workspace {pkg_version('plasma-workspace')}")
        r.set("KWin / compositor", "kwin_wayland / kwin_x11" if which("kwin_wayland") or which("kwin_x11") else "not found")
        r.set("SDDM theme", "coresec — /usr/share/sddm/themes/coresec" if Path("/usr/share/sddm/themes/coresec/Main.qml").exists() else "not installed")
        r.set("Shell", f"/bin/zsh  ·  {shutil.which('zsh') or 'missing'}")
        r.set("Python / PyQt6", f"Python {platform.python_version()}  ·  PyQt6 {pkg_version('python-pyqt6')}")
        nc = which("nmcli")
        if nc:
            rc, out, _ = run_cmd(["nmcli", "-t", "-f", "STATE", "general"], timeout=3)
            r.set("Network", out.strip().replace("connected", "NetworkManager connected") if rc == 0 and out.strip() else "NetworkManager present")
        else:
            r.set("Network", "NetworkManager installed (nmcli unavailable)")
        r.set("Audio", "PipeWire + WirePlumber" if which("pipewire") and which("wireplumber") else "PipeWire not found on PATH")
        r.set("Package manager", f"pacman {pkg_version('pacman')}  ·  official Arch repositories")
        r.set("Installer", "coresec-installer available (live)" if which("coresec-install-core") and is_live() else "not applicable on installed system")

    # ---------------------------------------------------------------- footer
    def _build_footer(self):
        _ = load_tokens()
        # CoreSecWindow content layout is not exposed; wrap a footer widget by appending to the
        # central content column through the parent layout of the stack.
        content_layout = self.stack.parentWidget().layout()
        foot = QFrame()
        foot.setObjectName("Inset")
        h = QHBoxLayout(foot)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(10)
        self.show_next = QCheckBox("Show CoreSec Welcome on next login")
        self.show_next.setChecked(False)
        h.addWidget(self.show_next)
        h.addStretch(1)
        self.status = make_label("Tip: Super opens app search · type coresec-help in a terminal.", "Muted", 6)
        h.addWidget(self.status)
        done = make_button("Close Welcome", "primary")
        done.clicked.connect(self.close)
        h.addWidget(done)
        content_layout.addWidget(foot)

    def closeEvent(self, e):
        try:
            MARKER.parent.mkdir(parents=True, exist_ok=True)
            if self.show_next.isChecked():
                try:
                    MARKER.unlink()
                except FileNotFoundError:
                    pass
            else:
                MARKER.write_text("closed\n", encoding="utf-8")
        except Exception:
            pass
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.Welcome")
    apply_style(app, "CoreSec Welcome")
    w = WelcomeWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
