#!/usr/bin/env python3
"""CoreSec Command Center — the CoreSec Linux application launcher and quick actions hub."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer, pyqtSignal,
)
from PyQt6.QtGui import (
    QColor, QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPixmap, QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    CODENAME, TAGLINE, VERSION, Card, animations_enabled, apply_style, asset, is_live,
    launch_detached, load_tokens, make_button, make_font, make_label, run_cmd, which,
)

APP_DIRS = [
    Path.home() / ".local" / "share" / "applications",
    Path("/usr/local/share/applications"),
    Path("/usr/share/applications"),
    Path("/var/lib/flatpak/exports/share/applications"),
    Path.home() / ".local/share/flatpak/exports/share/applications",
    Path("/var/lib/snapd/desktop/applications"),
]

FIELD_CODES = re.compile(r"%[fFuUdDnNickvm]")


@dataclass
class AppEntry:
    desktop_id: str
    name: str
    comment: str = ""
    generic: str = ""
    icon: str = ""
    exec_line: str = ""
    categories: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    terminal: bool = False
    path: str = ""
    coresec: bool = False
    no_display: bool = False
    try_exec: str = ""
    hidden: bool = False
    coresec_category: str = ""
    tool: bool = False

    @property
    def search_blob(self) -> str:
        return " ".join([self.name, self.comment, self.generic, " ".join(self.keywords), " ".join(self.categories)]).lower()

    def icon_pixmap(self, size: int = 48) -> QPixmap | None:
        # Prefer CoreSec's own icons for CoreSec applications.
        if self.coresec and self.desktop_id.startswith("coresec-"):
            stem = self.desktop_id.replace(".desktop", "")
            for base in (Path("/usr/share/coresec/app-icons"), Path(__file__).resolve().parents[2] / "icons" / "CoreSec" / "apps" / "256"):
                p = base / f"{stem}.png"
                if p.exists():
                    return QPixmap(str(p)).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        for theme_name in ([self.icon] if self.icon else []) + [self.desktop_id.replace(".desktop", ""), "application-x-executable"]:
            try:
                ic = QIcon.fromTheme(theme_name)
                if not ic.isNull():
                    pm = ic.pixmap(QSize(size, size))
                    if not pm.isNull():
                        return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            except Exception:
                pass
        p = Path(self.icon) if self.icon.startswith("/") else None
        if p and p.exists():
            return QPixmap(str(p)).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        for base in (Path("/usr/share/coresec/app-icons"),):
            p = base / f"{self.desktop_id.replace('.desktop', '')}.png"
            if p.exists():
                return QPixmap(str(p)).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        em = asset("coresec-emblem-light.png")
        if em:
            return QPixmap(str(em)).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        tokens = load_tokens()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens["surface3"]))
        painter.drawRoundedRect(1, 1, size - 2, size - 2, max(5, size // 5), max(5, size // 5))
        painter.setPen(QColor(tokens["accent_hi"]))
        painter.setFont(QFont("Inter", max(8, size // 2), QFont.Weight.Bold))
        painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "C")
        painter.end()
        return pm

    def command(self) -> list[str]:
        raw = FIELD_CODES.sub("", self.exec_line or "").strip()
        if not raw:
            return []
        try:
            args = shlex.split(raw)
        except ValueError:
            args = raw.split()
        if not args:
            return []
        if args[0] == "env":
            i = 1
            while i < len(args) and ("=" in args[i] and not args[i].startswith("/")):
                i += 1
            args = args[i:]
        if not args:
            return []
        if self.terminal and args[0] not in ("konsole",):
            term = "konsole" if which("konsole") else ("xterm" if which("xterm") else None)
            if term == "konsole":
                args = ["konsole", "--profile", "CoreSec", "-e"] + args
            elif term:
                args = [term, "-e"] + args
        return args

    def launch(self) -> bool:
        args = self.command()
        if not args:
            return False
        if self.try_exec and not which(self.try_exec):
            return False
        # gio launch handles Paths, DBus activation and field codes robustly when available.
        if self.path and which("gio"):
            try:
                r = subprocess.run(["gio", "launch", self.path], cwd=str(Path.home()), stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
                if r.returncode == 0:
                    return True
            except Exception:
                pass
        if not which(args[0]) and not Path(args[0]).exists():
            if self.path and which("gtk-launch"):
                try:
                    return subprocess.run(["gtk-launch", self.desktop_id.replace(".desktop", "")],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
                except Exception:
                    return False
            return False
        return launch_detached(args)


def _localized(values: dict[str, str], key: str) -> str:
    lang = os.environ.get("LANG", "en_US.UTF-8")
    base = lang.split(".")[0]
    short = base.split("_")[0]
    for cand in (f"{key}[{lang}]", f"{key}[{base}]", f"{key}[{short}]", key):
        if cand in values and values[cand]:
            return values[cand]
    return values.get(key, "")


def parse_desktop_file(path: Path, desktop_id: str) -> AppEntry | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    locale = False
    name = ""
    vals: dict[str, str] = {}
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("[") and s.endswith("]"):
            if locale:
                break
            locale = s == "[Desktop Entry]"
            continue
        if not locale or "=" not in s or s.startswith("[Desktop Action"):
            continue
        k, v = s.split("=", 1)
        k, v = k.strip(), v.strip()
        # later locale keys should win for existing base keys
        vals[k] = v
    if vals.get("Type") != "Application":
        return None
    entry = AppEntry(
        desktop_id=desktop_id,
        name=_localized(vals, "Name") or desktop_id,
        comment=_localized(vals, "Comment"),
        generic=_localized(vals, "GenericName"),
        icon=vals.get("Icon", ""),
        exec_line=vals.get("Exec", ""),
        categories=[c for c in vals.get("Categories", "").split(";") if c],
        keywords=[c for c in _localized(vals, "Keywords").split(";") if c],
        terminal=vals.get("Terminal", "false").lower() == "true",
        path=str(path),
        coresec=vals.get("X-CoreSec", "").lower() == "true" or desktop_id.startswith("coresec-"),
        no_display=vals.get("NoDisplay", "false").lower() == "true",
        try_exec=vals.get("TryExec", ""),
        hidden=vals.get("Hidden", "false").lower() == "true",
        coresec_category=vals.get("X-CoreSec-Category", "").strip().lower(),
        tool=vals.get("X-CoreSec-Tool", "false").lower() == "true",
    )
    if not entry.exec_line:
        return None
    entry.display_name = entry.name
    return entry


def discover_apps() -> list[AppEntry]:
    found: dict[str, AppEntry] = {}
    for d in APP_DIRS:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.desktop")):
            if p.stem in found and not found[p.stem].coresec:
                continue
            entry = parse_desktop_file(p, p.stem)
            if entry is None or entry.hidden or entry.no_display:
                continue
            if entry.try_exec and not which(entry.try_exec):
                continue
            if p.stem in found and not (entry.coresec and not found[p.stem].coresec):
                continue
            found[p.stem] = entry
    apps = list(found.values())
    apps.sort(key=lambda a: (0 if a.coresec else 1, a.name.lower()))
    return apps


SETTINGS_IDS = {
    "coresec-settings", "coresec-customize", "coresec-theme", "coresec-effects",
    "coresec-update", "coresec-welcome", "coresec-installer",
    "systemsettings", "kdesystemsettings", "org.kde.systemsettings",
}

# Categories from the CoreSec launcher brief. CoreSec desktop entries declare their
# category with X-CoreSec-Category; third-party applications fall back to their
# freedesktop Categories so every installed app lands somewhere sensible.
# Every security tool category; the combined "Hacking Tools" chip groups these.
HACKING_CATEGORIES = (
    "information-gathering", "network-analysis", "web-security", "exploitation",
    "password-auditing", "wireless", "forensics",
)

CATEGORY_MAP = {
    "all": lambda a: True,
    "hacking": lambda a: a.coresec_category in HACKING_CATEGORIES,
    "information-gathering": lambda a: a.coresec_category == "information-gathering",
    "network-analysis": lambda a: a.coresec_category == "network-analysis",
    "web-security": lambda a: a.coresec_category == "web-security",
    "exploitation": lambda a: a.coresec_category == "exploitation",
    "password-auditing": lambda a: a.coresec_category == "password-auditing",
    "wireless": lambda a: a.coresec_category == "wireless",
    "forensics": lambda a: a.coresec_category == "forensics",
    "development": lambda a: a.coresec_category == "development" or (
        not a.coresec_category and any(c in a.categories for c in ("Development", "IDE", "Science", "Math", "Database"))
    ),
    "utilities": lambda a: a.coresec_category == "utilities" or (
        not a.coresec_category and not a.desktop_id in SETTINGS_IDS and any(
            c in a.categories for c in (
                "Utility", "Accessibility", "FileManager", "Archiving", "TextEditor", "Education",
                "Graphics", "Photography", "AudioVideo", "Audio", "Video", "Player", "WebBrowser",
                "Network", "Internet", "FileTransfer", "RemoteAccess", "Office",
            )
        )
    ),
    "settings": lambda a: a.coresec_category == "settings" or a.desktop_id in SETTINGS_IDS or "Settings" in a.categories,
    "power": lambda a: False,  # built-in session actions, rendered by the launcher
}

CHIPS = [
    ("all", "All Applications"),
    ("hacking", "Hacking Tools"),
    ("information-gathering", "Information Gathering"),
    ("network-analysis", "Network Analysis"),
    ("web-security", "Web Application Security"),
    ("exploitation", "Exploitation Tools"),
    ("password-auditing", "Password Auditing"),
    ("wireless", "Wireless Security"),
    ("forensics", "Digital Forensics"),
    ("development", "Development"),
    ("utilities", "Utilities"),
    ("settings", "Settings"),
    ("power", "Power"),
]

POWER_ACTIONS = [
    ("lock", "Lock Screen", "Lock the current session right now", "system-lock-screen"),
    ("logout", "Log Out", "End the session and return to the CoreSec login screen", "system-log-out"),
    ("suspend", "Suspend", "Suspend to RAM (if supported by this machine)", "system-suspend"),
    ("reboot", "Restart", "Restart the computer", "system-reboot"),
    ("poweroff", "Shut Down", "Power off the computer", "system-shutdown"),
]


def pins_file() -> Path:
    return Path.home() / ".config" / "coresec" / "launcher-pins.json"


def load_pins() -> list[str]:
    try:
        data = json.loads(pins_file().read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data]
    except Exception:
        pass
    return []


def save_pins(pins: list[str]) -> None:
    try:
        f = pins_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def dock_launchers() -> list[str]:
    """Best-effort read of the dock (icontasks) launcher list from Plasma's config."""
    cfg = Path.home() / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
    out: list[str] = []
    try:
        for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s.startswith("launchers=") and "icontasks" not in s:
                vals = [v.strip() for v in s.split("=", 1)[1].split(",") if v.strip()]
                if any(v.startswith("applications:") for v in vals):
                    out = vals
    except Exception:
        pass
    return out


class AppCard(QFrame):
    activated = pyqtSignal(object)
    hovered = pyqtSignal(object)
    toggle_pin = pyqtSignal(object)
    dock_action = pyqtSignal(object)

    def __init__(self, entry: AppEntry, parent=None, pinned: bool = False, in_dock: bool = False):
        super().__init__(parent)
        self.entry = entry
        self.pinned = pinned
        self.in_dock = in_dock
        self.setObjectName("AppCard")
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(116)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(7)
        top = QHBoxLayout()
        top.setSpacing(10)
        icon = QLabel()
        icon.setFixedSize(44, 44)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pm = entry.icon_pixmap(40)
        if pm is not None:
            icon.setPixmap(pm)
        top.addWidget(icon)
        badge_text = "PINNED" if pinned else ("CORESEC" if entry.coresec else "")
        badge = make_label(badge_text, "Kicker", 4, 600, "JetBrains Mono", 1.3,
                           color=load_tokens()["accent2_text"] if (entry.coresec or pinned) else None)
        top.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        if entry.desktop_id.startswith("action-"):
            badge.setText("SESSION")
        top.addStretch(1)
        v.addLayout(top)
        name = make_label(entry.name, "CardTitle", 8, 600, "Space Grotesk", wrap=True)
        v.addWidget(name)
        desc = entry.comment or entry.generic or "Application"
        sub = make_label(desc, "CardSub", 6, 400, wrap=True)
        sub.setMaximumHeight(34)
        v.addWidget(sub)
        self.setToolTip(entry.comment or entry.name)
        self._apply_style()

    def _apply_style(self):
        t = load_tokens()
        selected = bool(self.property("selected"))
        border = t["accent"] if selected else t["border"]
        bg = t["surface2"] if selected else t["surface"]
        self.setStyleSheet(
            f"QFrame#AppCard {{ background: {bg}; border: 1px solid {border}; border-radius: 14px; }}"
            f"QFrame#AppCard:hover {{ background: {t['surface2']}; border: 1px solid {t['accent']}; }}"
        )
        self.setStyleSheet(self.styleSheet())

    def set_selected(self, on: bool):
        if bool(self.property("selected")) != on:
            self.setProperty("selected", on)
            self._apply_style()

    def enterEvent(self, e):
        self.hovered.emit(self)
        super().enterEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.entry)
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        if self.entry.desktop_id.startswith("action-"):
            return
        menu = QMenu(self)
        pin_act = menu.addAction("Unpin from launcher" if self.pinned else "Pin to top of launcher")
        dock_act = menu.addAction("Remove from dock" if self.in_dock else "Pin to dock")
        chosen = menu.exec(e.globalPos())
        if chosen == pin_act:
            self.toggle_pin.emit(self.entry)
        elif chosen == dock_act:
            self.dock_action.emit(self.entry)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit(self.entry)
        else:
            super().keyPressEvent(e)


class LogoMark(QWidget):
    def __init__(self, path: Path | None, size: int = 54, parent=None):
        super().__init__(parent)
        self.pm = QPixmap(str(path)) if path and path.exists() else None
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.pm and not self.pm.isNull():
            pm = self.pm.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((self.width() - pm.width()) // 2, (self.height() - pm.height()) // 2, pm)
        p.end()


class CommandCenter(QMainWindow):
    def __init__(self, initial_query: str = ""):
        super().__init__()
        self.t = load_tokens()
        self.apps = discover_apps()
        self.pins: list[str] = load_pins()
        self.dock_ids: set[str] = set()
        self.cards: list[AppCard] = []
        self.filtered: list[AppEntry] = []
        self.active_index = 0
        self.category = "all"
        self.setWindowTitle("CoreSec Command Center")
        self.setWindowIcon(QIcon(str(asset("coresec-emblem-light.png") or "")))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(1240, 800)
        self._build()
        self._center()
        self.search.setFocus()
        if initial_query:
            self.search.setText(initial_query)
        self._render()
        self._start_clock()

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.close)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: (self.search.clear(), self.search.setFocus()))

    def _center(self):
        screen = QApplication.primaryScreen()
        if screen is not None:
            g = screen.availableGeometry()
            w = min(1240, max(900, g.width() - 120))
            h = min(800, max(640, g.height() - 100))
            self.resize(w, h)
            self.move(g.x() + (g.width() - w) // 2, g.y() + (g.height() - h) // 2)

    def _build(self):
        t = self.t
        root = QWidget()
        root.setObjectName("CCRoot")
        root.setStyleSheet(
            "QWidget#CCRoot { background: transparent; }"
            f"QWidget#CCSheet {{ background: {t['surface']}; border: 1px solid {t['border_hi']}; border-radius: 24px; }}"
        )
        self.setCentralWidget(root)
        rl = QVBoxLayout(root)
        rl.setContentsMargins(18, 18, 18, 18)
        sheet = QWidget()
        sheet.setObjectName("CCSheet")
        sheet.setStyleSheet(f"QWidget#CCSheet {{ background: {t['surface']}; border: 1px solid {t['border_hi']}; border-radius: 24px; }}")
        rl.addWidget(sheet)
        outer = QHBoxLayout(sheet)
        outer.setContentsMargins(30, 24, 26, 24)
        outer.setSpacing(22)

        # ---------------- left / main ----------------
        left = QVBoxLayout()
        left.setSpacing(14)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(LogoMark(asset("coresec-emblem-light.png"), 52))
        brand = QVBoxLayout()
        brand.setSpacing(1)
        brand.addWidget(make_label("COMMAND CENTER", "Kicker", 5, 600, "JetBrains Mono", 3.0))
        tagline = make_label("CoreSec Linux", "H1", 15, 600, "Space Grotesk", -0.4)
        brand.addWidget(tagline)
        head.addLayout(brand)
        head.addStretch(1)
        live_txt = "LIVE MEDIUM" if is_live() else "INSTALLED SYSTEM"
        pill = make_label(live_txt, "PillGreen" if is_live() else "Pill")
        head.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self.clock_label = make_label("", "Mono", 9, 500, color=t["muted"])
        head.addWidget(self.clock_label, 0, Qt.AlignmentFlag.AlignVCenter)
        left.addLayout(head)

        search_row = QHBoxLayout()
        search_row.setSpacing(10)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Search applications, actions and settings…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(48)
        self.search.setFont(make_font("Inter", 11))
        self.search.setStyleSheet(
            f"QLineEdit#Search {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border_hi']}; border-radius: 14px; padding: 0 16px; font-size: 15px; }}"
            f"QLineEdit#Search:focus {{ border: 1px solid {t['accent']}; background: {t['surface3']}; }}"
        )
        self.search.textChanged.connect(self._on_search)
        self.search.returnPressed.connect(self._launch_selected)
        search_row.addWidget(self.search, 1)
        minimize_btn = make_button("−  Minimize", "ghost")
        minimize_btn.setToolTip("Minimize CoreSec Command Center")
        minimize_btn.clicked.connect(self.showMinimized)
        search_row.addWidget(minimize_btn)
        close_btn = make_button("×  Exit", "ghost")
        close_btn.setToolTip("Close CoreSec Command Center (Esc)")
        close_btn.clicked.connect(self.close)
        search_row.addWidget(close_btn)
        left.addLayout(search_row)

        chips = QGridLayout()
        chips.setHorizontalSpacing(7)
        chips.setVerticalSpacing(6)
        self.chip_buttons: dict[str, QPushButton] = {}
        for i, (key, label) in enumerate(CHIPS):
            b = make_button(label, "chip")
            b.setCheckable(True)
            b.setChecked(key == "all")
            b.clicked.connect(lambda _=False, k=key: self._set_category(k))
            self.chip_buttons[key] = b
            chips.addWidget(b, i // 4, i % 4)
        for col in range(4):
            chips.setColumnStretch(col, 1)
        left.addLayout(chips)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background: transparent;")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 4, 6, 6)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.grid_host)
        left.addWidget(self.scroll, 1)

        self.footer_hint = make_label("", "Muted", 7)
        left.addWidget(self.footer_hint)
        outer.addLayout(left, 1)

        # ---------------- right panel ----------------
        right = QFrame()
        right.setFixedWidth(292)
        right.setStyleSheet(
            f"QFrame#CCRight {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 18px; }}"
            f"QLabel {{ background: transparent; }}"
        )
        right.setObjectName("CCRight")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(18, 18, 18, 18)
        rv.setSpacing(11)
        rv.addWidget(make_label("QUICK ACCESS", "Kicker", 5, 600, "JetBrains Mono", 2.0))

        quick = [
            ("Customization Center", "coresec-customize", "coresec-customize"),
            ("System Monitor", "coresec-monitor", "coresec-monitor"),
            ("Network Monitor", "coresec-network", "coresec-network"),
            ("Update Manager", "coresec-update", "coresec-update"),
            ("Theme Manager", "coresec-theme", "coresec-theme"),
            ("Visual Effects", "coresec-effects", "coresec-effects"),
            ("CoreSec Settings", "coresec-settings", "coresec-settings"),
            ("File Manager", "coresec-files", "coresec-files"),
            ("CoreSec Terminal", "coresec-terminal", "coresec-terminal"),
        ]
        for title, cmd, icon_name in quick:
            b = QPushButton(title)
            b.setProperty("variant", "quick")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumHeight(38)
            ic = QIcon.fromTheme(icon_name)
            if ic.isNull():
                p = Path("/usr/share/coresec/app-icons") / f"{icon_name.split()[0]}.png"
                if p.exists():
                    ic = QIcon(str(p))
            if not ic.isNull():
                b.setIcon(ic)
                b.setIconSize(QSize(22, 22))
            b.setStyleSheet(
                f"QPushButton {{ text-align: left; padding: 8px 12px; border-radius: 10px; background: transparent; border: 1px solid transparent; color: {t['text']}; font-weight: 500; }}"
                f"QPushButton:hover {{ background: {t['surface3']}; border-color: {t['border_hi']}; }}"
                f"QPushButton:pressed {{ background: {t['accent']}; }}"
            )
            b.clicked.connect(lambda _=False, c=cmd: self._run_quick(c))
            rv.addWidget(b)

        rv.addSpacing(4)
        self.sys_card = Card(margins=(0, 0, 0, 0), spacing=5)
        self.sys_card.setStyleSheet("QFrame#Card { background: transparent; border: none; }")
        rv.addWidget(self.sys_card)
        rv.addStretch(1)

        rv.addWidget(make_label("SESSION", "Kicker", 5, 600, "JetBrains Mono", 2.0))
        power_row = QHBoxLayout()
        power_row.setSpacing(8)
        for label, action in [("Lock", "lock"), ("Log Out", "logout"), ("Restart", "reboot"), ("Power", "poweroff")]:
            b = make_button(label, "ghost")
            b.setStyleSheet(
                f"QPushButton {{ padding: 7px 8px; font-size: 12px; border-radius: 9px; background: {t['surface3']}; border: 1px solid {t['border']}; color: {t['muted']}; }}"
                f"QPushButton:hover {{ color: {t['text']}; border-color: {t['accent']}; }}"
            )
            b.clicked.connect(lambda _=False, a=action: self._session_action(a))
            power_row.addWidget(b)
        rv.addLayout(power_row)
        rv.addWidget(make_label(f"CoreSec Linux · {TAGLINE}", "Dim", 6, wrap=True))
        rv.addWidget(make_label("Right-click an application to pin it to the launcher or the dock.", "Dim", 6, wrap=True))
        outer.addWidget(right)

    def _run_quick(self, cmd: str):
        if which(cmd):
            launch_detached([cmd])
        self.close()

    def _start_clock(self):
        self._tick()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)

    def _tick(self):
        now = time.localtime()
        self.clock_label.setText(time.strftime("%a %d %b   %H:%M:%S", now))
        if hasattr(self, "sys_card"):
            # System card is rebuilt only at start; update uptime/load labels in place.
            try:
                load = os.getloadavg()
                self._sys_load.setText(f"{load[0]:.2f}  {load[1]:.2f}  {load[2]:.2f}")
                up = int(float(Path("/proc/uptime").read_text().split()[0]))
                d, rem = divmod(up, 86400)
                h, rem = divmod(rem, 3600)
                m, _ = divmod(rem, 60)
                self._sys_up.setText((f"{d}d " if d else "") + f"{h}h {m}m")
            except Exception:
                pass

    def _populate_system_card(self):
        # Build once; labels updated by the timer.
        sc = self.sys_card
        for i in reversed(range(sc.v.count())):
            item = sc.v.takeAt(i)
            if item.widget():
                item.widget().deleteLater()
        sc.v.addWidget(make_label("THIS SYSTEM", "Kicker", 5, 600, "JetBrains Mono", 2.0))
        info = [
            ("Host", socket.gethostname()),
            ("Kernel", os.uname().release[:26]),
            ("Load avg", "—"),
            ("Uptime", "—"),
            ("Session", os.environ.get("XDG_SESSION_TYPE", "tty").upper()),
        ]
        self._sys_load = None
        self._sys_up = None
        for key, val in info:
            row = QHBoxLayout()
            k = make_label(key, "Muted", 7)
            v = make_label(val, "Mono", 7, 500, color=self.t["text"])
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(k)
            row.addStretch(1)
            row.addWidget(v)
            sc.v.addLayout(row)
            if key == "Load avg":
                self._sys_load = v
            elif key == "Uptime":
                self._sys_up = v

    def showEvent(self, e):
        super().showEvent(e)
        self._populate_system_card()
        self._tick()
        if animations_enabled():
            self.setWindowOpacity(0.0)
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(170)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.start()
            self._opacity_anim = anim

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
        elif e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Right):
            self._move_selection(1 if e.key() == Qt.Key.Key_Down else 1)
        elif e.key() in (Qt.Key.Key_Up,):
            self._move_selection(-1)
        elif e.key() in (Qt.Key.Key_PageDown,):
            self._move_selection(4)
        elif e.key() in (Qt.Key.Key_PageUp,):
            self._move_selection(-4)
        else:
            super().keyPressEvent(e)

    def _move_selection(self, delta: int):
        if not self.cards:
            return
        cols = max(1, self._columns())
        if delta in (1, -1):
            step = 1 if delta == 1 else -1
        else:
            step = delta
        self._select((self.active_index + step) % len(self.cards))

    def _columns(self) -> int:
        # The grid is 4 columns on normal windows; keep fixed for predictable keyboard nav.
        return 3

    def _select(self, idx: int):
        if not self.cards:
            return
        idx = max(0, min(len(self.cards) - 1, idx))
        for i, c in enumerate(self.cards):
            c.set_selected(i == idx)
        self.active_index = idx
        self.cards[idx].scrollIntoView if False else self.scroll.ensureWidgetVisible(self.cards[idx], 20, 30)

    def _set_category(self, key: str):
        self.category = key
        for k, b in self.chip_buttons.items():
            b.setChecked(k == key)
        self._render()

    def _on_search(self, _text: str):
        self._render()

    def _render(self):
        # Clear existing cards.
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.cards = []
        q = self.search.text().strip().lower()
        cat_filter = CATEGORY_MAP.get(self.category, lambda a: True)
        matches = []
        for app in self.apps:
            if not cat_filter(app):
                continue
            if q:
                blob = app.search_blob
                tokens = q.split()
                if not all(tok in blob for tok in tokens):
                    continue
                name = app.name.lower()
                score = 0
                if name.startswith(q):
                    score += 100
                elif q in name:
                    score += 60
                if app.coresec:
                    score += 30
                score += len([t for t in tokens if t in name]) * 10
                matches.append((score, app))
            else:
                matches.append((0 if app.coresec else (1 if app.categories else 2), app))
        matches.sort(key=lambda pair: (pair[0], pair[1].name.lower()))
        self.filtered = [a for _, a in matches]
        if self.category == "power":
            actions = [
                AppEntry(desktop_id=f"action-{key}", name=name, comment=comment, icon=icon, exec_line="true")
                for key, name, comment, icon in POWER_ACTIONS
            ]
            if q:
                actions = [a for a in actions if all(tok in a.search_blob for tok in q.split())]
            self.filtered = actions
        elif not q and self.category == "all":
            # Pinned applications first, then CoreSec apps, then everything else.
            def _rank(a: AppEntry):
                pinned = a.desktop_id in self.pins
                if pinned:
                    return (0, self.pins.index(a.desktop_id) if a.desktop_id in self.pins else 99, a.name.lower())
                return (0 if a.coresec else 1, 0, a.name.lower())

            self.filtered = sorted(self.filtered, key=_rank)
        else:
            # Pinned applications float to the top inside any category or search too.
            self.filtered = sorted(
                self.filtered,
                key=lambda a: (0 if a.desktop_id in self.pins else 1, 0 if a.coresec else 1, a.name.lower()),
            )

        self.dock_ids = set()
        for v in dock_launchers():
            if v.startswith("applications:"):
                self.dock_ids.add(v.split(":", 1)[1])

        cols = 3
        for i, app in enumerate(self.filtered[:72]):
            card = AppCard(app, pinned=app.desktop_id in self.pins, in_dock=app.desktop_id in self.dock_ids)
            card.activated.connect(self._launch)
            card.hovered.connect(lambda c: self._select(self.cards.index(c)) if c in self.cards else None)
            card.toggle_pin.connect(self._toggle_pin)
            card.dock_action.connect(self._dock_toggle)
            self.cards.append(card)
            self.grid.addWidget(card, i // cols, i % cols)
        if not self.filtered:
            empty = Card(margins=(22, 22, 22, 22), spacing=6)
            empty.setStyleSheet(f"QFrame#Card {{ background: {self.t['surface2']}; border: 1px dashed {self.t['border_hi']}; border-radius: 14px; }}")
            empty.v.addWidget(make_label("No matching applications", "CardTitle"))
            empty.v.addWidget(make_label("Try a different search or category. CoreSec apps start with “coresec-”.", "CardSub", wrap=True))
            self.grid.addWidget(empty, 0, 0, 1, cols)
        self.active_index = 0
        if self.cards:
            self._select(0)
        self.footer_hint.setText(
            f"  {len(self.filtered)} applications   ·   Type to filter   ·   Enter launches the highlighted application   ·   Esc closes"
        )

    def _launch_selected(self):
        if self.cards:
            self._launch(self.cards[self.active_index].entry)

    def _toggle_pin(self, entry: AppEntry):
        pins = load_pins()
        if entry.desktop_id in pins:
            pins = [p for p in pins if p != entry.desktop_id]
        else:
            pins.insert(0, entry.desktop_id)
        save_pins(pins)
        self.pins = pins
        self._render()

    def _dock_toggle(self, entry: AppEntry):
        action = "remove" if entry.desktop_id in self.dock_ids else "add"
        helper = which("coresec-dock-pin")
        ok = False
        if helper:
            rc, out, err = run_cmd([helper, action, entry.desktop_id], timeout=15)
            ok = rc == 0
            if not ok:
                self.footer_hint.setText(f"  Could not update the dock: {(err or out).strip()[:120]}")
        if ok:
            verb = "pinned to" if action == "add" else "removed from"
            self.footer_hint.setText(f"  {entry.name} {verb} the dock.")
            self._render()

    def _launch(self, entry: AppEntry):
        if entry.desktop_id.startswith("action-"):
            self._session_action(entry.desktop_id.split("-", 1)[1])
            return
        if entry.launch():
            self.close()
        else:
            self.footer_hint.setText(f"  Could not launch {entry.name}. Check that it is installed.")

    def _session_action(self, action: str):
        if action == "lock":
            if which("loginctl"):
                run_cmd(["loginctl", "lock-session"], timeout=4)
            elif which("qdbus6"):
                run_cmd(["qdbus6", "org.kde.screensaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.Lock"], timeout=4)
        elif action == "suspend":
            if which("systemctl"):
                run_cmd(["systemctl", "suspend"], timeout=5)
        elif action in ("logout", "reboot", "poweroff"):
            method = {"logout": "logout", "reboot": "reboot", "poweroff": "powerOff"}[action]
            ok = False
            if which("qdbus6"):
                rc, _, _ = run_cmd(["qdbus6", "org.kde.Shutdown", "/Shutdown", f"org.kde.Shutdown.{method}"], timeout=4)
                ok = rc == 0
            if not ok and which("loginctl"):
                rc, _, _ = run_cmd(["loginctl", method], timeout=4)
                ok = rc == 0
            if not ok and which("systemctl"):
                run_cmd(["systemctl", {"logout": "exit", "reboot": "reboot", "poweroff": "poweroff"}[action]], timeout=4)
        self.close()


def main() -> int:
    query = ""
    args = sys.argv[1:]
    if "--query" in args:
        try:
            query = args[args.index("--query") + 1]
        except IndexError:
            query = ""
    elif args and not args[0].startswith("-"):
        query = args[0]
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.CommandCenter")
    apply_style(app, "CoreSec Command Center")
    w = CommandCenter(query)
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
