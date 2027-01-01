#!/usr/bin/env python3
"""CoreSec Visual Effects Manager — performance profiles and motion controls wired to Plasma, KWin and the CoreSec shell."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    Card, CoreSecWindow, ToggleSwitch, apply_style, asset, is_live, make_button, make_label,
    read_effects, run_cmd, which,
)

CONF_PATH = Path.home() / ".config" / "coresec" / "effects.conf"

DEFAULTS = {
    "profile": "balanced",
    "intensity": "1.0",
    "reduce_motion": "false",
    "animated_wallpaper": "true",
    "dynamic_style": "glass",
    "blur": "true",
    "window_animations": "true",
    "terminal_typing": "true",
    "splash": "true",
    "floating_letters": "true",
    "particles": "true",
    "glow": "true",
}

PROFILES = {
    "cinematic": {
        "intensity": "1.25", "reduce_motion": "false", "animated_wallpaper": "true", "blur": "true",
        "window_animations": "true", "terminal_typing": "true", "splash": "true", "floating_letters": "true",
        "particles": "true", "glow": "true",
    },
    "balanced": {
        "intensity": "1.0", "reduce_motion": "false", "animated_wallpaper": "true", "blur": "true",
        "window_animations": "true", "terminal_typing": "true", "splash": "true", "floating_letters": "true",
        "particles": "true", "glow": "true",
    },
    "performance": {
        "intensity": "0.45", "reduce_motion": "false", "animated_wallpaper": "false", "blur": "false",
        "window_animations": "false", "terminal_typing": "false", "splash": "false", "floating_letters": "false",
        "particles": "false", "glow": "false",
    },
}

TOGGLES = [
    ("animated_wallpaper", "Animated wallpaper", "Subtle animated glass accents over the CoreSec Landscape wallpaper (veils and light shimmer)."),
    ("floating_letters", "Floating letters & emblem glow", "Drifting CoreSec letters and a softly glowing emblem in the dynamic wallpaper."),
    ("particles", "Pearl light particles", "Drifting particles and bokeh in brand colours inside the dynamic wallpaper."),
    ("glow", "Glowing accents", "Glow halos on the dynamic wallpaper. Turn off for flatter, faster rendering."),
    ("blur", "Window & panel blur", "KWin background blur behind translucent Plasma surfaces. The first thing to disable on integrated or older GPUs."),
    ("window_animations", "Window & workspace animations", "KWin open/close transitions, Magic Lamp, wobbly windows, scale and sliding workspace switches."),
    ("terminal_typing", "Terminal welcome typing", "Type-on animation for the CoreSec welcome screen in new interactive terminals."),
    ("splash", "Plasma startup splash", "Show the CoreSec Glass splash while Plasma starts. Turn off for faster login."),
    ("reduce_motion", "Reduce motion (accessibility)", "Minimise non-essential animation across CoreSec components for motion sensitivity or maximum responsiveness."),
]

KWIN_ANIMATION_KEYS = [
    "magiclampEnabled", "wobblywindowsEnabled", "kwin4_effect_scaleEnabled", "kwin4_effect_fadeEnabled",
    "kwin4_effect_slideEnabled", "glideEnabled", "kwin4_effect_maximizeEnabled",
    "kwin4_effect_dialogparentEnabled", "slidingpopupsEnabled", "fadingpopupsEnabled",
    "diminactiveEnabled", "kwin4_effect_diminactiveEnabled", "overviewEnabled",
]
KWIN_FX_KEYS = ["blurEnabled", "contrastEnabled", "kwin4_effect_translucencyEnabled"]


def effect_bool(val: str) -> bool:
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def write_conf(eff: dict):
    CONF_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# CoreSec Linux per-user visual effects.", "# Written by coresec-effects; read by CoreSec apps, shell welcome, theme manager and dynamic wallpaper.",
             "[Effects]"]
    keys = list(DEFAULTS.keys()) + [k for k in eff.keys() if k not in DEFAULTS]
    for k in keys:
        if k in eff:
            lines.append(f"{k} = {eff[k]}")
    CONF_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def kwrite(file: str, group: str, key: str, value: str) -> bool:
    if which("kwriteconfig6"):
        rc, _, _ = run_cmd(["kwriteconfig6", "--file", file, "--group", group, "--key", key, value], timeout=4)
        return rc == 0
    if which("kwriteconfig5"):
        rc, _, _ = run_cmd(["kwriteconfig5", "--file", file, "--group", group, "--key", key, value], timeout=4)
        return rc == 0
    return False


def kwin_reconfigure():
    for cmd in (["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"], ["qdbus", "org.kde.KWin", "/KWin", "reconfigure"],
                ["dbus-send", "--session", "--dest=org.kde.KWin", "--type=method_call", "/KWin", "org.kde.KWin.reconfigure"]):
        if which(cmd[0]):
            rc, _, _ = run_cmd(cmd, timeout=4)
            if rc == 0:
                return True
    return False


def plasma_eval(script: str) -> bool:
    if which("qdbus6"):
        rc, out, err = run_cmd(["qdbus6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script], timeout=8)
        if rc == 0 and "error" not in (out + err).lower():
            return True
    if which("gdbus"):
        rc, out, err = run_cmd(["gdbus", "call", "--session", "--dest", "org.kde.plasmashell", "--object-path", "/PlasmaShell",
                                "--method", "org.kde.PlasmaShell.evaluateScript", script], timeout=8)
        if rc == 0:
            return True
    return False


def read_theme_json() -> dict:
    try:
        return json.loads((Path.home() / ".config" / "coresec" / "theme.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _read_sysfs(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""


def memory_total_gib() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / 1024 / 1024
    except Exception:
        pass
    return 0.0


def detect_virtualization() -> str:
    """Return the hypervisor name when running inside a VM, otherwise ''."""
    if which("systemd-detect-virt"):
        rc, out, _ = run_cmd(["systemd-detect-virt", "--vm"], timeout=3)
        virt = out.strip().lower()
        if rc == 0 and virt and virt != "none":
            return virt
    fields = [
        "/sys/class/dmi/id/sys_vendor", "/sys/class/dmi/id/product_name",
        "/sys/class/dmi/id/board_vendor", "/sys/class/dmi/id/bios_vendor",
        "/sys/class/dmi/id/product_version", "/sys/hypervisor/type",
    ]
    blob = " ".join(_read_sysfs(f) for f in fields).lower()
    markers = (
        ("qemu", "qemu"), ("kvm", "kvm"), ("virtualbox", "virtualbox"), ("innotek", "virtualbox"),
        ("vmware", "vmware"), ("bochs", "bochs"), ("xen", "xen"), ("parallels", "parallels"),
        ("openstack", "openstack"), ("google compute", "gce"), ("amazon ec2", "ec2"),
        ("digitalocean", "digitalocean"), ("hyper-v", "hyperv"), ("virtual machine", "vm"),
        ("bhyve", "bhyve"), ("qnx hypervisor", "qnx"),
    )
    for needle, label in markers:
        if needle in blob:
            return label
    return ""


def detect_software_rendering() -> str:
    """Return a reason string when the graphics stack has no usable GPU acceleration."""
    drm = Path("/dev/dri")
    if not drm.is_dir():
        return "no DRM display device"
    cards = list(drm.glob("card[0-9]*"))
    render_nodes = list(drm.glob("renderD*"))
    if not cards:
        return "no DRM display device"
    if not render_nodes:
        return "no GPU render node (llvmpipe software rendering)"
    # A render node can exist even for a virtual display adapter with no working 3D path.
    for dev in sorted(Path("/sys/bus/pci/devices").glob("*")):
        try:
            cls = (dev / "class").read_text().strip().lower()
        except Exception:
            continue
        if not cls.startswith("0x03"):
            continue
        try:
            drv = (dev / "driver").resolve().name.lower()
        except Exception:
            drv = ""
        if drv in ("bochs", "bochs-drm", "cirrus", "simpledrm", "vesafb", "efifb", "vkms", "vmwgfx"):
            return f"{drv} display adapter"
        if not drv:
            return "display adapter without a kernel GPU driver"
    return ""


def detect_auto_profile() -> tuple[str, str]:
    """Pick the safest visual profile for this machine. Returns (profile, reason)."""
    override = os.environ.get("CORESEC_EFFECTS_PROFILE", "").strip().lower()
    if override in PROFILES:
        return override, "CORESEC_EFFECTS_PROFILE override"
    virt = detect_virtualization()
    if virt:
        return "performance", f"virtual machine detected ({virt})"
    software = detect_software_rendering()
    if software:
        return "performance", software
    mem = memory_total_gib()
    if 0 < mem < 3.5:
        return "performance", f"limited memory ({mem:.1f} GiB RAM)"
    return "balanced", "hardware GPU detected"


def find_dynamic_base(style: str) -> Path:
    names = {"aurora": "coresec-landscape.jpg", "pulse": "coresec-landscape.jpg", "rain": "coresec-landscape.jpg"}
    for fname in (names.get(style, ""), "coresec-landscape.jpg"):
        if not fname:
            continue
        for base in (Path("/usr/share/backgrounds/coresec"), Path(__file__).resolve().parents[2] / "wallpapers" / "static"):
            p = base / fname
            if p.exists():
                return p
    return Path("/usr/share/backgrounds/coresec/coresec-landscape.jpg")


def apply_wallpaper_state(eff: dict, status) -> bool:
    """Show the CoreSec Landscape wallpaper on the desktop by default.

    The legacy animated Aurora wallpaper is retired. A wallpaper the user picked
    in theme.json still takes priority; otherwise CoreSec Landscape is shown.
    """
    # Without a session bus (e.g. during early live-init as root) Plasma is not
    # running yet; the saved configuration is picked up when the session starts.
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        bus = Path(f"/run/user/{os.getuid()}/bus")
        if not bus.exists():
            return False
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus}"
    bright = read_theme_json().get("wallpaper") or ""
    path = None
    for c in (bright, "coresec-landscape.jpg"):
        if not c:
            continue
        pc = Path(c)
        if pc.is_absolute() and pc.exists():
            path = pc
            break
        for base in (Path("/usr/share/backgrounds/coresec"), Path(__file__).resolve().parents[2] / "wallpapers" / "static"):
            q = base / c
            if q.exists():
                path = q
                break
        if path:
            break
    if path is None:
        return False
    uri = path.as_uri()
    script = (
        'var ds = desktops();\n'
        'for (var i = 0; i < ds.length; i++) {\n'
        '  var d = ds[i];\n'
        '  d.wallpaperPlugin = "org.kde.image";\n'
        '  d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];\n'
        f'  d.writeConfig("Image", {json.dumps(uri)});\n'
        '  d.reloadConfig();\n'
        '}\n'
    )
    ok = plasma_eval(script)
    if not ok and which("plasma-apply-wallpaperimage"):
        rc, _, _ = run_cmd(["plasma-apply-wallpaperimage", str(path)], timeout=10)
        ok = rc == 0
    return ok


def apply_system_effects(eff: dict) -> list[str]:
    notes: list[str] = []
    reduce = effect_bool(eff.get("reduce_motion", "false"))
    blur = effect_bool(eff.get("blur", "true")) and not reduce
    anim = effect_bool(eff.get("window_animations", "true")) and not reduce
    if which("kwriteconfig6") or which("kwriteconfig5"):
        kwrite("kwinrc", "Plugins", "blurEnabled", "true" if blur else "false")
        kwrite("kwinrc", "Plugins", "contrastEnabled", "true" if blur else "false")
        for key in KWIN_ANIMATION_KEYS:
            kwrite("kwinrc", "Plugins", key, "true" if anim else "false")
        if not anim:
            for key in KWIN_FX_KEYS:
                kwrite("kwinrc", "Plugins", key, "false")
        # Keep compositing responsive. MaxFps caps the compositor's redraw rate.
        kwrite("kwinrc", "Compositing", "MaxFps", "60" if anim else "30")
        kwrite("kwinrc", "Compositing", "AllowTearing", "false")
        if kwin_reconfigure():
            notes.append("KWin reconfigured live")
        else:
            notes.append("KWin settings saved (reconfigure will apply at next login)")
    else:
        notes.append("kwriteconfig6 unavailable — KWin settings were not changed")

    # Plasma splash
    splash_on = effect_bool(eff.get("splash", "true")) and not reduce
    if which("kwriteconfig6") or which("kwriteconfig5"):
        kwrite("ksplashrc", "KSplash", "Engine", "KSplashQML" if splash_on else "none")
        if splash_on:
            kwrite("ksplashrc", "KSplash", "Theme", "org.coresec.aurora")
    return notes


def detect_hardware_hint() -> str:
    mem = memory_total_gib()
    gpu = ""
    if which("lspci"):
        rc, out, _ = run_cmd(["lspci"], timeout=4)
        if rc == 0:
            for line in out.splitlines():
                if any(k in line.lower() for k in ("vga compatible", "3d controller", "display controller")):
                    gpu = line.split(": ", 1)[-1].strip()
                    break
    profile, reason = detect_auto_profile()
    if profile == "performance":
        rec = f"Performance — {reason} (Balanced/Cinematic can be forced, but may lag)"
    else:
        rec = "Balanced — try Cinematic if your GPU is comfortable"
    return f"Detected: {gpu or 'unknown display adapter'} · {mem:.1f} GiB RAM · recommendation: {rec}"


class EffectsWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Visual Effects",
            "CORESEC EFFECTS",
            "Visual Effects Manager",
            "Choose how alive CoreSec Linux feels — and how much GPU it uses. Profiles update KWin, the Plasma splash, the terminal welcome and wallpaper rendering.",
            min_size=(1100, 720),
        )
        self.eff = dict(DEFAULTS)
        self.eff.update(read_effects())
        self._loading = True
        self._build_ui()
        self._loading = False
        self._load_into_ui()

    def _build_ui(self):
        t = load_tokens() if False else None
        from corelib.coresec_ui import load_tokens
        t = load_tokens()
        root = QVBoxLayout()
        root.setSpacing(14)

        intro = Card(margins=(20, 16, 20, 16), spacing=6, hi=True)
        intro.set_header("Performance profile", "One click changes the full motion budget of the desktop")
        row = QHBoxLayout()
        row.setSpacing(12)
        self.profile_buttons: dict[str, QPushButton] = {}
        for key, title, blurb in [
            ("cinematic", "Cinematic", "Full motion: richer particle field, glow, blur and every KWin transition. For capable GPUs."),
            ("balanced", "Balanced", "The CoreSec default: smooth 60 fps animation, blur, animated wallpaper and terminal typing."),
            ("performance", "Performance", "Lowest GPU load: still wallpaper, no blur, no window transitions, no typing or splash."),
        ]:
            card = QFrame()
            card.setObjectName("ProfileCard")
            card.setStyleSheet(
                f"QFrame#ProfileCard {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
            )
            v = QVBoxLayout(card)
            v.setContentsMargins(16, 14, 16, 14)
            v.setSpacing(5)
            v.addWidget(make_label(key.upper(), "Kicker", 5, 600, "JetBrains Mono", 1.8,
                                   color=t["accent2_text"] if key == "balanced" else None))
            v.addWidget(make_label(title, "CardTitle", 11, 600, "Space Grotesk"))
            desc = make_label(blurb, "CardSub", 7, wrap=True)
            desc.setMinimumHeight(44)
            v.addWidget(desc)
            b = make_button("Use profile", "primary" if key == "balanced" else "secondary")
            b.setProperty("profile_key", key)
            b.clicked.connect(lambda _=False, k=key: self._set_profile(k))
            v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            self.profile_buttons[key] = b
            row.addWidget(card, 1)
        intro.v.addLayout(row)
        self.profile_status = make_label("", "Accent", 7)
        intro.v.addWidget(self.profile_status)
        self.hw_hint = make_label(detect_hardware_hint(), "Muted", 7, wrap=True)
        intro.v.addWidget(self.hw_hint)
        root.addWidget(intro)

        toggles = Card(margins=(20, 16, 20, 14), spacing=8)
        toggles.set_header("Fine-tune effects", "Changes are applied immediately and saved to ~/.config/coresec/effects.conf")
        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(12)
        self.switches: dict[str, ToggleSwitch] = {}
        for i, (key, title, blurb) in enumerate(TOGGLES):
            cell = QFrame()
            cell.setStyleSheet("QFrame { background: transparent; border: none; }")
            h = QHBoxLayout(cell)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(12)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(make_label(title, "Body", 8, 600))
            d = make_label(blurb, "Muted", 7, wrap=True)
            d.setMinimumHeight(30)
            col.addWidget(d)
            h.addLayout(col, 1)
            sw = ToggleSwitch(effect_bool(self.eff.get(key, "false")))
            sw.toggled.connect(lambda on, k=key: self._toggle(k, on))
            self.switches[key] = sw
            h.addWidget(sw, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(cell, i // 2, i % 2)
        toggles.v.addLayout(grid)

        tune = QHBoxLayout()
        tune.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(make_label("Wallpaper motion intensity", "Body", 8, 600))
        left.addWidget(make_label("Scales particle density and glow strength in the animated wallpaper.", "Muted", 7, wrap=True))
        tune_left = QHBoxLayout()
        tune_left.addLayout(left, 1)
        self.intensity = QSlider(Qt.Orientation.Horizontal)
        self.intensity.setRange(20, 150)
        self.intensity.setSingleStep(5)
        self.intensity.setFixedWidth(230)
        self.intensity.valueChanged.connect(self._intensity_changed)
        tune_left.addWidget(self.intensity)
        self.intensity_label = make_label("1.00×", "Mono", 8, 500)
        self.intensity_label.setFixedWidth(52)
        tune_left.addWidget(self.intensity_label)
        self.style_box = QComboBox()
        self.style_box.addItem("CoreSec Glass Earth (static)", "glass")
        self.style_box.currentIndexChanged.connect(self._style_changed)
        tune_left.addWidget(self.style_box)
        toggles.v.addLayout(tune_left)
        toggles.v.addWidget(self.intensity)
        root.addWidget(toggles)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        b_apply = make_button("Re-apply current settings", "green")
        b_apply.clicked.connect(self._apply_all)
        actions.addWidget(b_apply)
        b_reset = make_button("Reset to Balanced", "secondary")
        b_reset.clicked.connect(lambda: self._set_profile("balanced"))
        actions.addWidget(b_reset)
        self.status = make_label("", "Dim", 7, wrap=True)
        actions.addWidget(self.status, 1)
        root.addLayout(actions)
        root.addWidget(make_label(
            "How it works: the profile writes CoreSec's effects.conf and updates real KWin/Plasma keys with kwriteconfig6, then asks KWin and Plasma to reload. "
            "The CoreSec QML wallpaper reads its values from Plasma's wallpaper configuration. Nothing here fakes hardware acceleration — turning effects off really turns them off.",
            "Dim", 6, wrap=True))
        root.addStretch(1)
        self.page = self.scroll_page(root)
        self.add_page("Effects", self.page, "✦")

    def _load_into_ui(self):
        for key, sw in self.switches.items():
            sw.blockSignals(True)
            sw.setChecked(effect_bool(self.eff.get(key, "false")))
            sw.blockSignals(False)
        try:
            iv = int(round(float(self.eff.get("intensity", "1.0")) * 100))
        except Exception:
            iv = 100
        self.intensity.blockSignals(True)
        self.intensity.setValue(max(20, min(150, iv)))
        self.intensity.blockSignals(False)
        self.intensity_label.setText(f"{iv / 100:.2f}×")
        style = self.eff.get("dynamic_style", "glass")
        idx = self.style_box.findData(style)
        self.style_box.blockSignals(True)
        self.style_box.setCurrentIndex(idx if idx >= 0 else 0)
        self.style_box.blockSignals(False)
        profile = self.eff.get("profile", "balanced")
        self._highlight_profile(profile)
        self.profile_status.setText(f"Active profile: {profile.title()}   ·   wallpaper style: {dict((self.style_box.itemData(i), self.style_box.itemText(i)) for i in range(self.style_box.count())).get(style, style)}")

    def _highlight_profile(self, profile: str):
        for key, btn in self.profile_buttons.items():
            btn.setText("✓ Active profile" if key == profile else "Use profile")
            btn.setProperty("variant", "primary" if key == profile else "secondary")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _set_profile(self, key: str):
        if key not in PROFILES:
            return
        self.eff.update(PROFILES[key])
        self.eff["profile"] = key
        self._load_into_ui()
        self._commit()
        self.status.setText(f"  {key.title()} profile applied.")

    def _toggle(self, key: str, on: bool):
        if self._loading:
            return
        self.eff[key] = "true" if on else "false"
        # A manual toggle means the profile is now custom, but keep the chosen name as base.
        if key in ("reduce_motion",) and on:
            self.eff["reduce_motion"] = "true"
        self._commit()

    def _intensity_changed(self, value: int):
        self.intensity_label.setText(f"{value / 100:.2f}×")
        if self._loading:
            return
        self.eff["intensity"] = f"{value / 100:.2f}"
        self._commit()

    def _style_changed(self, _index: int):
        if self._loading:
            return
        self.eff["dynamic_style"] = self.style_box.currentData()
        self._commit()

    def _commit(self):
        write_conf(self.eff)
        notes = apply_system_effects(self.eff)
        wall_ok = apply_wallpaper_state(self.eff, self.status)
        # Persist dynamic style for Theme Manager / next session.
        try:
            p = Path.home() / ".config" / "coresec" / "theme.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            data["dynamic_style"] = self.eff.get("dynamic_style", "glass")
            p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass
        msg = "  Saved effects.conf."
        if notes:
            msg += "  " + "; ".join(notes) + "."
        msg += "  Wallpaper updated." if wall_ok else "  Wallpaper change could not reach plasmashell (is Plasma running?)."
        self.status.setText(msg)
        self._highlight_profile(self.eff.get("profile", "balanced"))
        self.profile_status.setText(
            f"Active profile: {self.eff.get('profile', 'balanced').title()}   ·   intensity {self.eff.get('intensity', '1.0')}×   ·   "
            f"wallpaper style: {self.style_box.currentText()}"
        )

    def _apply_all(self):
        self._commit()
        self.status.setText("  " + (self.status.text().strip()))


def apply_named_profile(key: str) -> int:
    eff = dict(DEFAULTS)
    eff.update(read_effects())
    eff.update(PROFILES[key])
    eff["profile"] = key
    write_conf(eff)
    apply_system_effects(eff)
    ok = apply_wallpaper_state(eff, None)
    print(f"profile={key} wallpaper={'updated' if ok else 'not-updated'}")
    return 0


def main() -> int:
    if "--print-auto" in sys.argv:
        profile, reason = detect_auto_profile()
        print(profile)
        return 0
    if "--auto" in sys.argv:
        profile, reason = detect_auto_profile()
        print(f"auto profile={profile} reason={reason}")
        return apply_named_profile(profile)
    if "--profile" in sys.argv:
        try:
            key = sys.argv[sys.argv.index("--profile") + 1].strip().lower()
        except IndexError:
            key = "balanced"
        if key == "auto":
            profile, reason = detect_auto_profile()
            print(f"auto profile={profile} reason={reason}")
            return apply_named_profile(profile)
        if key in PROFILES:
            return apply_named_profile(key)
        print("usage: coresec-effects [--profile cinematic|balanced|performance|auto] [--auto] [--print-auto]")
        return 2
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.VisualEffects")
    apply_style(app, "CoreSec Visual Effects")
    w = EffectsWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
