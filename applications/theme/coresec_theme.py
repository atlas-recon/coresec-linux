#!/usr/bin/env python3
"""CoreSec Theme Manager — original wallpapers, colour schemes and the CoreSec Glass global theme."""
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QSize, QTimer
from PyQt6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    Card, CoreSecWindow, apply_style, asset, launch_detached, load_tokens,
    make_button, make_label, read_effects, run_cmd, which,
)

WALLPAPER_DIRS = [Path("/usr/share/backgrounds/coresec"), Path(__file__).resolve().parents[2] / "wallpapers" / "static"]

WALLPAPERS = [
    ("coresec-landscape.jpg", "CoreSec Landscape", "Real mountain/tundra landscape — the default CoreSec desktop."),
    ("coresec-earth.png", "CoreSec Earth", "Neutral pearl-glass planet horizon with the smoky CoreSec lockup (alternative CoreSec wallpaper)."),
    ("coresec-orbital.jpg", "CoreSec Orbital", "Early dark CoreSec composition with orbit rings (legacy extra wallpaper)."),
    ("coresec-minimal.png", "Minimal Black", "Quiet, centred CoreSec logo on deep black with a subtle glow."),
    ("coresec-neon-abstract.png", "Abstract Ribbons", "Flowing light ribbons for a bold, modern desktop (legacy extra wallpaper)."),
    ("coresec-letter-rain.png", "Letter Rain", "Falling letters and code characters (static artwork)."),
    ("coresec-professional-light.png", "Clean Professional Light", "Bright, airy layout with restrained brand accents — ideal for daytime work."),
]

# Living wallpapers were retired in round 2: the desktop now uses the static
# CoreSec Landscape wallpaper by default (org.kde.image).
DYNAMIC_THEMES = []

COLOR_SCHEMES = [
    ("CoreSecAurora", "CoreSec Aurora", "Dark smoky-glass Plasma scheme with pearl-white highlights and neutral silver accents.", True,
     {"bg": "#0D1117", "surface": "#141A22", "surface2": "#1E2630", "accent": "#DCE6F0", "accent2": "#C9D5E3"}),
    ("CoreSecDaylight", "CoreSec Daylight", "Bright daylight glass scheme with graphite accents for light rooms and daytime work.", False,
     {"bg": "#EEF1F5", "surface": "#FFFFFF", "surface2": "#E7EBF0", "accent": "#3B4655", "accent2": "#556272"}),
]

PV = ["X-Plasma-API-Minimum-Version"]


def find_wallpaper(filename: str) -> Path | None:
    for d in WALLPAPER_DIRS:
        p = d / filename
        if p.exists():
            return p
    return None


def qdbus_eval(script: str) -> tuple[bool, str]:
    if which("qdbus6"):
        rc, out, err = run_cmd(["qdbus6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script], timeout=8)
        if rc == 0 and "error" not in (out + err).lower():
            return True, (out + err).strip()
    if which("gdbus"):
        rc, out, err = run_cmd(["gdbus", "call", "--session", "--dest", "org.kde.plasmashell", "--object-path", "/PlasmaShell",
                                "--method", "org.kde.PlasmaShell.evaluateScript", script], timeout=8)
        if rc == 0 and "error" not in (out + err).lower():
            return True, (out + err).strip()
    return False, (out + err) if 'out' in locals() else "D-Bus tools or plasmashell not available"


def apply_static_wallpaper(path: Path) -> tuple[bool, str]:
    if which("plasma-apply-wallpaperimage"):
        rc, out, err = run_cmd(["plasma-apply-wallpaperimage", str(path)], timeout=12)
        if rc == 0:
            return True, out.strip() or "Wallpaper applied."
    # D-Bus scripting fallback (works on Plasma 5 and 6)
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
    ok, msg = qdbus_eval(script)
    if ok:
        return True, "Wallpaper applied through Plasma scripting."
    # Last resort: KDE config file direct patch
    try:
        import configparser
        cfg_path = Path.home() / ".config" / "plasma-org.kde.plasma.desktop-appletsrc"
        text = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
        lines = text.splitlines()
        # Replace each existing image config, or append a minimal fallback block if none exists.
        replaced = False
        out_lines = []
        current = ""
        for line in lines:
            if line.startswith("[") and line.endswith("]"):
                current = line
            if current.startswith("[Containments][") and current.endswith("[Wallpaper][org.kde.image][General]") and line.startswith("Image="):
                out_lines.append(f"Image={uri}")
                replaced = True
            else:
                out_lines.append(line)
        if replaced:
            cfg_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
            return True, "Wallpaper configuration updated. Reloading Plasma is recommended."
    except Exception as e:
        return False, f"Could not apply wallpaper: {msg or e}"
    return False, f"Plasma scripting unavailable: {msg}"


def apply_dynamic_wallpaper(style: str, image: Path) -> tuple[bool, str]:
    fx = read_effects()
    intensity = "1.0"
    if fx.get("profile") == "performance":
        intensity = "0.45"
    elif fx.get("profile") == "cinematic":
        intensity = "1.25"
    script = (
        'var ds = desktops();\n'
        'for (var i = 0; i < ds.length; i++) {\n'
        '  var d = ds[i];\n'
        '  d.wallpaperPlugin = "org.coresec.dynamic";\n'
        '  d.currentConfigGroup = ["Wallpaper", "org.coresec.dynamic", "General"];\n'
        f'  d.writeConfig("Style", {json.dumps(style)});\n'
        f'  d.writeConfig("Image", {json.dumps(image.as_uri())});\n'
        f'  d.writeConfig("Intensity", {json.dumps(intensity)});\n'
        f'  d.writeConfig("ShowLogo", "true");\n'
        f'  d.writeConfig("Glow", "true");\n'
        f'  d.writeConfig("Particles", {"false" if fx.get("profile") == "performance" else "true"});\n'
        f'  d.writeConfig("Letters", "true");\n'
        f'  d.writeConfig("Rain", {"true" if style == "rain" else "false"});\n'
        '  d.reloadConfig();\n'
        '}\n'
    )
    ok, msg = qdbus_eval(script)
    return ok, ("Dynamic wallpaper activated." if ok else f"Could not activate dynamic wallpaper: {msg}")


def apply_color_scheme(name: str) -> tuple[bool, str]:
    if which("plasma-apply-colorscheme"):
        rc, out, err = run_cmd(["plasma-apply-colorscheme", name], timeout=12)
        if rc == 0:
            return True, out.strip() or f"Colour scheme {name} applied."
        return False, (err or out or f"plasma-apply-colorscheme exited with code {rc}").strip()
    if which("plasma-apply-colorscheme6"):
        rc, out, err = run_cmd(["plasma-apply-colorscheme6", name], timeout=12)
        return rc == 0, (out or err).strip()
    return False, "plasma-apply-colorscheme is not available on this system."


def save_app_theme(light: bool, name: str):
    p = Path.home() / ".config" / "coresec" / "theme.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"light": light, "name": name}
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class Preview(QFrame):
    def __init__(self, path: Path | None, width: int = 420, height: int = 236):
        super().__init__()
        self.setFixedSize(width, height)
        self.setStyleSheet("background: #05070B; border-radius: 12px; border: 1px solid #2A323D;")
        self.img = QLabel(self)
        self.img.setGeometry(1, 1, width - 2, height - 2)
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setScaledContents(False)
        self.img.setStyleSheet("border: none; background: transparent;")
        if path and path.exists():
            pm = QPixmap(str(path))
            if not pm.isNull():
                pm = pm.scaled(width - 2, height - 2, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                x = max(0, (pm.width() - (width - 2)) // 2)
                y = max(0, (pm.height() - (height - 2)) // 2)
                self.img.setPixmap(pm.copy(x, y, width - 2, height - 2))


class Swatch(QWidget):
    def __init__(self, colors: dict, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.setFixedSize(224, 84)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(QPen(QColor("#2A323D"), 1))
        p.setBrush(QColor(self.colors["bg"]))
        p.drawRoundedRect(r, 10, 10)
        # window mock
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.colors["surface"]))
        p.drawRoundedRect(14, 24, 120, 48, 7, 7)
        p.setBrush(QColor(self.colors["accent"]))
        p.drawRoundedRect(24, 36, 56, 8, 4, 4)
        p.setBrush(QColor(self.colors["surface2"]))
        p.drawRoundedRect(24, 50, 92, 6, 3, 3)
        p.setBrush(QColor(self.colors["accent2"]))
        p.drawEllipse(150, 34, 22, 22)
        p.setBrush(QColor(self.colors["accent"]))
        p.drawRoundedRect(184, 36, 26, 8, 4, 4)
        p.setBrush(QColor(self.colors["surface2"]))
        p.drawRoundedRect(150, 66, 60, 6, 3, 3)
        p.end()


class ThemeCard(Card):
    def __init__(self, title: str, blurb: str, preview: Path | None, action_text: str, on_action, tag: str = "", parent=None):
        super().__init__(parent, margins=(14, 14, 14, 14), spacing=8)
        self.setStyleSheet(self.styleSheet())
        self.preview = Preview(preview, 420, 236)
        self.v.addWidget(self.preview)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(make_label(title, "CardTitle", 10, 600, "Space Grotesk"), 1)
        if tag:
            head.addWidget(make_label(tag, "PillGreen" if "DYNAMIC" in tag else "Pill"))
        self.v.addLayout(head)
        desc = make_label(blurb, "CardSub", 7, wrap=True)
        desc.setMinimumHeight(34)
        self.v.addWidget(desc)
        btn = make_button(action_text, "primary")
        btn.clicked.connect(on_action)
        self.v.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft)


class ThemeWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Theme Manager",
            "CORESEC APPEARANCE",
            "Theme Manager",
            "Original CoreSec wallpapers and colour schemes, applied through real KDE Plasma tools.",
        )
        self.status = make_label("Ready.", "Dim", 6, wrap=True)
        self._build_wallpapers()
        self._build_dynamic()
        self._build_colours()
        self._build_look()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_current)
        self.timer.start(5000)
        self._refresh_current()
        self.refresh_current_scheme()

    def _apply(self, ok: bool, msg: str):
        self.status.setText(("  ✓  " if ok else "  ✕  ") + msg)
        color = load_tokens()["accent2_text"] if ok else load_tokens()["danger"]
        self.status.setStyleSheet(f"color: {color}; background: transparent;")

    def _wall_card(self, filename: str, title: str, blurb: str) -> ThemeCard:
        path = find_wallpaper(filename)
        def do_apply():
            if path is None:
                self._apply(False, "Wallpaper file is missing.")
                return
            ok, msg = apply_static_wallpaper(path)
            self._apply(ok, msg)
            if ok:
                self._write_state(filename)
        tag = "ANIMATED OPTION" if filename == "coresec-letter-rain.png" else "ORIGINAL"
        return ThemeCard(title, blurb, path, "Apply wallpaper", do_apply, tag)

    def _write_state(self, filename: str):
        try:
            p = Path.home() / ".config" / "coresec" / "theme.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
            data["wallpaper"] = filename
            p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass

    def _build_wallpapers(self):
        root = QVBoxLayout()
        root.setSpacing(12)
        note = make_label(
            "CoreSec wallpapers: CoreSec Landscape (cherry-blossom sunset) is the default; the others are optional extras. Select one to apply it to every Plasma desktop.",
            "CardSub", wrap=True)
        root.addWidget(note)
        grid = QGridLayout()
        grid.setSpacing(14)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for i, (fname, title, blurb) in enumerate(WALLPAPERS):
            grid.addWidget(self._wall_card(fname, title, blurb), i // 2, i % 2)
        root.addLayout(grid)
        root.addWidget(self.status)
        root.addStretch(1)
        self.wallpapers_page = self.scroll_page(root)
        self.add_page("Wallpapers", self.wallpapers_page, "▣")

    def _build_dynamic(self):
        root = QVBoxLayout()
        root.setSpacing(12)
        intro = Card(margins=(18, 14, 18, 14), spacing=5, hi=True)
        intro.set_header("Static liquid glass wallpaper", "The desktop always uses a crisp static image")
        intro.v.addWidget(make_label(
            "The desktop background uses the static CoreSec Landscape wallpaper (cherry-blossom sunset) by default so the liquid-glass "
            "panels stay sharp and the wallpaper switching stays dependable. Choose CoreSec Landscape or any extra wallpaper on the "
            "Wallpapers page; panel transparency and blur are adjusted on the Glass page of CoreSec Customization Center.", "CardSub", wrap=True))
        root.addWidget(intro)
        root.addStretch(1)
        self.dynamic_page = self.scroll_page(root)
        self.add_page("Wallpaper Info", self.dynamic_page, "✦")

    def _write_dynamic(self, style: str):
        try:
            p = Path.home() / ".config" / "coresec" / "theme.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            data["dynamic_style"] = style
            p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass

    def _build_colours(self):
        root = QVBoxLayout()
        root.setSpacing(14)
        root.addWidget(make_label("Choose a CoreSec colour scheme. It changes Plasma panels, controls, selection colours and supported applications.", "CardSub", wrap=True))
        row = QHBoxLayout()
        row.setSpacing(14)
        for name, title, blurb, light, cols in COLOR_SCHEMES:
            card = Card(margins=(18, 16, 18, 16), spacing=9)
            card.set_header(title, blurb)
            sw = Swatch(cols)
            card.v.addWidget(sw, 0, Qt.AlignmentFlag.AlignLeft)
            def apply(n=name, lt=light, t=title):
                ok, msg = apply_color_scheme(n)
                save_app_theme(lt, t)
                self._apply(ok, msg + ("  CoreSec apps will use this palette on next launch." if ok else ""))
            b = make_button("Apply colour scheme", "primary")
            b.clicked.connect(apply)
            card.v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            row.addWidget(card, 1)
        root.addLayout(row)

        info = Card(margins=(18, 14, 18, 14), spacing=6)
        info.set_header("Current Plasma colour scheme", "Read from plasma-apply-colorscheme --list" if which("plasma-apply-colorscheme") else "KDE colour scheme")
        self.scheme_label = make_label("Checking…", "Mono", 7, wrap=True)
        info.v.addWidget(self.scheme_label)
        root.addWidget(info)
        root.addWidget(self.status)
        root.addStretch(1)
        self.colours_page = self.scroll_page(root)
        self.add_page("Colours", self.colours_page, "◐")

    def refresh_current_scheme(self):
        txt = "plasma-apply-colorscheme is not installed."
        if which("plasma-apply-colorscheme"):
            rc, out, err = run_cmd(["plasma-apply-colorscheme", "--list"], timeout=8)
            if rc == 0:
                lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
                current = "unknown"
                for ln in lines:
                    if "current" in ln.lower() or "active" in ln.lower():
                        current = ln
                        break
                ours = [ln for ln in lines if "CoreSec" in ln]
                txt = (f"Active: {current}\n" if current != "unknown" else "") + "CoreSec schemes available: " + (", ".join(ours) if ours else "not listed yet (files are installed in /usr/share/color-schemes)")
                if not ours and len(lines) <= 3:
                    txt = "\n".join(lines)
            else:
                txt = (err or out).strip() or "Could not list colour schemes."
        else:
            # Look at the file directly as a fallback hint.
            try:
                rc, out, _ = run_cmd(["kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "ColorScheme"], timeout=4)
                if rc == 0 and out.strip():
                    txt = f"Active scheme: {out.strip()}  ·  CoreSec Aurora and CoreSec Daylight are installed."
            except Exception:
                pass
        self.scheme_label.setText(txt)

    def _build_look(self):
        root = QVBoxLayout()
        root.setSpacing(14)
        g = Card(margins=(18, 16, 18, 16), spacing=9, hi=True)
        g.set_header("CoreSec Glass global theme", "Plasma look and feel · colour scheme · icons · cursor · splash · panel layout")
        g.v.addWidget(make_label(
            "The complete CoreSec desktop: a floating top bar with the CoreSec launcher, the compact round CoreSec dock pill, the CoreSec "
            "icon and cursor themes, the neutral pearl/smoke-glass colour scheme, the custom CoreSec splash and the static CoreSec Earth "
            "wallpaper. Applying the global theme resets the panels to the CoreSec default layout, which is the best way to restore the "
            "intended desktop.", "CardSub", wrap=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        b = make_button("Apply CoreSec Glass theme", "primary")
        b.clicked.connect(self._apply_global)
        row.addWidget(b)
        b2 = make_button("Open Visual Effects", "green")
        b2.clicked.connect(lambda: launch_detached(["coresec-effects"]) if which("coresec-effects") else None)
        row.addWidget(b2)
        b3 = make_button("Open KDE Appearance settings", "secondary")
        b3.clicked.connect(lambda: launch_detached(["kcmshell6", "kcm_lookandfeel"]) if which("kcmshell6") else (launch_detached(["systemsettings"]) if which("systemsettings") else None))
        row.addWidget(b3)
        row.addStretch(1)
        g.v.addLayout(row)
        root.addWidget(g)

        info = Card(margins=(18, 16, 18, 16), spacing=8)
        info.set_header("What is installed", "Files shipped by CoreSec Linux")
        desc = (
            "  Wallpapers in /usr/share/backgrounds/coresec (default: coresec-landscape.jpg)\n"
            "  CoreSec Aurora & Daylight neutral Plasma colour schemes\n"
            "  CoreSec icon theme (applications + places) and custom CoreSec cursors\n"
            "  Space Grotesk, Inter and JetBrains Mono fonts\n"
            "  CoreSec Glass Plasma global theme, splash screen and lock-screen accents\n"
            "  CoreSec SDDM login theme with the pearl-dawn landscape and watery clock bubble\n"
            "  CoreSec GRUB boot theme\n"
            "  CoreSec PyQt6 applications with shared design system"
        )
        info.v.addWidget(make_label(desc, "Mono", 7, wrap=True))
        root.addWidget(info)
        root.addWidget(self.status)
        root.addStretch(1)
        self.look_page = self.scroll_page(root)
        self.add_page("Desktop", self.look_page, "✦")

    def _apply_global(self):
        if which("plasma-apply-lookandfeel"):
            rc, out, err = run_cmd(["plasma-apply-lookandfeel", "-a", "org.coresec.aurora"], timeout=15)
            if rc == 0:
                save_app_theme(False, "CoreSec Glass")
                self._apply(True, "CoreSec Glass global theme applied. Panel layout was reset to the CoreSec default.")
                self.refresh_current_scheme()
                return
        landscape = find_wallpaper("coresec-landscape.jpg")
        ok, msg = apply_static_wallpaper(landscape) if landscape else (False, "CoreSec Landscape wallpaper is missing.")
        self._apply(ok, f"plasma-apply-lookandfeel was unavailable; wallpaper step: {msg}")
        self.refresh_current_scheme()

    def _refresh_current(self):
        try:
            p = Path.home() / ".config" / "coresec" / "theme.json"
            data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            info = []
            if data.get("wallpaper"):
                info.append(f"Saved wallpaper: {data['wallpaper']}")
            if not info:
                info.append("Defaults: CoreSec Landscape wallpaper · CoreSec Aurora colour scheme")
            # Keep existing status message if a result is already shown.
            if not self.status.text() or self.status.text() == "Ready.":
                self.status.setText("  " + "  ·  ".join(info))
        except Exception:
            pass

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.ThemeManager")
    apply_style(app, "CoreSec Theme Manager")
    w = ThemeWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
