#!/usr/bin/env python3
"""CoreSec Customization Center — one glass window for every CoreSec desktop setting.

Everything here is usable without a terminal: appearance, desktop and lock-screen
wallpapers, the lock-screen depth effect (auto segmentation or a manual mask),
icon/cursor theme, dock, top bar, widgets, animations, glass intensity, accent
colour, fonts, network, Bluetooth, power, security and the development toolchain.

All values shown are read live from the system; all changes are applied through
the same supported tools the rest of CoreSec Linux uses (plasma-apply-*, kwriteconfig6,
Plasma scripting via qdbus6, NetworkManager, power-profiles-daemon, and the audited
`coresec-lockscreen-apply` helper for the SDDM lock screen).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFormLayout,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSlider,
    QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.wallpaper_safety import normalize_wallpaper_image  # noqa: E402
from corelib.coresec_ui import (  # noqa: E402
    Card, CoreSecWindow, TAGLINE, apply_style, asset, launch_detached, load_tokens,
    make_button, make_label, open_system_settings, run_cmd, which,
)

HOME = Path.home()
CFG = HOME / ".config" / "coresec"
STATE = CFG / "screen-state.json"
LOCK_HELPER = "/usr/local/bin/coresec-lockscreen-apply"
KWRITE = "kwriteconfig6"

# Built-in lock-screen wallpapers shipped in /usr/share/backgrounds/coresec.
# The first entry (empty file name) is the hand-crafted CoreSec Pearl-Dawn Lake artwork
# that is compiled into the SDDM theme itself, so the lock screen always has a wallpaper
# even before the user picks anything.
LOCK_PRESETS = [
    ("CoreSec Pearl-Dawn Lake (built-in default)", ""),
    ("CoreSec Landscape", "coresec-landscape.jpg"),
]

ACCENTS = {
    "Pearl Glass": {"accent": "#DCE6F0", "accent_hi": "#FFFFFF", "accent2": "#C9D5E3", "accent2_text": "#E6EDF5"},
    "Silver Mist": {"accent": "#C7D0D9", "accent_hi": "#F1F5F8", "accent2": "#AEB9C4", "accent2_text": "#DDE5EC"},
    "Warm Frost": {"accent": "#E9E1D6", "accent_hi": "#FFF9F0", "accent2": "#D8CCBC", "accent2_text": "#F2EADF"},
    "Sage Frost": {"accent": "#CFDCD2", "accent_hi": "#F2F8F3", "accent2": "#B4C8BA", "accent2_text": "#E1ECE4"},
    "Rose Quartz": {"accent": "#E6D2D6", "accent_hi": "#FFF4F6", "accent2": "#D3B5BC", "accent2_text": "#F1E1E5"},
}

ANIMATION_PROFILES = {
    "Cinematic": ("cinematic", "Full glass: blur, wobbly windows, magic lamp, animated wallpaper. Recommended on real GPUs."),
    "Balanced": ("balanced", "Blur and animations on, lighter wallpaper motion. Recommended for modern laptops."),
    "Performance": ("performance", "Blur and heavy animations off. Recommended for virtual machines and software rendering."),
}


def hex_to_rgb(text: str) -> str:
    c = QColor(text)
    return f"{c.red()},{c.green()},{c.blue()}"


def wallpaper_glass_tint(path) -> tuple[str, str, str] | None:
    """Derive three subtle smoky-glass gradient colours from a wallpaper image.

    The hue of the wallpaper tints the neutral CoreSec glass while the luminance
    stays dark enough for white panel text to remain readable on any background.
    """
    try:
        from PIL import Image

        with Image.open(path) as im:
            im.thumbnail((96, 56), Image.Resampling.BOX)
            im = im.convert("RGB")
            pixels = list(im.getdata())
        if not pixels:
            return None
        n = float(len(pixels))
        r = sum(p[0] for p in pixels) / n
        g = sum(p[1] for p in pixels) / n
        b = sum(p[2] for p in pixels) / n
    except Exception:
        return None
    mx = max(r, g, b)
    if mx <= 1.0:
        return None
    hr, hg, hb = r / mx, g / mx, b / mx
    bases = ((34, 40, 49), (20, 25, 32), (11, 15, 21))
    out = []
    for br, bg, bb in bases:
        lvl = max(br, bg, bb)
        cr = int(round(0.6 * br + 0.4 * lvl * hr))
        cg = int(round(0.6 * bg + 0.4 * lvl * hg))
        cb = int(round(0.6 * bb + 0.4 * lvl * hb))
        out.append(f"#{max(0, min(255, cr)):02x}{max(0, min(255, cg)):02x}{max(0, min(255, cb)):02x}")
    return out[0], out[1], out[2]


def read_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_state(data: dict) -> None:
    CFG.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)


def read_theme_json() -> dict:
    try:
        return json.loads((CFG / "theme.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_theme_json(data: dict) -> None:
    CFG.mkdir(parents=True, exist_ok=True)
    (CFG / "theme.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def plasma_script(script: str) -> bool:
    """Run a Plasma desktop scripting snippet (best effort; returns success)."""
    for cmd in (
        ["qdbus6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script],
        ["qdbus", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script],
    ):
        if which(cmd[0]):
            rc, _, _ = run_cmd(cmd, timeout=8)
            if rc == 0:
                return True
    return False


def kwrite(file: str, group: str, key: str, value: str) -> bool:
    if which(KWRITE):
        rc, _, _ = run_cmd([KWRITE, "--file", file, "--group", group, "--key", key, value], timeout=6)
        return rc == 0
    return False


def run_sudo_helper(args: list[str], timeout: float = 150.0) -> tuple[int, str, str]:
    if not which("sudo"):
        return 127, "", "sudo is not available"
    rc, out, err = run_cmd(["sudo", "-n", LOCK_HELPER, *args], timeout=timeout)
    if rc != 0 and ("password" in err.lower() or rc == 1 and "sudo" in err.lower()):
        # fall back to an interactive terminal prompt through pkexec-less sudo -A isn't reliable;
        # ask the user's consent via sudo in a terminal instead.
        return rc, out, err or "administrator permission is required"
    return rc, out, err


class CustomizeWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Customization Center",
            "PERSONALIZE",
            "Customization Center",
            "Tune every part of CoreSec Linux — glass, wallpaper, lock screen, widgets, and system tools.",
            window_icon="coresec-customize",
            min_size=(1240, 860),
        )
        self.t = load_tokens()
        self.lock_state: dict = {}
        self._build_pages()
        self.refresh_lock_state()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(4000)

    # ------------------------------------------------------------------ helpers
    def _page(self, layout: QVBoxLayout):
        layout.setSpacing(14)
        return self.scroll_page(layout)

    def _card(self, title: str, subtitle: str = "") -> tuple[Card, QVBoxLayout]:
        card = Card(margins=(22, 18, 22, 18), spacing=10)
        card.v.addWidget(make_label(title.upper(), "Kicker", 5, 600, "JetBrains Mono", 2.0))
        if subtitle:
            card.v.addWidget(make_label(subtitle, "Muted", 7, wrap=True))
        body = QVBoxLayout()
        body.setSpacing(10)
        card.v.addLayout(body)
        return card, body

    def _hint(self, text: str) -> QLabel:
        lbl = make_label(text, "Muted", 7, wrap=True)
        return lbl

    def _notify(self, title: str, text: str, error: bool = False):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Icon.Warning if error else QMessageBox.Icon.Information)
        box.exec()

    def _refresh_combo(self, combo: QComboBox, items: list[str], current: str = ""):
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        if current in items:
            combo.setCurrentText(current)
        combo.blockSignals(False)

    # ------------------------------------------------------------------ pages
    def _build_pages(self):
        self.add_page("Appearance", self._page_appearance())
        self.add_page("Wallpaper", self._page_wallpaper())
        self.add_page("Lock Screen", self._page_lock())
        self.add_page("Icon Theme", self._page_icons())
        self.add_page("Dock", self._page_dock())
        self.add_page("Top Bar", self._page_topbar())
        self.add_page("Widgets", self._page_widgets())
        self.add_page("Animations", self._page_animations())
        self.add_page("Glass Intensity", self._page_glass())
        self.add_page("Accent Color", self._page_accent())
        self.add_page("Fonts", self._page_fonts())
        self.add_page("Network", self._page_network())
        self.add_page("Bluetooth", self._page_bluetooth())
        self.add_page("Power", self._page_power())
        self.add_page("Security", self._page_security())
        self.add_page("Development", self._page_developers())

    # ---- Appearance -----------------------------------------------------------
    def _page_appearance(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("CoreSec Look & Feel", "The CoreSec Glass palette: deep smoky glass surfaces, pearl-white light, white type — no electric accent. Switch between the dark glass and the bright daylight palette.")
        row = QHBoxLayout()
        self.scheme_combo = QComboBox()
        self.scheme_combo.addItems(["CoreSec Glass (dark)", "CoreSec Daylight (light)"])
        self.scheme_combo.setCurrentIndex(1 if read_theme_json().get("light") else 0)
        row.addWidget(self.scheme_combo, 1)
        b = make_button("Apply colour scheme", "primary")
        b.clicked.connect(self._apply_scheme)
        row.addWidget(b)
        body.addLayout(row)
        row2 = QHBoxLayout()
        for label, cmd in (("Theme Manager", "coresec-theme"), ("Visual Effects", "coresec-effects"), ("System Settings", "systemsettings"), ("CoreSec Settings", "coresec-settings")):
            btn = make_button(label, "secondary")
            btn.clicked.connect(lambda _=False, c=cmd: self._launch(c))
            row2.addWidget(btn)
        body.addLayout(row2)
        v.addWidget(card)

        card2, body2 = self._card("Global Theme", "Re-apply the CoreSec Glass look-and-feel (icons, colours, cursor, splash, panels and wallpaper) at any time.")
        row3 = QHBoxLayout()
        btn = make_button("Re-apply CoreSec Glass look-and-feel", "primary")
        btn.clicked.connect(self._reapply_lnf)
        row3.addWidget(btn)
        row3.addStretch(1)
        body2.addLayout(row3)
        v.addWidget(card2)
        v.addStretch(1)
        return self._wrap(v)

    def _wrap(self, layout: QVBoxLayout) -> QWidget:
        layout.setSpacing(14)
        return self.scroll_page(layout)

    def _apply_scheme(self):
        light = self.scheme_combo.currentIndex() == 1
        data = read_theme_json()
        data["light"] = light
        if light:
            data["name"] = "CoreSec Daylight"
        else:
            data["name"] = "CoreSec Glass"
        write_theme_json(data)
        scheme = "CoreSecDaylight" if light else "CoreSecAurora"
        if which("plasma-apply-colorscheme"):
            run_cmd(["plasma-apply-colorscheme", scheme], timeout=10)
        kwrite("kdeglobals", "General", "ColorScheme", scheme)
        self._notify("Colour scheme", f"Applied {scheme}. CoreSec applications pick up the change the next time they start.")

    def _reapply_lnf(self):
        if which("plasma-apply-lookandfeel"):
            rc, out, err = run_cmd(["plasma-apply-lookandfeel", "-a", "org.coresec.aurora"], timeout=20)
            if rc == 0:
                self._notify("CoreSec Glass", "The CoreSec Glass look-and-feel was re-applied.")
                return
            self._notify("CoreSec Glass", err or out or "Could not apply the look-and-feel.", error=True)
        else:
            self._notify("CoreSec Glass", "plasma-apply-lookandfeel is not installed.", error=True)

    # ---- Wallpaper ------------------------------------------------------------
    def _page_wallpaper(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Desktop Wallpaper", "CoreSec includes one desktop wallpaper. Choose an image you downloaded (including a picture-of-the-day image); it is resized to a safe 4K copy before Plasma loads it.")
        row = QHBoxLayout()
        b = make_button("Choose desktop wallpaper…", "primary")
        b.clicked.connect(self._choose_desktop_wallpaper)
        row.addWidget(b)
        b2 = make_button("Restore CoreSec Landscape wallpaper", "secondary")
        b2.clicked.connect(self._restore_desktop_wallpaper)
        row.addWidget(b2)
        row.addStretch(1)
        body.addLayout(row)
        self.desktop_wall_label = self._hint("")
        body.addWidget(self.desktop_wall_label)
        v.addWidget(card)

        card2, body2 = self._card("Lock Screen Wallpaper", "The lock screen has its own wallpaper, separate from the desktop. Configure it — together with the depth effect — on the Lock Screen page.")
        b4 = make_button("Open Lock Screen settings", "secondary")
        b4.clicked.connect(lambda: self.switch_page(2))
        body2.addWidget(b4, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(card2)
        v.addStretch(1)
        self._update_wallpaper_label()
        return self._wrap(v)

    def _update_wallpaper_label(self):
        st = read_state()
        wp = st.get("desktop_wallpaper") or "/usr/share/backgrounds/coresec/coresec-landscape.jpg (CoreSec default)"
        self.desktop_wall_label.setText(f"Current desktop wallpaper: {wp}")

    def _choose_desktop_wallpaper(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose desktop wallpaper", str(HOME / "Pictures"), "Images (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not path:
            return
        try:
            path = str(normalize_wallpaper_image(path))
        except (OSError, ValueError, RuntimeError) as exc:
            self._notify("Desktop wallpaper", str(exc), error=True)
            return
        ok = False
        if which("plasma-apply-wallpaperimage"):
            rc, out, err = run_cmd(["plasma-apply-wallpaperimage", path], timeout=15)
            ok = rc == 0
        if not ok:
            script = (
                "var d = desktops()[0]; if (d) { d.wallpaperPlugin = 'org.kde.image';"
                " d.currentConfigGroup = ['Wallpaper','org.kde.image','General'];"
                f" d.writeConfig('Image', 'file://{path}'); d.reloadConfig(); }}"
            )
            ok = plasma_script(script)
        if ok:
            st = read_state()
            st["desktop_wallpaper"] = path
            write_state(st)
            self._update_wallpaper_label()
            self._sync_glass_to_wallpaper(path)
            self._notify("Desktop wallpaper", "Wallpaper applied. It persists across logins. The liquid-glass panels and dock re-tint to match it automatically.")
        else:
            self._notify("Desktop wallpaper", "Could not apply the wallpaper. Check that the Plasma desktop session is running.", error=True)

    def _restore_desktop_wallpaper(self):
        self._apply_desktop_wallpaper_path("/usr/share/backgrounds/coresec/coresec-landscape.jpg")

    def _apply_desktop_wallpaper_path(self, path: str):
        ok = False
        if which("plasma-apply-wallpaperimage") and Path(path).exists():
            rc, _, _ = run_cmd(["plasma-apply-wallpaperimage", path], timeout=15)
            ok = rc == 0
        if ok:
            st = read_state()
            st.pop("desktop_wallpaper", None)
            write_state(st)
            self._update_wallpaper_label()
            self._sync_glass_to_wallpaper(path)
            self._notify("Desktop wallpaper", "Restored the CoreSec Landscape wallpaper. The liquid-glass panels and dock re-tint to match it automatically.")
        else:
            self._notify("Desktop wallpaper", "Could not restore the wallpaper.", error=True)

    def _sync_glass_to_wallpaper(self, wallpaper_path: str | None = None):
        """Make the liquid-glass panels/dock adapt immediately to a wallpaper change:
        re-tint the CoreSec glass panel background from the new wallpaper, re-apply the
        theme and tell KWin to re-read its blur/contrast configuration so the smoky glass
        picks up the new colours behind it."""
        clarity = self.panel_alpha_slider.value() if hasattr(self, "panel_alpha_slider") else self._glass_conf()["clarity"]
        try:
            self._write_panel_alpha(clarity, wallpaper_path)
        except Exception:
            pass
        if which("plasma-apply-desktoptheme"):
            run_cmd(["plasma-apply-desktoptheme", "coresec-glass"], timeout=15)
        if which(KWRITE):
            kwrite("kwinrc", "Plugins", "blurEnabled", "true")
            kwrite("kwinrc", "Plugins", "contrastEnabled", "true")
            kwrite("kwinrc", "Effect-blur", "BlurStrength", "8")
            kwrite("kwinrc", "Effect-contrast", "Strength", "2")
        if which("qdbus6"):
            run_cmd(["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"], timeout=6)

    # ---- Lock Screen (+ Depth Effect) ------------------------------------------
    def _page_lock(self) -> QWidget:
        v = QVBoxLayout()

        card, body = self._card("Lock Screen Wallpaper", "The lock screen always shows a built-in CoreSec wallpaper out of the box - no setup needed. Pick another built-in wallpaper below, or choose your own JPG, PNG or WebP image. It is copied into the system lock-screen store so the login screen can display it before anyone signs in. Separate from the desktop wallpaper; persists across reboots.")
        preset_row = QHBoxLayout()
        preset_row.addWidget(make_label("Built-in wallpapers", "Muted", 7))
        self.lock_preset_combo = QComboBox()
        for name, fn in LOCK_PRESETS:
            self.lock_preset_combo.addItem(name, fn)
        preset_row.addWidget(self.lock_preset_combo, 1)
        b0 = make_button("Use built-in wallpaper", "primary")
        b0.clicked.connect(self._apply_lock_preset)
        preset_row.addWidget(b0)
        body.addLayout(preset_row)
        row = QHBoxLayout()
        b1 = make_button("Choose lock screen wallpaper…", "secondary")
        b1.clicked.connect(self._choose_lock_wallpaper)
        row.addWidget(b1)
        b2 = make_button("Restore defaults", "secondary")
        b2.clicked.connect(self._restore_lock_defaults)
        row.addWidget(b2)
        row.addStretch(1)
        body.addLayout(row)
        self.lock_status_label = self._hint("")
        body.addWidget(self.lock_status_label)
        v.addWidget(card)

        card2, body2 = self._card("Depth Effect", "The lock screen renders a pearl-dawn alpine lake as a background layer and the pine headlands and shoreline as a foreground cut-out that moves at a different rate with your pointer, creating real depth. Works with the built-in landscape and with your own wallpaper.")
        self.depth_check = QCheckBox("Enable depth effect (foreground parallax)")
        self.depth_check.setChecked(True)
        self.depth_check.toggled.connect(self._on_depth_toggled)
        body2.addWidget(self.depth_check)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setVerticalSpacing(10)

        self.parallax_slider = QSlider(Qt.Orientation.Horizontal)
        self.parallax_slider.setRange(0, 150)
        self.parallax_slider.setValue(60)
        self.parallax_slider.setSingleStep(5)
        self.parallax_slider.sliderReleased.connect(self._on_parallax_changed)
        form.addRow("Parallax strength", self.parallax_slider)

        self.posx_slider = QSlider(Qt.Orientation.Horizontal)
        self.posx_slider.setRange(0, 100)
        self.posx_slider.setValue(50)
        self.posx_slider.sliderReleased.connect(self._on_position_changed)
        form.addRow("Horizontal position", self.posx_slider)

        self.focusy_slider = QSlider(Qt.Orientation.Horizontal)
        self.focusy_slider.setRange(0, 100)
        self.focusy_slider.setValue(50)
        self.focusy_slider.sliderReleased.connect(self._on_position_changed)
        form.addRow("Vertical position", self.focusy_slider)
        body2.addLayout(form)

        body2.addWidget(make_label("WATERY CLOCK BUBBLE", "Kicker", 5, 600, "JetBrains Mono", 2.0))
        body2.addWidget(self._hint("The lock-screen clock sits in a capsule-shaped transparent bubble with a slow water shimmer. Adjust its length, how clear the glass is, and how much soft frost it carries."))
        form2 = QFormLayout()
        form2.setVerticalSpacing(10)
        self.clockwidth_slider = QSlider(Qt.Orientation.Horizontal)
        self.clockwidth_slider.setRange(320, 1100)
        self.clockwidth_slider.setSingleStep(20)
        self.clockwidth_slider.setValue(560)
        self.clockwidth_slider.sliderReleased.connect(self._on_bubble_changed)
        form2.addRow("Bubble length / width (px)", self.clockwidth_slider)

        self.bubble_slider = QSlider(Qt.Orientation.Horizontal)
        self.bubble_slider.setRange(2, 50)
        self.bubble_slider.setSingleStep(2)
        self.bubble_slider.setValue(14)
        self.bubble_slider.sliderReleased.connect(self._on_bubble_changed)
        form2.addRow("Transparency (lower = clearer water glass)", self.bubble_slider)

        self.frost_slider = QSlider(Qt.Orientation.Horizontal)
        self.frost_slider.setRange(0, 100)
        self.frost_slider.setSingleStep(5)
        self.frost_slider.setValue(30)
        self.frost_slider.sliderReleased.connect(self._on_bubble_changed)
        form2.addRow("Frost / soft blur (0 = crystal, 100 = misty)", self.frost_slider)
        body2.addLayout(form2)

        row2 = QHBoxLayout()
        b3 = make_button("Auto-segment current wallpaper", "secondary")
        b3.setToolTip("Run OpenCV GrabCut on the current lock wallpaper to rebuild the foreground cut-out automatically.")
        b3.clicked.connect(self._segment_current)
        row2.addWidget(b3)
        b4 = make_button("Use manual foreground mask…", "secondary")
        b4.setToolTip("Pick a greyscale PNG mask (white = foreground, black = background) for exact control over what moves in the depth layer.")
        b4.clicked.connect(self._choose_mask)
        row2.addWidget(b4)
        row2.addStretch(1)
        body2.addLayout(row2)
        body2.addWidget(self._hint("Auto-segmentation is heuristic and works best with a clear subject in the lower-centre of the frame. If the result is imperfect, export a black/white PNG mask from any image editor (white where the person/ridge is) and choose it here — the lock screen then builds the depth layer from your mask."))
        v.addWidget(card2)
        v.addStretch(1)
        return self._wrap(v)

    def refresh_lock_state(self):
        try:
            rc, out, err = run_cmd([LOCK_HELPER, "status"], timeout=8)
            data = json.loads(out) if rc == 0 and out.strip() else {}
        except Exception:
            data = {}
        self.lock_state = data or {}
        s = self.lock_state
        wp = s.get("wallpaper") or "CoreSec pearl-dawn lake landscape (built-in)"
        fg = s.get("foreground") or ""
        if s.get("wallpaper"):
            fg_txt = "custom depth layer: " + (Path(fg).name if fg else "none (auto-segmentation not available)")
        else:
            fg_txt = "built-in foreground layer: " + ("pine headlands + shore" if fg else "disabled / not generated")
        if hasattr(self, "lock_status_label"):
            self.lock_status_label.setText(f"Lock wallpaper: {wp}\nDepth layer: {fg_txt}\nMask: {s.get('mask') or 'none'}   ·   Parallax: {s.get('parallax', 0.6)}\nClock bubble: {int(s.get('clock_width', 560) or 560)} px wide  ·  glass {int(round(float(s.get('bubble_alpha', 0.14) or 0.14) * 100))}%  ·  frost {int(round(float(s.get('bubble_blur', 0.30) or 0.30) * 100))}%")
            self.depth_check.blockSignals(True)
            self.parallax_slider.blockSignals(True)
            self.posx_slider.blockSignals(True)
            self.focusy_slider.blockSignals(True)
            self.depth_check.setChecked(bool(s.get("depth", True)))
            self.parallax_slider.setValue(int(float(s.get("parallax", 0.6)) * 100))
            self.posx_slider.setValue(int(s.get("pos_x", 50)))
            self.focusy_slider.setValue(int(s.get("focus_y", 50)))
            for w in (self.depth_check, self.parallax_slider, self.posx_slider, self.focusy_slider):
                w.blockSignals(False)
            if hasattr(self, "clockwidth_slider"):
                for w in (self.clockwidth_slider, self.bubble_slider, self.frost_slider):
                    w.blockSignals(True)
                self.clockwidth_slider.setValue(int(s.get("clock_width", 560) or 560))
                self.bubble_slider.setValue(int(round(float(s.get("bubble_alpha", 0.14) or 0.14) * 100)))
                self.frost_slider.setValue(int(round(float(s.get("bubble_blur", 0.30) or 0.30) * 100)))
                for w in (self.clockwidth_slider, self.bubble_slider, self.frost_slider):
                    w.blockSignals(False)

    def _run_lock_helper(self, args: list[str], busy: str = ""):
        if busy:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            self.statusBar().showMessage(busy)
            QApplication.processEvents()
        try:
            rc, out, err = run_sudo_helper(args)
        finally:
            if busy:
                QApplication.restoreOverrideCursor()
                self.statusBar().clearMessage()
        self.refresh_lock_state()
        if rc != 0:
            self._notify("Lock screen", (err or out or "The change could not be applied.").strip() + "\n\nIf this is an installed system, make sure your user is in the 'wheel' group (the lock screen helper is pre-authorized for wheel via sudoers).", error=True)
            return False
        return True

    def _choose_lock_wallpaper(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose lock screen wallpaper", str(HOME / "Pictures"), "Images (*.jpg *.jpeg *.png *.webp)")
        if not path:
            return
        try:
            path = str(normalize_wallpaper_image(path))
        except (OSError, ValueError, RuntimeError) as exc:
            self._notify("Lock screen", str(exc), error=True)
            return
        args = ["apply", "--wallpaper", path]
        if not self.depth_check.isChecked():
            args += ["--depth", "off"]
        if self._run_lock_helper(args, "Importing wallpaper and computing the depth layer…"):
            self._notify("Lock screen", "Lock screen wallpaper applied. It is stored system-wide and persists across reboots.\n\nThe new look is shown the next time the lock screen / login screen is displayed (log out or reboot to preview it).")

    def _apply_lock_preset(self):
        fn = self.lock_preset_combo.currentData() or ""
        name = self.lock_preset_combo.currentText()
        if not fn:
            self._restore_lock_defaults()
            return
        path = f"/usr/share/backgrounds/coresec/{fn}"
        if not Path(path).exists():
            self._notify("Lock screen", f"The built-in wallpaper {fn} is missing from this system.", error=True)
            return
        args = ["apply", "--wallpaper", path]
        if not self.depth_check.isChecked():
            args += ["--depth", "off"]
        if self._run_lock_helper(args, "Applying the built-in lock-screen wallpaper."):
            self._notify("Lock screen", f"{name} is now the lock-screen wallpaper. It is applied automatically the next time the lock screen / login screen is shown - nothing else to choose.")

    def _restore_lock_defaults(self):
        if self._run_lock_helper(["restore"]):
            self._notify("Lock screen", "Restored the built-in CoreSec landscape artwork, watery clock bubble and default depth settings.")

    def _on_depth_toggled(self, checked: bool):
        self._run_lock_helper(["apply", "--depth", "on" if checked else "off"])

    def _on_parallax_changed(self):
        self._run_lock_helper(["apply", "--parallax", f"{self.parallax_slider.value() / 100.0:.2f}"])

    def _on_position_changed(self):
        self._run_lock_helper(["apply", "--pos-x", str(self.posx_slider.value()), "--focus-y", str(self.focusy_slider.value())])

    def _on_bubble_changed(self):
        args = [
            "apply",
            "--clock-width", str(self.clockwidth_slider.value()),
            "--bubble-alpha", f"{self.bubble_slider.value() / 100.0:.2f}",
            "--bubble-blur", f"{self.frost_slider.value() / 100.0:.2f}",
        ]
        if self._run_lock_helper(args):
            self.statusBar().showMessage("Clock bubble updated — shown the next time the lock screen is displayed.", 5000)

    def _segment_current(self):
        if self._run_lock_helper(["apply", "--rect", ""], "Re-running depth segmentation…"):
            self.refresh_lock_state()
            self._notify("Depth effect", "Depth layer recomputed for the current lock wallpaper.")

    def _choose_mask(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose foreground mask (PNG, white = foreground)", str(HOME / "Pictures"), "PNG images (*.png)")
        if not path:
            return
        if self._run_lock_helper(["apply", "--mask", path], "Applying mask and building the depth layer…"):
            self._notify("Depth effect", "Your mask was applied: white areas belong to the foreground layer that moves with parallax.")

    # ---- Icon Theme -------------------------------------------------------------
    def _page_icons(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Icons & Cursor", "CoreSec ships its own icon theme with custom smoky-glass rounded icons for every CoreSec app and security tool, inheriting Breeze Dark for system icons so nothing is blank or missing.")
        row = QHBoxLayout()
        row.addWidget(make_label("Icon theme", "Muted", 7))
        self.icon_combo = QComboBox()
        icons = sorted([p.name for p in Path("/usr/share/icons").glob("*") if p.is_dir() and (p / "index.theme").exists()]) if Path("/usr/share/icons").is_dir() else []
        for essential in ("CoreSec", "breeze-dark", "breeze", "hicolor"):
            if essential not in icons:
                icons.insert(0, essential)
        self._refresh_combo(self.icon_combo, icons, "CoreSec")
        row.addWidget(self.icon_combo, 1)
        b = make_button("Apply icon theme", "primary")
        b.clicked.connect(self._apply_icons)
        row.addWidget(b)
        body.addLayout(row)

        row2 = QHBoxLayout()
        for label, cmd in (("Open icon settings", "kcmshell6 kcm_icons"), ("Open cursor settings", "kcmshell6 kcm_cursortheme"), ("Restore CoreSec icons & cursor", "")):
            btn = make_button(label, "secondary")
            if cmd:
                btn.clicked.connect(lambda _=False, c=cmd: self._launch(c))
            else:
                btn.clicked.connect(self._restore_icons)
            row2.addWidget(btn)
        body.addLayout(row2)
        v.addWidget(card)
        v.addStretch(1)
        return self._wrap(v)

    def _apply_icons(self):
        theme = self.icon_combo.currentText()
        ok = False
        if which("plasma-apply-icontheme"):
            rc, _, _ = run_cmd(["plasma-apply-icontheme", theme], timeout=10)
            ok = rc == 0
        if not ok:
            ok = kwrite("kdeglobals", "Icons", "Theme", theme)
        self._notify("Icon theme", f"Icon theme set to {theme}." if ok else "Could not change the icon theme.", error=not ok)

    def _restore_icons(self):
        if which("plasma-apply-icontheme"):
            run_cmd(["plasma-apply-icontheme", "CoreSec"], timeout=10)
        else:
            kwrite("kdeglobals", "Icons", "Theme", "CoreSec")
        if which("plasma-apply-cursortheme"):
            run_cmd(["plasma-apply-cursortheme", "CoreSec"], timeout=10)
        else:
            kwrite("kcminputrc", "Mouse", "cursorTheme", "CoreSec")
        self._notify("Icons & cursor", "Restored the CoreSec icon and cursor themes.")

    # ---- Dock -------------------------------------------------------------------
    def _panel_script(self, location: str, prop: str, value_js: str) -> str:
        return (
            "var panels = panels(); for (var i = 0; i < panels.length; i++) {"
            f" if (panels[i].location === '{location}') {{ try {{ panels[i].{prop} = {value_js}; }} catch (e) {{}} }} }}"
        )

    def _page_dock(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Dock", "The floating dock hosts the CoreSec identity banner, pinned security & development tools and your running windows. Drag icons to reorder, right-click to pin/unpin, or drop a file onto an icon to open it.")
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.dock_hiding = QComboBox()
        self.dock_hiding.addItems(["Always visible", "Auto-hide", "Dodge windows", "Hide behind windows"])
        form.addRow("Dock visibility", self.dock_hiding)
        self.dock_size = QSlider(Qt.Orientation.Horizontal)
        self.dock_size.setRange(52, 112)
        self.dock_size.setValue(80)
        form.addRow("Dock height (px)", self.dock_size)
        body.addLayout(form)
        row = QHBoxLayout()
        b = make_button("Apply dock settings", "primary")
        b.clicked.connect(self._apply_dock)
        row.addWidget(b)
        b2 = make_button("Unlock / lock panel editing", "secondary")
        b2.clicked.connect(self._toggle_panel_edit)
        row.addWidget(b2)
        row.addStretch(1)
        body.addLayout(row)
        body.addWidget(self._hint("Pinning: right-click any application in the CoreSec launcher and choose “Pin to dock” (or drag its icon onto the dock). Running apps show a glowing indicator under their icon. Dock settings are saved in your Plasma configuration and survive reboot."))
        v.addWidget(card)
        v.addStretch(1)
        return self._wrap(v)

    def _apply_dock(self):
        hiding = {0: "none", 1: "autohide", 2: "dodgewindows", 3: "windowsgobelow"}[self.dock_hiding.currentIndex()]
        h = self.dock_size.value()
        script = (
            "var panels = panels(); for (var i = 0; i < panels.length; i++) { var p = panels[i];"
            " if (p.location === 'bottom') { try { p.hiding = '" + hiding + "'; } catch (e) {}"
            " try { p.height = " + str(h) + "; } catch (e) {}"
            " try { p.floating = true; p.opacity = 'translucent'; } catch (e) {} } }"
        )
        if plasma_script(script):
            st = read_state()
            st["dock"] = {"hiding": hiding, "height": h}
            write_state(st)
            self._notify("Dock", "Dock settings applied.")
        else:
            self._notify("Dock", "Could not reach the Plasma desktop session.", error=True)

    def _toggle_panel_edit(self):
        script = "var c = desktop.containment || activity.containment; if (c) { c.containmentStatus = (c.containmentStatus === 'RequiresAttention' ? 'ActiveContainment' : 'RequiresAttention'); }"
        # Use the official panel edit-mode toggle via the desktop containment.
        plasma_script(script) or plasma_script("plasma_edit_mode()")

    # ---- Top bar ----------------------------------------------------------------
    def _page_topbar(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Top Bar", "Left: CoreSec globe emblem + “CoreSec Linux” + Applications · Places · Terminal. Centre: frosted-glass date & time capsule. Right: Wi-Fi, Bluetooth, Audio, Battery, Notifications and session controls.")
        form = QFormLayout()
        self.top_hiding = QComboBox()
        self.top_hiding.addItems(["Always visible", "Auto-hide"])
        form.addRow("Top bar visibility", self.top_hiding)
        self.top_opacity = QComboBox()
        self.top_opacity.addItems(["Frosted glass (translucent)", "Solid"])
        form.addRow("Top bar surface", self.top_opacity)
        body.addLayout(form)
        row = QHBoxLayout()
        b = make_button("Apply top bar settings", "primary")
        b.clicked.connect(self._apply_topbar)
        row.addWidget(b)
        row.addStretch(1)
        body.addLayout(row)
        body.addWidget(self._hint("Blur and transparency are provided by KWin's blur effect. If the glass looks flat, make sure the active animation profile is not “Performance” (see Animations / Glass Intensity)."))
        v.addWidget(card)
        v.addStretch(1)
        return self._wrap(v)

    def _apply_topbar(self):
        hiding = "none" if self.top_hiding.currentIndex() == 0 else "autohide"
        opacity = "translucent" if self.top_opacity.currentIndex() == 0 else "opaque"
        script = (
            "var panels = panels(); for (var i = 0; i < panels.length; i++) { var p = panels[i];"
            " if (p.location === 'top') { try { p.hiding = '" + hiding + "'; } catch (e) {}"
            " try { p.opacity = '" + opacity + "'; } catch (e) {} } }"
        )
        if plasma_script(script):
            self._notify("Top bar", "Top bar settings applied.")
        else:
            self._notify("Top bar", "Could not reach the Plasma desktop session.", error=True)

    # ---- Widgets ----------------------------------------------------------------
    def _page_widgets(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card(
            "Desktop Widgets",
            "The right-side widget column has been removed, leaving the wallpaper clean: no side banner, only the floating top bar and the dock. Live CPU, memory, disk, network and process data stay available in CoreSec System Monitor.",
        )
        row = QHBoxLayout()
        b1 = make_button("Open System Monitor", "primary")
        b1.clicked.connect(lambda: self._launch("coresec-monitor"))
        row.addWidget(b1)
        b2 = make_button("Open Network Monitor", "secondary")
        b2.clicked.connect(lambda: self._launch("coresec-network"))
        row.addWidget(b2)
        row.addStretch(1)
        body.addLayout(row)
        body.addWidget(self._hint("If an older user profile still shows the side column, re-apply the CoreSec layout from Appearance → “Re-apply CoreSec Glass look-and-feel”, or remove the 'org.coresec.overview' panel in Plasma's panel editor (right-click the desktop → Enter Edit Mode)."))
        v.addWidget(card)
        v.addStretch(1)
        return self._wrap(v)

    # ---- Animations / Glass -----------------------------------------------------
    def _page_animations(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Motion & Animation Profile", "Stability comes first, then performance, then security, then smooth animation and low idle load. Pick the profile that fits this machine — it is applied immediately to KWin and the CoreSec apps.")
        self.anim_group: list[tuple[str, QPushButton]] = []
        for name, (key, desc) in ANIMATION_PROFILES.items():
            row = QHBoxLayout()
            btn = make_button(f"{name}", "secondary")
            btn.clicked.connect(lambda _=False, k=key, n=name: self._apply_profile(k, n))
            row.addWidget(btn)
            row.addWidget(self._hint(desc), 1)
            body.addLayout(row)
        self.profile_label = self._hint("")
        body.addWidget(self.profile_label)
        v.addWidget(card)
        v.addStretch(1)
        self._refresh_profile_label()
        return self._wrap(v)

    def _refresh_profile_label(self):
        try:
            cp_text = (CFG / "effects.conf").read_text(encoding="utf-8", errors="replace")
            prof = "balanced"
            for line in cp_text.splitlines():
                if line.strip().startswith("profile"):
                    prof = line.split("=", 1)[-1].strip()
            self.profile_label.setText(f"Active profile: {prof}")
        except Exception:
            self.profile_label.setText("Active profile: system default")

    def _apply_profile(self, key: str, name: str):
        if which("coresec-effects"):
            rc, out, err = run_cmd(["coresec-effects", "--profile", key], timeout=20)
            if rc == 0:
                self._refresh_profile_label()
                self._notify("Animations", f"{name} profile applied to KWin and CoreSec applications.")
                return
            self._notify("Animations", err or out or "Could not apply the profile.", error=True)
        else:
            self._notify("Animations", "coresec-effects is not installed.", error=True)

    def _page_glass(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card(
            "Liquid Glass: Transparency & Blur",
            "Liquid glass = transparent + blurred, with no coloured accent. Drag the two sliders: transparency controls how clear the smoky glass panels and dock are, blur controls how strongly KWin blurs the desktop behind them. Panels and the dock pick up the colours of whatever wallpaper is behind them, so they adapt automatically when the desktop wallpaper changes. Changes apply live and are saved for every login.",
        )
        form = QFormLayout()
        form.setVerticalSpacing(12)

        self.panel_alpha_slider = QSlider(Qt.Orientation.Horizontal)
        self.panel_alpha_slider.setRange(10, 100)
        self.panel_alpha_slider.setSingleStep(2)
        form.addRow("Glass clarity (0 = barely there, 100 = smoky)", self.panel_alpha_slider)

        self.blur_slider = QSlider(Qt.Orientation.Horizontal)
        self.blur_slider.setRange(0, 12)
        self.blur_slider.setSingleStep(1)
        self.blur_slider.setTickInterval(1)
        self.blur_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        form.addRow("Background blur strength (0 = off, 12 = strongest)", self.blur_slider)
        body.addLayout(form)

        self.glass_status = self._hint("")
        body.addWidget(self.glass_status)

        row = QHBoxLayout()
        b = make_button("Apply transparency & blur", "primary")
        b.clicked.connect(self._apply_glass)
        row.addWidget(b)
        b_reset = make_button("Reset glass", "secondary")
        b_reset.clicked.connect(self._reset_glass)
        row.addWidget(b_reset)
        row.addStretch(1)
        body.addLayout(row)
        body.addWidget(self._hint("Transparency rewrites the CoreSec glass panel background in your own Plasma theme folder (~/.local/share/plasma/desktoptheme/coresec-glass) and reloads it; blur strength is written to KWin's blur effect. Both are per-user and survive reboot. The lock screen clock bubble has its own transparency / frost controls on the Lock Screen page."))
        v.addWidget(card)

        card2, body2 = self._card("Motion Profile", "Stability first, then performance, then security, then smooth animation. Pick the profile that fits this machine — it is applied immediately to KWin and the CoreSec apps.")
        for name, (key, desc) in ANIMATION_PROFILES.items():
            r = QHBoxLayout()
            btn = make_button(f"{name}", "secondary")
            btn.clicked.connect(lambda _=False, k=key, n=name: self._apply_profile(k, n))
            r.addWidget(btn)
            r.addWidget(self._hint(desc), 1)
            body2.addLayout(r)
        self.profile_label = self._hint("")
        body2.addWidget(self.profile_label)
        b2 = make_button("Open Visual Effects for fine-grained toggles", "ghost")
        b2.clicked.connect(lambda: self._launch("coresec-effects"))
        body2.addWidget(b2, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(card2)
        v.addStretch(1)
        self._refresh_profile_label()
        self._refresh_glass()
        return self._wrap(v)

    def _glass_conf(self) -> dict:
        st = read_state()
        g = st.get("glass") if isinstance(st.get("glass"), dict) else {}
        return {"clarity": int(g.get("transparency", 50)), "blur": int(g.get("blur", 8))}

    def _refresh_glass(self):
        if not hasattr(self, "panel_alpha_slider"):
            return
        g = self._glass_conf()
        self.panel_alpha_slider.blockSignals(True)
        self.blur_slider.blockSignals(True)
        self.panel_alpha_slider.setValue(max(10, min(100, g["clarity"])))
        self.blur_slider.setValue(max(0, min(12, g["blur"])))
        self.panel_alpha_slider.blockSignals(False)
        self.blur_slider.blockSignals(False)
        self.glass_status.setText(f"Current: clarity {g['clarity']}%  ·  blur strength {g['blur']}/12")

    def _write_panel_alpha(self, clarity: int, wallpaper_path: str | None = None) -> bool:
        """Re-render the CoreSec panel background with a user-chosen glass opacity and a
        subtle tint sampled from the current desktop wallpaper into
        ~/.local/share/plasma/desktoptheme/coresec-glass (per-user override) and reload it."""
        import gzip
        base = None
        for cand in (
            Path("/usr/share/plasma/desktoptheme/coresec-glass/widgets/panel-background.svg"),
            Path("/usr/share/plasma/desktoptheme/coresec-glass/panel-background.svg"),
            Path("/usr/share/plasma/desktoptheme/coresec-glass/translucent/panel-background.svg"),
        ):
            if cand.exists():
                base = cand
                break
        if base is None and which("gzip"):
            for cand in (
                Path("/usr/share/plasma/desktoptheme/coresec-glass/widgets/panel-background.svgz"),
                Path("/usr/share/plasma/desktoptheme/coresec-glass/translucent/panel-background.svgz"),
            ):
                if cand.exists():
                    try:
                        base = cand
                        svg = gzip.decompress(cand.read_bytes()).decode("utf-8", errors="replace")
                    except Exception:
                        continue
                    break
        if base is None:
            return False
        if "svg" not in locals():
            svg = base.read_text(encoding="utf-8", errors="replace")
        # Scale the three smoky "glass" gradient stop opacities relative to the theme's
        # own baseline (clarity 50 = the values shipped in panel-background.svg).
        factor = max(0.15, min(2.0, clarity / 50.0))
        gm = re.search(r'<linearGradient id="glass"[^>]*>.*?</linearGradient>', svg, re.S)
        block = gm.group(0) if gm else svg
        base_ops = [float(v) for v in re.findall(r'stop-opacity="([0-9.]+)"', block)][:3]
        if base_ops:
            vals = iter([min(0.94, v * factor) for v in base_ops])
            def repl(m):
                try:
                    return f'stop-opacity="{next(vals):.2f}"'
                except StopIteration:
                    return m.group(0)
            new_block = re.sub(r'stop-opacity="[0-9.]+"', repl, block, count=len(base_ops))
            if gm:
                svg = svg[:gm.start()] + new_block + svg[gm.end():]
            else:
                svg = new_block
        # Tint the smoky glass with the hue of the current desktop wallpaper so the
        # panels and dock adapt when the background changes.
        wp = wallpaper_path or (read_state().get("desktop_wallpaper") or "") or "/usr/share/backgrounds/coresec/coresec-landscape.jpg"
        tint = wallpaper_glass_tint(wp)
        if tint:
            svg = svg.replace('stop-color="#222831"', f'stop-color="{tint[0]}"', 1)
            svg = svg.replace('stop-color="#141920"', f'stop-color="{tint[1]}"', 1)
            svg = svg.replace('stop-color="#0b0f15"', f'stop-color="{tint[2]}"', 1)
        data = gzip.compress(svg.encode("utf-8"), compresslevel=9, mtime=0)
        user_dir = HOME / ".local" / "share" / "plasma" / "desktoptheme" / "coresec-glass"
        sys_dir = Path("/usr/share/plasma/desktoptheme/coresec-glass")
        # A Plasma theme override must be a complete package (metadata + colours + widgets), so clone the
        # installed CoreSec theme into the user folder once and then swap in the tweaked panel background.
        if not (user_dir / "metadata.json").exists() and not (user_dir / "metadata.desktop").exists() and sys_dir.exists():
            if user_dir.exists():
                shutil.rmtree(user_dir, ignore_errors=True)
            shutil.copytree(sys_dir, user_dir, dirs_exist_ok=True)
        for sub in ("", "translucent/", "opaque/", "solid/", "widgets/", "translucent/widgets/", "opaque/widgets/", "solid/widgets/"):
            d = user_dir / sub
            d.mkdir(parents=True, exist_ok=True)
            for name in ("panel-background.svgz", "panel-background.svg"):
                (d / name).unlink(missing_ok=True)
            (d / "panel-background.svgz").write_bytes(data)
        # marker used by "Reset glass"
        st = read_state()
        st["glass_override"] = True
        write_state(st)
        if which("plasma-apply-desktoptheme"):
            rc, _, _ = run_cmd(["plasma-apply-desktoptheme", "coresec-glass"], timeout=15)
            if rc == 0:
                return True
        plasma_script("plasmaApplyTheme && plasmaApplyTheme('coresec-glass')")
        return True

    def _apply_glass(self):
        clarity = self.panel_alpha_slider.value()
        blur = self.blur_slider.value()
        ok_alpha = self._write_panel_alpha(clarity)
        ok_blur = False
        if which(KWRITE):
            kwrite("kwinrc", "Plugins", "blurEnabled", "true" if blur > 0 else "false")
            kwrite("kwinrc", "Plugins", "contrastEnabled", "true" if blur > 0 else "false")
            kwrite("kwinrc", "Effect-blur", "BlurStrength", str(max(1, blur)))
            kwrite("kwinrc", "Effect-contrast", "Strength", "2")
            if which("qdbus6"):
                rc, _, _ = run_cmd(["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"], timeout=6)
                ok_blur = rc == 0
            else:
                ok_blur = True
        st = read_state()
        st["glass"] = {"transparency": clarity, "blur": blur}
        write_state(st)
        self._refresh_glass()
        if ok_alpha or ok_blur:
            self._notify("Liquid glass", f"Glass clarity set to {clarity}% and blur strength to {blur}/12.\n\nPanels and the dock reload immediately; KWin's blur applies to every window behind the glass.")
        else:
            self._notify("Liquid glass", "Could not reach the Plasma desktop session to apply the glass settings.", error=True)

    def _reset_glass(self):
        user_dir = HOME / ".local" / "share" / "plasma" / "desktoptheme" / "coresec-glass"
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
        if which("plasma-apply-desktoptheme"):
            run_cmd(["plasma-apply-desktoptheme", "coresec-glass"], timeout=15)
        if which(KWRITE):
            kwrite("kwinrc", "Plugins", "blurEnabled", "true")
            kwrite("kwinrc", "Plugins", "contrastEnabled", "true")
            kwrite("kwinrc", "Effect-blur", "BlurStrength", "8")
            kwrite("kwinrc", "Effect-contrast", "Strength", "2")
            if which("qdbus6"):
                run_cmd(["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"], timeout=6)
        st = read_state()
        st["glass"] = {"transparency": 50, "blur": 8}
        st["glass_override"] = False
        write_state(st)
        self._refresh_glass()
        self._notify("Liquid glass", "Restored the default CoreSec glass transparency and blur strength.")

    # ---- Accent Color -----------------------------------------------------------
    def _page_accent(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Accent Colour", "The CoreSec accent drives focus rings and highlights in CoreSec applications and KDE widgets. Pearl Glass (neutral, no electric colour) is the default — pick any frosted tone or a custom colour.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for i, (name, colors) in enumerate(ACCENTS.items()):
            b = QPushButton(f"  {name}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumHeight(42)
            b.setStyleSheet(
                f"QPushButton {{ text-align: left; padding: 8px 14px; border-radius: 12px; color: {load_tokens()['text']};"
                f" background: {load_tokens()['surface2']}; border: 1px solid {colors['accent']}; border-left: 6px solid {colors['accent']}; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {load_tokens()['surface3']}; }}"
            )
            b.clicked.connect(lambda _=False, n=name: self._set_accent(n))
            grid.addWidget(b, i // 3, i % 3)
        body.addLayout(grid)
        row = QHBoxLayout()
        b2 = make_button("Custom colour…", "secondary")
        b2.clicked.connect(self._custom_accent)
        row.addWidget(b2)
        b3 = make_button("Reset to Pearl Glass", "ghost")
        b3.clicked.connect(lambda: self._set_accent("Pearl Glass"))
        row.addWidget(b3)
        row.addStretch(1)
        body.addLayout(row)
        body.addWidget(self._hint("Accent changes apply to CoreSec apps the next time they start. KDE widget focus and selection colours are updated immediately where the desktop supports live colour reload."))
        v.addWidget(card)
        v.addStretch(1)
        return self._wrap(v)

    def _apply_accent_colors(self, name: str, colors: dict):
        data = read_theme_json()
        data.update(colors)
        data["accent_name"] = name
        write_theme_json(data)
        kwrite("kdeglobals", "Colors:Window", "DecorationFocus", hex_to_rgb(colors["accent"]))
        kwrite("kdeglobals", "Colors:Window", "DecorationHover", hex_to_rgb(colors["accent"]))
        kwrite("kdeglobals", "Colors:Selection", "BackgroundNormal", hex_to_rgb(colors["accent"]))
        kwrite("kdeglobals", "Colors:Selection", "BackgroundAlternate", hex_to_rgb(colors["accent"]))
        kwrite("kdeglobals", "Colors:Selection", "DecorationFocus", hex_to_rgb(colors["accent_hi"]))
        kwrite("kdeglobals", "Colors:Button", "DecorationFocus", hex_to_rgb(colors["accent"]))
        kwrite("kdeglobals", "Colors:Button", "DecorationHover", hex_to_rgb(colors["accent_hi"]))
        plasma_script("plasmaApplyColorscheme && plasmaApplyColorscheme('CoreSecAurora')")
        self._notify("Accent colour", f"Accent set to {name}. Restart CoreSec apps to see the new accent.")

    def _set_accent(self, name: str):
        self._apply_accent_colors(name, ACCENTS[name])

    def _custom_accent(self):
        c = QColorDialog.getColor(QColor("#DCE6F0"), self, "Choose CoreSec accent colour")
        if not c.isValid():
            return
        hx = c.name().upper()
        hi = c.lighter(135).name().upper()
        cyan = c.lighter(160).name().upper()
        self._apply_accent_colors("Custom", {"accent": hx, "accent_hi": hi, "accent2": cyan, "accent2_text": cyan})

    # ---- Fonts ------------------------------------------------------------------
    def _page_fonts(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Fonts", "CoreSec bundles Space Grotesk (display), Inter (interface) and JetBrains Mono (code & terminal) with open licences. Manage system fonts and font rendering below.")
        self.font_label = self._hint("")
        body.addWidget(self.font_label)
        row = QHBoxLayout()
        for label, cmd in (("Open font settings", "kcmshell6 kcm_fonts"), ("Font installation & rendering", "kcmshell6 kcm_fontinst")):
            b = make_button(label, "secondary")
            b.clicked.connect(lambda _=False, c=cmd: self._launch(c))
            row.addWidget(b)
        row.addStretch(1)
        body.addLayout(row)
        v.addWidget(card)

        card2, body2 = self._card("Bundled Typefaces", "Space Grotesk — wordmark and headings · Inter — body and UI · JetBrains Mono — terminal and code")
        row2 = QHBoxLayout()
        for fam, sample in (("Space Grotesk", "CoreSec Linux — Hack • Secure • Innovate"), ("Inter", "The quick brown fox jumps over the lazy dog 0123456789"), ("JetBrains Mono", "nmap -sV -O target  ·  sudo coresec-help")):
            col = QVBoxLayout()
            lbl = QLabel(sample)
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"font-family: '{fam}'; font-size: 16px; color: {self.t['text']}; background: transparent;")
            col.addWidget(lbl)
            col.addWidget(make_label(fam.upper(), "Kicker", 4, 600, "JetBrains Mono", 1.6))
            row2.addLayout(col, 1)
        body2.addLayout(row2)
        v.addWidget(card2)
        v.addStretch(1)
        self._refresh_fonts()
        return self._wrap(v)

    def _refresh_fonts(self):
        font = "Noto Sans, 10"
        if which("kreadconfig6"):
            rc, out, _ = run_cmd(["kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "font"], timeout=5)
            if rc == 0 and out.strip():
                font = out.strip()
        self.font_label.setText(f"Current interface font: {font}")

    # ---- Network ----------------------------------------------------------------
    def _page_network(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Network", "Wi-Fi and wired connections are managed by NetworkManager. Connect to a network here or in the top-bar status capsule.")
        self.net_label = self._hint("")
        body.addWidget(self.net_label)
        row = QHBoxLayout()
        b = make_button("Refresh", "secondary")
        b.clicked.connect(self._refresh_network)
        row.addWidget(b)
        b2 = make_button("Open Network Settings", "primary")
        b2.clicked.connect(lambda: self._launch("kcmshell6 kcm_networkmanagement"))
        row.addWidget(b2)
        b3 = make_button("Wi-Fi settings", "secondary")
        b3.clicked.connect(lambda: self._launch("kcmshell6 kcm_networkmanagement"))
        row.addWidget(b3)
        row.addStretch(1)
        body.addLayout(row)
        v.addWidget(card)
        v.addStretch(1)
        self._refresh_network()
        return self._wrap(v)

    def _refresh_network(self):
        if not hasattr(self, "net_label"):
            return
        try:
            rc, out, _ = run_cmd(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"], timeout=5)
            lines = []
            for line in out.splitlines():
                parts = line.split(":")
                if len(parts) >= 4:
                    lines.append(f"{parts[0]:<12} {parts[1]:<8} {parts[2]:<12} {' '.join(parts[3:])}")
            self.net_label.setText("\n".join(lines) if lines else "NetworkManager is not reporting any devices.")
        except Exception as exc:
            self.net_label.setText(f"NetworkManager is unavailable: {exc}")

    # ---- Bluetooth --------------------------------------------------------------
    def _page_bluetooth(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Bluetooth", "Pair and manage Bluetooth devices. The adapter state is read live from bluetoothd.")
        self.bt_label = self._hint("")
        body.addWidget(self.bt_label)
        row = QHBoxLayout()
        b = make_button("Power on", "secondary")
        b.clicked.connect(lambda: self._bt_cmd("power", "on"))
        row.addWidget(b)
        b2 = make_button("Power off", "secondary")
        b2.clicked.connect(lambda: self._bt_cmd("power", "off"))
        row.addWidget(b2)
        b3 = make_button("Refresh", "ghost")
        b3.clicked.connect(self._refresh_bluetooth)
        row.addWidget(b3)
        b4 = make_button("Open Bluetooth Settings", "primary")
        b4.clicked.connect(lambda: self._launch("kcmshell6 kcm_bluetooth"))
        row.addWidget(b4)
        row.addStretch(1)
        body.addLayout(row)
        v.addWidget(card)
        v.addStretch(1)
        self._refresh_bluetooth()
        return self._wrap(v)

    def _refresh_bluetooth(self):
        if not hasattr(self, "bt_label"):
            return
        if not which("bluetoothctl"):
            self.bt_label.setText("BlueZ tools are not installed.")
            return
        rc, out, err = run_cmd(["bluetoothctl", "show"], timeout=5)
        if rc != 0:
            self.bt_label.setText("Bluetooth service is not running (no adapter found or service disabled).")
            return
        lines = []
        for line in out.splitlines():
            s = line.strip()
            if s.startswith(("Controller", "Powered:", "Discoverable:", "Name:", "Alias:", "Discovering:")):
                lines.append(s)
        rc2, devs, _ = run_cmd(["bluetoothctl", "devices"], timeout=5)
        if devs.strip():
            lines.append("Paired / known devices:")
            lines += ["  " + d for d in devs.splitlines()]
        else:
            lines.append("No paired devices yet.")
        self.bt_label.setText("\n".join(lines))

    def _bt_cmd(self, *args):
        if which("bluetoothctl"):
            run_cmd(["bluetoothctl", *args], timeout=6)
        self._refresh_bluetooth()

    # ---- Power ------------------------------------------------------------------
    def _page_power(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Power", "Switch the power profile instantly (power-profiles-daemon). Battery, Wi-Fi and date/time are always visible on the lock screen's bottom bar.")
        self.power_label = self._hint("")
        body.addWidget(self.power_label)
        row = QHBoxLayout()
        for label, prof in (("Power Saver", "power-saver"), ("Balanced", "balanced"), ("Performance", "performance")):
            b = make_button(label, "secondary")
            b.clicked.connect(lambda _=False, p=prof: self._set_power(p))
            row.addWidget(b)
        b4 = make_button("Open Energy Settings", "primary")
        b4.clicked.connect(lambda: self._launch("kcmshell6 kcm_powerdevilprofilesconfig"))
        row.addWidget(b4)
        row.addStretch(1)
        body.addLayout(row)
        v.addWidget(card)
        v.addStretch(1)
        self._refresh_power()
        return self._wrap(v)

    def _refresh_power(self):
        if not hasattr(self, "power_label"):
            return
        prof = "unknown"
        if which("powerprofilesctl"):
            rc, out, _ = run_cmd(["powerprofilesctl", "get"], timeout=5)
            if rc == 0:
                prof = out.strip()
        self.power_label.setText(f"Current power profile: {prof}")

    def _set_power(self, profile: str):
        if which("powerprofilesctl"):
            rc, out, err = run_cmd(["powerprofilesctl", "set", profile], timeout=8)
            if rc != 0:
                self._notify("Power", err or out or "Could not change the power profile.", error=True)
        self._refresh_power()

    # ---- Security ---------------------------------------------------------------
    def _page_security(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Security Status", "Live posture checks for this machine: Secure Boot, firewall, failed services, sudo policy and CoreSec security tooling.")
        self.sec_label = self._hint("")
        body.addWidget(self.sec_label)
        row = QHBoxLayout()
        b = make_button("Refresh checks", "secondary")
        b.clicked.connect(self._refresh_security)
        row.addWidget(b)
        b2 = make_button("Open CoreSec Settings", "primary")
        b2.clicked.connect(lambda: self._launch("coresec-settings"))
        row.addWidget(b2)
        b3 = make_button("Open Firewall (firewalld) settings", "secondary")
        b3.clicked.connect(lambda: self._launch("kcmshell6 kcm_firewall"))
        row.addWidget(b3)
        row.addStretch(1)
        body.addLayout(row)
        v.addWidget(card)
        v.addStretch(1)
        self._refresh_security()
        return self._wrap(v)

    def _refresh_security(self):
        if not hasattr(self, "sec_label"):
            return
        lines = []
        if which("mokutil"):
            rc, out, _ = run_cmd(["mokutil", "--sb-state"], timeout=5)
            lines.append("Secure Boot: " + (out.strip() or "unknown"))
        else:
            lines.append("Secure Boot: mokutil not installed")
        if which("nft"):
            rc, out, _ = run_cmd(["nft", "list", "ruleset"], timeout=5)
            n = len([l for l in out.splitlines() if l.strip() and not l.strip().startswith("#")])
            lines.append(f"nftables firewall: {'active' if rc == 0 and n > 0 else 'no rules loaded (inactive)'}")
        else:
            lines.append("nftables firewall: nft not installed")
        if which("systemctl"):
            rc, out, _ = run_cmd(["systemctl", "--failed", "--no-legend", "--plain"], timeout=6)
            failed = [l for l in out.splitlines() if l.strip()]
            lines.append(f"Failed systemd units: {len(failed)}" + ("  → " + ", ".join(l.split()[0] for l in failed[:5]) if failed else ""))
        tools = ["nmap", "msfconsole", "zaproxy", "wireshark", "sqlmap", "hashcat", "john", "aircrack-ng", "binwalk"]
        present = [t for t in tools if which(t)]
        lines.append(f"CoreSec security tools detected: {len(present)}/{len(tools)} ({', '.join(present)})")
        lines.append("Sudo: live medium uses passwordless sudo for the live user only; installed systems use the normal wheel group and a narrow NOPASSWD rule for the lock-screen helper.")
        self.sec_label.setText("\n".join(lines))

    # ---- Development ------------------------------------------------------------
    def _page_developers(self) -> QWidget:
        v = QVBoxLayout()
        card, body = self._card("Development Workstation", "Languages, frameworks, containers, databases and virtualisation labs. Status below is probed live from the installed toolchain.")
        self.dev_label = self._hint("")
        body.addWidget(self.dev_label)
        row = QHBoxLayout()
        b = make_button("Refresh", "secondary")
        b.clicked.connect(self._refresh_dev)
        row.addWidget(b)
        b1 = make_button("Open VS Code", "primary")
        b1.clicked.connect(lambda: self._launch("code"))
        row.addWidget(b1)
        b2 = make_button("Android SDK setup (licence prompts)…", "secondary")
        b2.setToolTip("Installs Android command-line tools, platform-tools, build-tools and an emulator image into ~/Android/Sdk. You review and accept Google's licences yourself in the terminal.")
        b2.clicked.connect(lambda: self._launch("konsole -e coresec-android-setup"))
        row.addWidget(b2)
        b3 = make_button("Open CoreSec docs", "ghost")
        b3.clicked.connect(self._open_docs)
        row.addWidget(b3)
        row.addStretch(1)
        body.addLayout(row)
        v.addWidget(card)

        card2, body2 = self._card("Not bundled by default", "Android Studio, the Android SDK/emulator images and Flutter/Dart require accepting third-party licences and are not in the official Arch repositories. Use “Android SDK setup” above (you accept the licences yourself), and install Android Studio / Flutter from Flatpak or the AUR if you need them — see the CoreSec documentation.")
        v.addWidget(card2)
        v.addStretch(1)
        self._refresh_dev()
        return self._wrap(v)

    def _refresh_dev(self):
        if not hasattr(self, "dev_label"):
            return
        groups = [
            ("Editors & VCS", [("code", "VS Code"), ("git", "Git"), ("gh", "GitHub CLI")]),
            ("Java / Android", [("java", "JDK"), ("gradle", "Gradle"), ("kotlinc", "Kotlin"), ("adb", "ADB"), ("fastboot", "Fastboot"), ("sdkmanager", "Android SDK")]),
            ("Containers & Virtualisation", [("docker", "Docker"), ("podman", "Podman"), ("qemu-system-x86_64", "QEMU/KVM"), ("virt-manager", "virt-manager"), ("virsh", "libvirt")]),
            ("Languages", [("python3", "Python"), ("node", "Node.js"), ("npm", "npm"), ("tsc", "TypeScript"), ("go", "Go"), ("rustc", "Rust"), ("php", "PHP"), ("dart", "Dart"), ("flutter", "Flutter")]),
            ("Databases", [("psql", "PostgreSQL"), ("sqlite3", "SQLite"), ("valkey-cli", "Valkey (Redis-compatible)"), ("redis-cli", "redis-cli")]),
            ("Desktop tools", [("dbeaver", "DBeaver"), ("obsidian", "Obsidian"), ("gimp", "GIMP"), ("libreoffice", "LibreOffice")]),
        ]
        lines = []
        for title, items in groups:
            found = [label for binary, label in items if which(binary)]
            missing = [label for binary, label in items if not which(binary)]
            line = f"{title}: " + (", ".join(found) if found else "none detected")
            if missing:
                line += "   | not installed: " + ", ".join(missing)
            lines.append(line)
        self.dev_label.setText("\n".join(lines))

    def _open_docs(self):
        for base in (Path("/usr/share/doc/coresec-os/html/index.html"), Path("/usr/share/doc/coresec-os/README.md")):
            if base.exists():
                launch_detached(["xdg-open", str(base)])
                return
        self._notify("Documentation", "The CoreSec documentation is not installed on this system.")

    # ---- common -----------------------------------------------------------------
    def _launch(self, cmd: str):
        try:
            args = cmd.split()
            if not which(args[0]):
                self._notify("Not available", f"{args[0]} is not installed on this system.", error=True)
                return
            launch_detached(args)
        except Exception as exc:
            self._notify("Launch failed", str(exc), error=True)

    def _tick(self):
        idx = self.stack.currentIndex()
        # Refresh only the page that is visible to keep idle cost negligible.
        if idx == 0:
            pass
        elif idx == 2:
            self.refresh_lock_state()
        elif idx == 11:
            self._refresh_network()
        elif idx == 12:
            self._refresh_bluetooth()
        elif idx == 13:
            self._refresh_power()
        elif idx == 14:
            self._refresh_security()
        elif idx == 15:
            self._refresh_dev()


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.Customize")
    apply_style(app, "CoreSec Customization Center")
    w = CustomizeWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
