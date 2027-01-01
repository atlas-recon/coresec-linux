#!/usr/bin/env python3
"""CoreSec UI toolkit — shared PyQt6 design system for all CoreSec Linux applications."""
from __future__ import annotations

import configparser
import json
import math
import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from typing import Iterable, Sequence

from PyQt6.QtCore import (
    QEasingCurve, QEvent, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation,
    QRect, QRectF, QSequentialAnimationGroup, QSize, Qt, QTimer, pyqtProperty, pyqtSignal,
)
from PyQt6.QtGui import (
    QColor, QConicalGradient, QFont, QFontDatabase, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPalette, QPen, QPixmap, QPolygonF, QBrush,
)
from PyQt6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
    QGridLayout, QHBoxLayout, QLabel, QMainWindow, QPushButton, QScrollArea, QSizePolicy,
    QSpacerItem, QStackedWidget, QVBoxLayout, QWidget,
)

APP_ID = "coresec"
VERSION = "1.0"
CODENAME = "Glass"
TAGLINE = "Hack \u2022 Secure \u2022 Innovate"
PURPLE = "#DCE6F0"
GREEN = "#C9D5E3"

# CoreSec "liquid glass" palette: smoky neutral glass surfaces, pearl-white light,
# white type (no electric accent). These tokens drive every CoreSec application through build_qss().
DARK = {
    "bg": "#05070B", "surface": "#0D1117", "surface2": "#141A22", "surface3": "#1E2630",
    "border": "#2A323D", "border_hi": "#4A5666", "text": "#F5F8FB", "muted": "#AEB9C6",
    "dim": "#75808E", "accent": "#DCE6F0", "accent_hi": "#FFFFFF", "accent2": "#C9D5E3",
    "accent2_text": "#D9E4EF", "danger": "#FF6B7A", "warning": "#F3C15B", "info": "#A8C4DD",
    "light": False, "name": "CoreSec Glass",
}
LIGHT = {
    "bg": "#EEF1F5", "surface": "#FFFFFF", "surface2": "#E7EBF0", "surface3": "#D9DFE7",
    "border": "#C6CED8", "border_hi": "#9AA6B5", "text": "#10151C", "muted": "#4B5665",
    "dim": "#7C8795", "accent": "#3B4655", "accent_hi": "#1A222C", "accent2": "#556272",
    "accent2_text": "#3B4655", "danger": "#DC2626", "warning": "#9A5B0B", "info": "#4A6A86",
    "light": True, "name": "CoreSec Daylight",
}

BRAND_SEARCH = [
    Path("/usr/share/coresec/branding"),
    Path("/etc/coresec/branding"),
    Path(__file__).resolve().parents[2] / "branding" / "derived",
]


def asset(name: str) -> Path | None:
    for base in BRAND_SEARCH:
        p = base / name
        if p.exists():
            return p
    return None


def load_tokens() -> dict:
    t = dict(DARK)
    cfg = Path.home() / ".config" / "coresec" / "theme.json"
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if data.get("light"):
        t = dict(LIGHT)
    # accent overrides (validated hex)
    for key in ("accent", "accent_hi", "accent2", "accent2_text"):
        v = data.get(key)
        if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
            t[key] = v
    if data.get("name"):
        t["name"] = str(data["name"])
    # optional explicit background overrides for stealth-like presets
    for key in ("bg", "surface", "surface2", "surface3", "border", "border_hi"):
        v = data.get(key)
        if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
            t[key] = v
    return t


def read_effects() -> dict:
    defaults = {
        "profile": "balanced", "reduce_motion": "false", "animated_wallpaper": "true",
        "floating_letters": "true", "dynamic_style": "glass", "blur": "true",
        "window_animations": "true", "terminal_typing": "true", "splash": "true",
    }
    files = [Path("/etc/xdg/coresec/effects.conf"), Path.home() / ".config" / "coresec" / "effects.conf"]
    for f in files:
        try:
            cp = configparser.ConfigParser()
            cp.read(f, encoding="utf-8")
            for sec in cp.sections():
                for k, v in cp.items(sec):
                    defaults[k] = v.strip().lower()
        except Exception:
            pass
    return defaults


def animations_enabled() -> bool:
    fx = read_effects()
    return fx.get("window_animations", "true") == "true" and fx.get("reduce_motion", "false") != "true"


def load_fonts() -> None:
    for base in (
        Path("/usr/share/fonts/coresec"),
        Path("/usr/share/fonts/TTF"),
        Path("/usr/share/fonts"),
        Path(__file__).resolve().parents[2] / "branding" / "fonts",
    ):
        if not base.exists():
            continue
        for pattern in ("SpaceGrotesk*.ttf", "Inter*.ttf", "JetBrainsMono*.ttf"):
            for path in base.glob(pattern):
                QFontDatabase.addApplicationFont(str(path))


def make_font(family: str, size: int, weight: int = 400, spacing: float = 0.0) -> QFont:
    f = QFont(family, size)
    if family == "Inter":
        f.setFamilies(["Inter", "Noto Sans", "DejaVu Sans"])
    elif family == "Space Grotesk":
        f.setFamilies(["Space Grotesk", "Inter", "Noto Sans"])
    elif family == "JetBrains Mono":
        f.setFamilies(["JetBrains Mono", "DejaVu Sans Mono", "monospace"])
        f.setStyleHint(QFont.StyleHint.Monospace)
    f.setWeight(QFont.Weight(weight))
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def build_qss(t: dict, scale: float = 1.0) -> str:
    """Stylesheet for CoreSec apps. `scale` grows every font size proportionally so that
    text keeps pace with the window when it is maximised / resized (see CoreSecWindow)."""
    s = max(0.85, min(2.0, float(scale or 1.0)))

    def px(n: int) -> str:
        return f"{max(7, int(round(n * s)))}px"

    return f"""
* {{ outline: 0; }}
QMainWindow, QWidget#Root, QDialog {{ background: {t['bg']}; color: {t['text']}; }}
QWidget {{ color: {t['text']}; font-family: 'Inter'; font-size: {px(14)}; }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border_hi']}; padding: 6px 9px; border-radius: 6px; }}
QFrame#Sidebar {{ background: {t['surface']}; border-right: 1px solid {t['border']}; }}
QLabel#BrandName {{ color: {t['text']}; }}
QLabel#BrandTag {{ color: {t['muted']}; }}
QLabel#Kicker {{ color: {t['accent2_text']}; }}
QLabel#H1 {{ color: {t['text']}; }}
QLabel#Subtitle {{ color: {t['muted']}; }}
QLabel#CardTitle {{ color: {t['text']}; }}
QLabel#CardSub {{ color: {t['muted']}; }}
QLabel#Mono {{ font-family: 'JetBrains Mono'; }}
QLabel#Muted {{ color: {t['muted']}; }}
QLabel#Dim {{ color: {t['dim']}; }}
QLabel#Metric {{ color: {t['text']}; }}
QLabel#Accent {{ color: {t['accent_hi']}; }}
QLabel#Green {{ color: {t['accent2_text']}; }}
QLabel#Danger {{ color: {t['danger']}; font-weight: 600; }}
QLabel#Warning {{ color: {t['warning']}; }}
QLabel#Pill {{ background: {t['surface2']}; color: {t['accent_hi']}; border: 1px solid {t['border_hi']}; border-radius: 11px; padding: 3px 10px; font-family: 'JetBrains Mono'; font-size: {px(10)}; }}
QLabel#PillGreen {{ background: rgba(255,255,255,0.08); color: {t['accent2_text']}; border: 1px solid rgba(255,255,255,0.22); border-radius: 11px; padding: 3px 10px; font-family: 'JetBrains Mono'; font-size: {px(10)}; }}
QFrame#Card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 18px; }}
QFrame#CardHi {{ background: {t['surface2']}; border: 1px solid {t['border_hi']}; border-radius: 18px; }}
QFrame#Inset {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 11px; }}
QFrame#Divider {{ background: {t['border']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#SidebarDivider {{ background: {t['border']}; max-height: 1px; min-height: 1px; border: none; }}

QPushButton {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 13px; padding: 9px 16px; font-weight: 500; }}
QPushButton:hover {{ background: {t['surface3']}; border-color: {t['border_hi']}; }}
QPushButton:pressed {{ background: {t['surface2']}; }}
QPushButton:disabled {{ color: {t['dim']}; border-color: {t['border']}; background: {t['surface']}; }}
QPushButton[variant="primary"] {{ background: rgba(255,255,255,0.16); color: {t['text']}; border: 1px solid rgba(255,255,255,0.42); font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: rgba(255,255,255,0.27); color: {t['text']}; border-color: rgba(255,255,255,0.6); }}
QPushButton[variant="primary"]:pressed {{ background: rgba(255,255,255,0.10); }}
QPushButton[variant="green"] {{ background: rgba(255,255,255,0.09); color: {t['text']}; border: 1px solid rgba(255,255,255,0.28); font-weight: 600; }}
QPushButton[variant="green"]:hover {{ background: rgba(255,255,255,0.18); }}
QPushButton[variant="danger"] {{ background: rgba(255,92,122,0.10); color: {t['danger']}; border: 1px solid rgba(255,92,122,0.40); }}
QPushButton[variant="danger"]:hover {{ background: rgba(255,92,122,0.20); }}
QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent; color: {t['muted']}; }}
QPushButton[variant="ghost"]:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QPushButton[variant="nav"] {{ background: transparent; color: {t['muted']}; border: 1px solid transparent; border-radius: 10px; padding: 11px 14px; text-align: left; font-weight: 500; }}
QPushButton[variant="nav"]:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QPushButton[variant="nav"]:checked {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border_hi']}; border-left: 3px solid rgba(255,255,255,0.55); font-weight: 600; }}
QPushButton[variant="tile"] {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 16px; padding: 16px; text-align: left; font-weight: 600; }}
QPushButton[variant="tile"]:hover {{ background: {t['surface2']}; border-color: {t['accent']}; }}
QPushButton[variant="tile"][selected="true"] {{ background: {t['surface2']}; border: 2px solid {t['accent']}; }}
QPushButton[variant="chip"] {{ background: {t['surface2']}; color: {t['muted']}; border: 1px solid {t['border']}; border-radius: 16px; padding: 6px 14px; font-size: {px(13)}; }}
QPushButton[variant="chip"]:hover {{ color: {t['text']}; border-color: {t['border_hi']}; }}
QPushButton[variant="chip"]:checked {{ background: rgba(255,255,255,0.18); color: {t['text']}; border-color: rgba(255,255,255,0.48); }}

QLineEdit, QPlainTextEdit, QTextEdit {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 12px; padding: 9px 12px; selection-background-color: rgba(255,255,255,0.24); selection-color: {t['text']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid rgba(255,255,255,0.45); }}
QLineEdit::placeholder {{ color: {t['dim']}; }}
QPlainTextEdit#Log {{ font-family: 'JetBrains Mono'; font-size: {px(12)}; background: #0B0F15; color: #EEF2F6; border: 1px solid {t['border']}; padding: 12px; }}
QComboBox {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 8px 12px; min-height: 20px; }}
QComboBox:hover {{ border-color: {t['border_hi']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border_hi']}; selection-background-color: rgba(255,255,255,0.20); selection-color: {t['text']}; padding: 4px; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 3px 1px 3px 1px; }}
QScrollBar::handle:vertical {{ background: {t['border_hi']}; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: #9AA6B5; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 3px; }}
QScrollBar::handle:horizontal {{ background: {t['border_hi']}; border-radius: 4px; min-width: 32px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QTableWidget, QTableView {{ background: {t['surface']}; alternate-background-color: {t['surface2']}; color: {t['text']}; gridline-color: {t['border']}; border: 1px solid {t['border']}; border-radius: 11px; selection-background-color: rgba(255,255,255,0.18); selection-color: {t['text']}; }}
QHeaderView::section {{ background: {t['surface2']}; color: {t['muted']}; border: none; border-bottom: 1px solid {t['border']}; padding: 8px 10px; font-family: 'JetBrains Mono'; font-size: {px(10)}; font-weight: 600; }}
QTableCornerButton::section {{ background: {t['surface2']}; border: none; }}
QProgressBar {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 5px; height: 9px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QCheckBox {{ color: {t['text']}; spacing: 8px; }}
QSlider::groove:horizontal {{ height: 6px; background: {t['surface3']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {t['text']}; border: 2px solid {t['accent']}; width: 14px; margin: -6px 0; border-radius: 9px; }}
QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border_hi']}; padding: 6px; border-radius: 12px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: rgba(255,255,255,0.14); }}
QMessageBox {{ background: {t['surface']}; }}
"""


def apply_style(app: QApplication, app_name: str = "") -> dict:
    load_fonts()
    app.setStyle("Fusion")
    t = load_tokens()
    app.setStyleSheet(build_qss(t))
    if app_name:
        app.setApplicationDisplayName(app_name)
    app.setFont(make_font("Inter", 10))
    icon = asset("coresec-emblem-light.png")
    if icon:
        app.setWindowIcon(QIcon(str(icon)))
    return t


def make_label(text: str = "", role: str = "Body", size: int | None = None, weight: int = 400,
               family: str | None = None, spacing: float = 0.0, wrap: bool = False,
               color: str | None = None, align=None) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName(role)
    fam = family
    if fam is None:
        fam = {"Kicker": "JetBrains Mono", "Mono": "JetBrains Mono", "Pill": "JetBrains Mono",
               "PillGreen": "JetBrains Mono", "H1": "Space Grotesk", "BrandName": "Space Grotesk",
               "Metric": "Space Grotesk", "CardTitle": "Space Grotesk"}.get(role, "Inter")
    sz = size if size is not None else {"H1": 15, "Kicker": 5, "BrandName": 9, "CardTitle": 9,
                                        "Metric": 13, "Pill": 4, "PillGreen": 4, "Mono": 6}.get(role, 9)
    lab.setFont(make_font(fam, sz, weight, spacing))
    if wrap:
        lab.setWordWrap(True)
    if color:
        lab.setStyleSheet(f"color: {color}; background: transparent;")
    if align is not None:
        lab.setAlignment(align)
    lab.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    return lab


def make_button(text: str, variant: str = "secondary", icon: QIcon | None = None, tooltip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setProperty("variant", variant)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon is not None and not icon.isNull():
        btn.setIcon(icon)
        btn.setIconSize(QSize(16, 16))
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


def launch_detached(cmd: Sequence[str] | str, fallback_terminal: bool = False) -> bool:
    args = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
    if not args:
        return False
    try:
        subprocess.Popen(args, stdin=subprocess.DEVNULL if not fallback_terminal else None,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
        return True
    except Exception:
        return False


def run_cmd(args: Sequence[str] | str, timeout: float = 10.0, shell: bool = False) -> tuple[int, str, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, errors="replace",
                           timeout=timeout, shell=shell)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or "") if isinstance(e.stdout, str) else "", "timed out"
    except Exception as e:
        return 127, "", str(e)


def which(binary: str) -> str | None:
    return shutil.which(binary)


def is_live() -> bool:
    return Path("/etc/coresec/live").exists() or Path("/run/archiso").is_dir()


def kcm_exists(name: str) -> bool:
    for base in (Path("/usr/lib/qt6/plugins/kcms"), Path("/usr/lib64/qt6/plugins/kcms"), Path("/usr/lib/qt/plugins/kcms")):
        if base.exists() and (list(base.glob(name + ".so")) or name in [p.name for p in base.glob("*.so")]):
            return True
    return False


def kcm_available(candidates: Sequence[str]) -> str | None:
    for c in candidates:
        if kcm_exists(c):
            return c
    return None


def open_system_settings(module_candidates: Sequence[str] | str = ()) -> bool:
    cands = [module_candidates] if isinstance(module_candidates, str) else list(module_candidates)
    module = kcm_available(cands)
    if module and which("kcmshell6"):
        return launch_detached(["kcmshell6", module])
    if which("systemsettings"):
        return launch_detached(["systemsettings"])
    if which("systemsettings6"):
        return launch_detached(["systemsettings6"])
    return False


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------
class Card(QFrame):
    def __init__(self, parent=None, hi: bool = False, margins=(20, 18, 20, 18), spacing: int = 12):
        super().__init__(parent)
        self.setObjectName("CardHi" if hi else "Card")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(*margins)
        self.v.setSpacing(spacing)
        self.h = QHBoxLayout()
        self.h.setSpacing(10)
        self.title_label: QLabel | None = None
        self.subtitle_label: QLabel | None = None

    def set_header(self, title: str, subtitle: str = "", right_widget: QWidget | None = None):
        row = QHBoxLayout()
        row.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title_label = make_label(title, "CardTitle")
        col.addWidget(self.title_label)
        if subtitle:
            self.subtitle_label = make_label(subtitle, "CardSub", 6, wrap=True)
            col.addWidget(self.subtitle_label)
        row.addLayout(col, 1)
        if right_widget is not None:
            row.addWidget(right_widget, 0, Qt.AlignmentFlag.AlignTop)
        self.v.addLayout(row)
        return row


class PageHeader(QWidget):
    def __init__(self, kicker: str, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 6)
        self.v.setSpacing(5)
        k = make_label(kicker.upper(), "Kicker", 5, 600, "JetBrains Mono", 2.2)
        h = make_label(title, "H1", 17, 600, "Space Grotesk", -0.2)
        s = make_label(subtitle, "Subtitle", 8, 400, wrap=True)
        self.v.addWidget(k)
        self.v.addWidget(h)
        self.v.addWidget(s)


class StatCard(Card):
    def __init__(self, title: str, value: str = "—", sub: str = "", accent: bool = False, parent=None):
        super().__init__(parent, margins=(18, 14, 18, 14), spacing=5)
        self.title_label = make_label(title.upper(), "Kicker", 4, 600, "JetBrains Mono", 1.8, color=load_tokens()["accent2_text"] if accent else load_tokens()["muted"])
        self.value_label = make_label(value, "Metric", 14, 600, "Space Grotesk")
        self.sub_label = make_label(sub, "Muted", 6)
        self.v.addWidget(self.title_label)
        self.v.addWidget(self.value_label)
        self.v.addWidget(self.sub_label)

    def set(self, value: str, sub: str | None = None):
        self.value_label.setText(value)
        if sub is not None:
            self.sub_label.setText(sub)


class ToggleSwitch(QAbstractButton):
    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(48, 28)
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def get_offset(self) -> float:
        return self._offset

    def set_offset(self, v: float):
        self._offset = float(v)
        self.update()

    offset = pyqtProperty(float, fget=get_offset, fset=set_offset)

    def paintEvent(self, event):
        t = load_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 2, self.width() - 2, self.height() - 4)
        off = QColor(t["surface3"])
        on = QColor(t["accent"])
        col = QColor(
            int(off.red() + (on.red() - off.red()) * self._offset),
            int(off.green() + (on.green() - off.green()) * self._offset),
            int(off.blue() + (on.blue() - off.blue()) * self._offset),
        )
        p.setPen(QPen(QColor(t["border_hi"] if self._offset < 0.5 else t["accent_hi"]), 1))
        p.setBrush(col)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = 4 + (self.width() - 8 - d) * self._offset
        p.setPen(Qt.PenStyle.NoPen)
        if self._offset > 0.5:
            p.setBrush(QColor(255, 255, 255))
        else:
            p.setBrush(QColor(t["text"]))
        p.drawEllipse(QRectF(x, 5, d, d))
        if self._offset > 0.5:
            p.setBrush(QColor(t["accent2"]))
            p.drawEllipse(QRectF(x + d - 7, 5 + d / 2 - 2, 4, 4))
        p.end()


class RingGauge(QWidget):
    def __init__(self, title: str = "CPU", subtitle: str = "load", color: str | None = None, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._display = 0.0
        self.title = title
        self.subtitle = subtitle
        self.color = color
        self.setMinimumSize(178, 190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(380)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_value(self) -> float:
        return self._value

    def set_value(self, v: float):
        self._value = max(0.0, min(100.0, float(v)))
        self.update()

    value = pyqtProperty(float, fget=get_value, fset=set_value)

    def set_animated(self, v: float):
        v = max(0.0, min(100.0, float(v)))
        if animations_enabled():
            self._anim.stop()
            self._anim.setStartValue(self._value)
            self._anim.setEndValue(v)
            self._anim.start()
        else:
            self.set_value(v)

    def paintEvent(self, event):
        t = load_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        side = min(w - 12, h - 72)
        rect = QRectF((w - side) / 2, 6, side, side)
        pen_w = max(7.0, side * 0.058)
        start, span = 225, -270
        val = max(0.0, min(100.0, self._value))
        # track
        p.setPen(QPen(QColor(t["surface3"]), pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, start * 16, span * 16)
        col = QColor(self.color or t["accent"])
        if val > 0.5:
            # glow
            glow = QColor(col)
            glow.setAlpha(55)
            p.setPen(QPen(glow, pen_w * 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, start * 16, int(span * 16 * val / 100.0))
            p.setPen(QPen(col, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, start * 16, int(span * 16 * val / 100.0))
        # center text
        p.setPen(QColor(t["text"]))
        f = make_font("Space Grotesk", max(13, int(side * 0.145)), 600)
        p.setFont(f)
        p.drawText(QRectF(rect.x(), rect.y() + side * 0.27, side, side * 0.42), Qt.AlignmentFlag.AlignCenter, f"{val:.0f}%")
        p.setPen(QColor(t["muted"]))
        p.setFont(make_font("JetBrains Mono", 5, 600, 1.2))
        p.drawText(QRectF(rect.x(), rect.y() + side * 0.60, side, 20), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.subtitle.upper())
        # bottom label
        p.setPen(QColor(t["text"]))
        p.setFont(make_font("Space Grotesk", 8, 600))
        p.drawText(QRectF(0, h - 50, w, 22), Qt.AlignmentFlag.AlignCenter, self.title)
        p.setPen(QColor(t["muted"]))
        p.setFont(make_font("JetBrains Mono", 4, 500, 0.8))
        p.drawText(QRectF(0, h - 26, w, 18), Qt.AlignmentFlag.AlignCenter, "LIVE")
        p.end()


class Sparkline(QWidget):
    def __init__(self, color: str | None = None, max_points: int = 70, parent=None):
        super().__init__(parent)
        self.values: list[float] = []
        self.color = color
        self.max_points = max_points
        self.setMinimumHeight(70)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def push(self, value: float):
        self.values.append(float(value))
        if len(self.values) > self.max_points:
            self.values = self.values[-self.max_points:]
        self.update()

    def set_values(self, values: Iterable[float]):
        self.values = [float(v) for v in values][-self.max_points:]
        self.update()

    def paintEvent(self, event):
        t = load_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        # baseline grid
        grid = QColor(t["border"])
        grid.setAlpha(110)
        p.setPen(QPen(grid, 1, Qt.PenStyle.DotLine))
        for i in range(1, 4):
            y = 4 + (h - 10) * i / 4
            p.drawLine(QPointF(0, y), QPointF(w, y))
        if len(self.values) < 2:
            p.setPen(QColor(t["dim"]))
            p.setFont(make_font("JetBrains Mono", 5))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "COLLECTING LIVE SAMPLES…")
            p.end()
            return
        vmax = max(max(self.values), 1e-9)
        pad = 5
        pts = []
        n = len(self.values)
        for i, v in enumerate(self.values):
            x = pad + (w - 2 * pad) * i / (n - 1)
            y = (h - pad) - (h - 2 * pad) * (v / vmax)
            pts.append(QPointF(x, y))
        col = QColor(self.color or t["accent"])
        # fill
        path = QPainterPath()
        path.moveTo(pts[0].x(), h - 3)
        for pt in pts:
            path.lineTo(pt)
        path.lineTo(pts[-1].x(), h - 3)
        path.closeSubpath()
        grad = QLinearGradient(0, 0, 0, h)
        c0 = QColor(col)
        c0.setAlpha(85)
        c1 = QColor(col)
        c1.setAlpha(0)
        grad.setColorAt(0, c0)
        grad.setColorAt(1, c1)
        p.fillPath(path, QBrush(grad))
        # line
        pen = QPen(col, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline(QPolygonF(pts))
        # end dot
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(pts[-1], 3.5, 3.5)
        p.end()


class CoreSecWindow(QMainWindow):
    """Main window with the branded CoreSec sidebar and animated stacked pages."""

    def __init__(self, app_name: str, kicker: str, title: str, subtitle: str, window_icon: str = "coresec-emblem", min_size=(1120, 720)):
        super().__init__()
        self.tokens = load_tokens()
        self.setWindowTitle(f"{app_name} — CoreSec Linux")
        self.setWindowIcon(QIcon.fromTheme(window_icon))
        self.setMinimumSize(*min_size)
        self.resize(max(min_size[0], 1220), max(min_size[1], 780))

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- sidebar -------------------------------------------------------
        self._font_scale = 1.0
        self._base_window = (max(min_size[0], 1220), max(min_size[1], 780))
        self._sidebar_base_w = 236
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        self._sidebar = sidebar
        sidebar.setFixedWidth(236)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(18, 22, 18, 18)
        sb.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        mark = QLabel()
        mark.setFixedSize(42, 42)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        em = asset("coresec-emblem-light.png")
        if em:
            pm = QPixmap(str(em))
            mark.setPixmap(pm.scaled(42, 42, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand_col.addWidget(make_label("CORESEC", "BrandName", 10, 700, "Space Grotesk", 1.6))
        kicker_label = make_label("OS  ·  " + app_name.upper(), "Kicker", 4, 500, "JetBrains Mono", 0.8)
        # Explicit font-size keeps the sidebar subtitle from inheriting the 14px widget size.
        kicker_label.setStyleSheet("font-family: 'JetBrains Mono'; font-size: 8px; letter-spacing: 1px; background: transparent;")
        brand_col.addWidget(kicker_label)
        brand_row.addWidget(mark, 0, Qt.AlignmentFlag.AlignVCenter)
        brand_row.addLayout(brand_col, 1)
        sb.addLayout(brand_row)
        sb.addSpacing(12)
        div = QFrame(); div.setObjectName("SidebarDivider"); sb.addWidget(div)
        sb.addSpacing(8)

        self.nav_layout = QVBoxLayout()
        self.nav_layout.setSpacing(5)
        sb.addLayout(self.nav_layout)
        sb.addStretch(1)

        # sidebar footer — real system status
        foot = QFrame(); foot.setObjectName("Inset")
        fl = QVBoxLayout(foot); fl.setContentsMargins(12, 10, 12, 10); fl.setSpacing(3)
        fl.addWidget(make_label("CORESEC LINUX", "Kicker", 4, 600, "JetBrains Mono", 1.5, color=self.tokens["accent_hi"]))
        fl.addWidget(make_label(TAGLINE, "Muted", 5, wrap=True))
        sb.addWidget(foot)
        outer.addWidget(sidebar)

        # ---- content area --------------------------------------------------
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(30, 24, 30, 24)
        cl.setSpacing(14)
        self.header = PageHeader(kicker, title, subtitle)
        cl.addWidget(self.header)
        self.stack = QStackedWidget()
        cl.addWidget(self.stack, 1)
        outer.addWidget(content, 1)
        self.nav_buttons: list[QPushButton] = []
        self._fade_anim = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_font_scale()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_font_scale()

    def _update_font_scale(self):
        """Scale all application text with the window size: at the base 1220 px window the
        scale is 1.0; maximising on 1080p / 1440p / 4K grows the type proportionally
        (up to 1.65x) so letters never stay tiny in a maximised window."""
        try:
            w = self.width()
            if w <= 0:
                return
            base_w = float(self._base_window[0])
            raw = max(1.0, min(1.65, w / base_w))
            quant = round(raw * 20.0) / 20.0
            if abs(quant - self._font_scale) < 0.001:
                return
            self._font_scale = quant
            app = QApplication.instance()
            if app is not None:
                app.setStyleSheet(build_qss(self.tokens, quant))
                app.setFont(make_font("Inter", max(9, int(round(10 * quant)))))
            # Scale every widget that carries an explicit design font (labels, metrics, cards).
            # The original point size is remembered on first visit so repeated resizes never compound.
            for child in self.findChildren(QWidget):
                try:
                    base = child.property("_cs_base_pt")
                    if base is None:
                        base = float(child.font().pointSizeF())
                        if base <= 0:
                            continue
                        child.setProperty("_cs_base_pt", base)
                    f = child.font()
                    f.setPointSizeF(max(6.0, round(float(base) * quant, 1)))
                    child.setFont(f)
                except Exception:
                    continue
            if getattr(self, "_sidebar", None) is not None:
                self._sidebar.setFixedWidth(int(round(self._sidebar_base_w * (0.62 + 0.38 * quant))))
        except Exception:
            pass

    def add_page(self, label: str, widget: QWidget, icon_text: str = "") -> int:
        idx = self.stack.addWidget(widget)
        btn = make_button(label, "nav")
        btn.setCheckable(True)
        btn.setAutoExclusive(True)
        btn.clicked.connect(lambda checked=False, i=idx: self.switch_page(i))
        self.nav_layout.addWidget(btn)
        self.nav_buttons.append(btn)
        if idx == 0:
            btn.setChecked(True)
        return idx

    def switch_page(self, index: int):
        if index == self.stack.currentIndex():
            return
        self.stack.setCurrentIndex(index)
        if anim_enabled():
            w = self.stack.currentWidget()
            eff = QGraphicsOpacityEffect(w)
            w.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(220)
            anim.setStartValue(0.15)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda: w.setGraphicsEffect(None))
            self._fade_anim = anim
            anim.start()

    def scroll_page(self, layout: QVBoxLayout) -> QScrollArea:
        inner = QWidget()
        inner.setLayout(layout)
        layout.setContentsMargins(0, 0, 8, 8)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(inner)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return area


def anim_enabled() -> bool:
    return animations_enabled()


class KVGrid(QWidget):
    """Two-column key/value grid for live statistics."""

    def __init__(self, parent=None, key_width: int = 128):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnMinimumWidth(0, key_width)
        self.grid.setColumnStretch(1, 1)
        self.rows = 0
        self.values: dict[str, QLabel] = {}

    def add(self, key: str, value: str = "—", mono: bool = False) -> QLabel:
        k = make_label(key, "Muted", 7)
        v = make_label(value, "Mono" if mono else "Body", 6 if mono else 8, 500 if mono else 400, wrap=True)
        v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.grid.addWidget(k, self.rows, 0, Qt.AlignmentFlag.AlignTop)
        self.grid.addWidget(v, self.rows, 1, Qt.AlignmentFlag.AlignTop)
        self.values[key] = v
        self.rows += 1
        return v

    def set(self, key: str, value: str):
        if key in self.values:
            self.values[key].setText(value)
