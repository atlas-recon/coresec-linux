#!/usr/bin/env python3
"""CoreSec Linux Installer — branded PyQt6 disk installer driving coresec-install-core."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from partitioning import aligned_free_range, parse_parted_free_regions  # noqa: E402
from corelib.coresec_ui import (  # noqa: E402
    CODENAME, TAGLINE, VERSION, Card, CoreSecWindow, KVGrid, ToggleSwitch, apply_style, asset,
    is_live, launch_detached, load_tokens, make_button, make_label, which,
)

BACKEND = "/usr/local/bin/coresec-install-core"
STEPS = {
    "partition": (1, "Partitioning the target disk…"),
    "format": (2, "Creating FAT32 ESP and ext4 root filesystems…"),
    "mount": (3, "Mounting target filesystems…"),
    "copy": (4, "Copying CoreSec Linux to the target disk (longest step)…"),
    "configure": (5, "Configuring user, locale, hostname and services…"),
    "bootloader": (6, "Installing GRUB bootloader and regenerating initramfs…"),
    "done": (7, "Installation complete"),
}

TIMEZONES = [
    "UTC", "Europe/London", "Europe/Berlin", "Europe/Paris", "Europe/Madrid", "Europe/Rome",
    "Europe/Amsterdam", "Europe/Brussels", "Europe/Vienna", "Europe/Zurich", "Europe/Stockholm",
    "Europe/Oslo", "Europe/Copenhagen", "Europe/Helsinki", "Europe/Warsaw", "Europe/Prague",
    "Europe/Budapest", "Europe/Bucharest", "Europe/Athens", "Europe/Kyiv", "Europe/Istanbul",
    "Europe/Moscow", "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
    "America/Toronto", "America/Vancouver", "America/Mexico_City", "America/Sao_Paulo",
    "America/Argentina/Buenos_Aires", "Africa/Cairo", "Africa/Lagos", "Africa/Johannesburg",
    "Africa/Nairobi", "Asia/Dubai", "Asia/Karachi", "Asia/Kolkata", "Asia/Dhaka", "Asia/Bangkok",
    "Asia/Singapore", "Asia/Shanghai", "Asia/Hong_Kong", "Asia/Tokyo", "Asia/Seoul",
    "Australia/Sydney", "Australia/Melbourne", "Australia/Perth", "Pacific/Auckland",
]

LOCALES = [
    "en_US.UTF-8", "en_GB.UTF-8", "de_DE.UTF-8", "fr_FR.UTF-8", "es_ES.UTF-8", "it_IT.UTF-8",
    "pt_PT.UTF-8", "pt_BR.UTF-8", "nl_NL.UTF-8", "pl_PL.UTF-8", "sv_SE.UTF-8", "da_DK.UTF-8",
    "fi_FI.UTF-8", "nb_NO.UTF-8", "cs_CZ.UTF-8", "tr_TR.UTF-8", "ru_RU.UTF-8", "uk_UA.UTF-8",
    "ar_SA.UTF-8", "he_IL.UTF-8", "hi_IN.UTF-8", "ja_JP.UTF-8", "ko_KR.UTF-8", "zh_CN.UTF-8",
]

KEYMAPS = [
    "us", "gb", "de", "fr", "es", "it", "pt", "br", "nl", "be", "dk", "se", "no", "fi", "is",
    "pl", "cz", "sk", "hu", "ro", "bg", "gr", "tr", "ru", "ua", "il", "ara", "in", "jp", "kr",
]


def fmt_size(n: int) -> str:
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0 or unit == "TiB":
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TiB"


def run_capture(args: list[str], timeout: float = 5.0) -> tuple[int, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout
    except Exception as e:
        return 127, str(e)


def live_disks() -> set[str]:
    """Names of block devices backing the currently booted live medium."""
    out: set[str] = set()
    bootmnt = Path("/run/archiso/bootmnt")
    if not bootmnt.exists():
        return out
    rc, src = run_capture(["findmnt", "-n", "-o", "SOURCE", "/run/archiso/bootmnt"])
    src = src.strip().split("[")[0] if rc == 0 else ""
    if not src:
        return out
    out.add(Path(src).name)
    rc, parent = run_capture(["lsblk", "-no", "PKNAME", src])
    for line in parent.splitlines():
        if line.strip():
            out.add(line.strip())
    return out


@dataclass
class DiskInfo:
    name: str
    path: str
    size: int
    model: str
    tran: str
    rm: str

    @property
    def label(self) -> str:
        rm = " · removable" if str(self.rm) in ("1", "true") else ""
        tran = f" · {self.tran}" if self.tran else ""
        model = f" · {self.model.strip()}" if self.model.strip() else ""
        return f"{self.path}  ·  {fmt_size(self.size)}{model}{tran}{rm}"


@dataclass(frozen=True)
class InstallTarget:
    disk: DiskInfo
    mode: str
    size: int
    start_sector: int = 0
    end_sector: int = 0
    efi_partition: str = ""

    @property
    def label(self) -> str:
        if self.mode == "free-space":
            return f"Unallocated {fmt_size(self.size)} on {self.disk.path}  ?  keep existing partitions"
        return f"{self.disk.label}  ?  ERASE ENTIRE DISK"


def free_space_targets(disk: DiskInfo) -> list[InstallTarget]:
    """Offer aligned GPT free regions that can reuse an existing EFI system partition."""
    if not Path("/sys/firmware/efi").is_dir():
        return []
    rc, tree = run_capture(["lsblk", "-J", "-b", "-o", "PATH,PARTTYPE,FSTYPE,SIZE,TYPE", disk.path])
    if rc != 0:
        return []
    try:
        devices = json.loads(tree or "{}").get("blockdevices", [])
    except json.JSONDecodeError:
        return []
    efi = ""
    pending = list(devices)
    while pending:
        device = pending.pop()
        if str(device.get("type", "")).lower() == "part":
            parttype = str(device.get("parttype") or "").lower()
            fstype = str(device.get("fstype") or "").lower()
            size = int(device.get("size") or 0)
            if parttype == "c12a7328-f81f-11d2-ba4b-00a0c93ec93b" and fstype in ("vfat", "fat", "fat32") and size >= 100 * 1024**2:
                efi = str(device.get("path") or "")
                break
        pending.extend(device.get("children") or [])
    if not efi:
        return []
    rc, output = run_capture(["parted", "-m", "-s", disk.path, "unit", "s", "print", "free"], timeout=15.0)
    if rc != 0:
        return []
    rc, sector = run_capture(["blockdev", "--getss", disk.path])
    try:
        sector_size = int(sector.strip()) if rc == 0 else 512
    except ValueError:
        sector_size = 512
    targets: list[InstallTarget] = []
    for region in parse_parted_free_regions(output, sector_size):
        if region.table != "gpt":
            continue
        aligned = aligned_free_range(region)
        if aligned is None:
            continue
        start, end = aligned
        targets.append(InstallTarget(disk, "free-space", (end - start + 1) * region.sector_size, start, end, efi))
    return targets


def list_disks() -> list[DiskInfo]:
    rc, out = run_capture(["lsblk", "-J", "-b", "-d", "-o", "NAME,PATH,SIZE,MODEL,TRAN,RM,TYPE"])
    if rc != 0:
        rc, out = run_capture(["lsblk", "-J", "-b", "-d", "-o", "NAME,SIZE,MODEL,TRAN,RM,TYPE"])
    if rc != 0:
        return []
    try:
        data = json.loads(out or "{}")
    except Exception:
        return []
    skip = live_disks()
    disks: list[DiskInfo] = []
    for d in data.get("blockdevices", []):
        typ = str(d.get("type") or "disk")
        name = str(d.get("name") or "")
        if typ != "disk" or not name or name in skip or name.startswith(("loop", "zram", "sr", "ram", "fd")):
            continue
        path = str(d.get("path") or f"/dev/{name}")
        try:
            size = int(d.get("size") or 0)
        except Exception:
            size = 0
        disks.append(DiskInfo(name=name, path=path, size=size, model=str(d.get("model") or ""),
                              tran=str(d.get("tran") or ""), rm=str(d.get("rm") or "0")))
    disks.sort(key=lambda x: x.path)
    return disks


def current_timezone() -> str:
    try:
        target = os.path.realpath("/etc/localtime")
        if "/zoneinfo/" in target:
            return target.split("/zoneinfo/", 1)[1]
    except Exception:
        pass
    return "UTC"


def _card_title(card: Card, title: str, subtitle: str = "") -> None:
    card.set_header(title, subtitle)


class InstallerWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Installer", "CORESEC INSTALLER", "Install CoreSec Linux",
            f"Version {VERSION} “{CODENAME}” — {TAGLINE}. A real Arch Linux installation to your disk.",
        )
        self.disks: list[DiskInfo] = []
        self.install_targets: list[InstallTarget] = []
        self.process: QProcess | None = None
        self.success = False
        self.running = False
        self._buffer = ""
        self._secrets_path = ""
        self._build_disk_page()
        self._build_account_page()
        self._build_system_page()
        self._build_install_page()
        self._refresh_disks()

    # ================================================================ page 0
    def _build_disk_page(self):
        t = load_tokens()
        lay = QVBoxLayout()
        lay.setSpacing(14)

        hero = Card(hi=True, margins=(22, 18, 22, 18), spacing=8)
        row = QHBoxLayout()
        row.setSpacing(16)
        mark = QLabel()
        mark.setFixedSize(64, 64)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        em = asset("coresec-install.png") or asset("coresec-emblem-color.png")
        if em:
            mark.setPixmap(QPixmap(str(em)).scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(make_label("STEP 1 OF 4  ·  INSTALL TARGET", "Kicker", 5, 600, "JetBrains Mono", 2.0, color=t["accent_hi"]))
        col.addWidget(make_label("Where should CoreSec Linux live?", "H1", 14, 600, "Space Grotesk", -0.3))
        col.addWidget(make_label(
            "Choose either a separate disk (all its contents will be erased) or unallocated space on a GPT disk with an existing EFI system partition. "
            "Free-space installs create only a new Linux root partition, reuse the existing EFI partition without formatting it, and leave all existing partitions untouched. Boot this installer in UEFI mode to use unallocated-space installs. USB drives are also listed.", "Body", 8, wrap=True))
        row.addLayout(col, 1)
        hero.v.addLayout(row)
        lay.addWidget(hero)

        target = Card(margins=(20, 18, 20, 18), spacing=10)
        _card_title(target, "Select a disk or unallocated space", "Both whole disks and safe free-space regions are listed when available. Choose carefully.")
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(make_label("Target disk", "Muted", 7), 0, Qt.AlignmentFlag.AlignVCenter)
        self.disk_combo = QComboBox()
        self.disk_combo.setMinimumWidth(460)
        self.disk_combo.currentIndexChanged.connect(self._disk_changed)
        top.addWidget(self.disk_combo, 1)
        b_refresh = make_button("Refresh")
        b_refresh.clicked.connect(self._refresh_disks)
        top.addWidget(b_refresh)
        b_usb = make_button("USB only")
        b_usb.clicked.connect(self._usb_only)
        top.addWidget(b_usb)
        target.v.addLayout(top)

        self.disk_info = KVGrid(key_width=140)
        for k in ("Device", "Capacity", "Model", "Transport", "Current contents"):
            self.disk_info.add(k, "—", mono=k in ("Device", "Capacity"))
        target.v.addWidget(self.disk_info)

        self.confirm_switch = ToggleSwitch(False)
        self.confirm_switch.toggled.connect(self._update_confirm_state)
        crow = QHBoxLayout()
        crow.setSpacing(12)
        crow.addWidget(self.confirm_switch, 0, Qt.AlignmentFlag.AlignTop)
        ccol = QVBoxLayout()
        ccol.setSpacing(2)
        self.confirm_text = make_label("Confirm the selected install target.", "Danger", 8, 600)
        ccol.addWidget(self.confirm_text)
        self.disk_warning = make_label("Nothing is written until you press Install on the final page.", "Muted", 6, wrap=True)
        ccol.addWidget(self.disk_warning)
        crow.addLayout(ccol, 1)
        target.v.addLayout(crow)
        lay.addWidget(target)

        nav = QHBoxLayout()
        nav.addStretch(1)
        self.disk_next = make_button("Continue to account  →", "primary")
        self.disk_next.clicked.connect(lambda: self._go(1))
        self.disk_next.setEnabled(False)
        nav.addWidget(self.disk_next)
        lay.addLayout(nav)
        lay.addStretch(1)
        self.add_page("1 · Disk", self.scroll_page(lay))

    def _refresh_disks(self):
        self.disks = list_disks()
        self.install_targets = []
        for disk in self.disks:
            self.install_targets.append(InstallTarget(disk, "whole-disk", disk.size))
            self.install_targets.extend(free_space_targets(disk))
        self.disk_combo.blockSignals(True)
        self.disk_combo.clear()
        for target in self.install_targets:
            self.disk_combo.addItem(target.label, target)
        self.disk_combo.blockSignals(False)
        self.confirm_switch.setChecked(False)
        self._disk_changed()
        if not self.install_targets:
            self.disk_info.set("Device", "No installable targets detected")
            self.disk_info.set("Capacity", "?")
            self.disk_info.set("Model", "Attach a disk with at least 8 GiB, or boot in UEFI mode with an existing EFI partition and 20 GiB of unallocated GPT space.")
            self.disk_info.set("Transport", "?")
            self.disk_info.set("Current contents", "?")

    def _usb_only(self):
        """Show only whole removable disks; free-space targets stay in the full list."""
        self.disk_combo.blockSignals(True)
        self.disk_combo.clear()
        for target in self.install_targets:
            if target.mode == "whole-disk" and str(target.disk.rm) in ("1", "true", "True"):
                self.disk_combo.addItem(target.label, target)
        self.disk_combo.blockSignals(False)
        self.confirm_switch.setChecked(False)
        self._disk_changed()

    def _selected_target(self) -> InstallTarget | None:
        target = self.disk_combo.currentData()
        return target if isinstance(target, InstallTarget) else None

    def _selected_disk(self) -> DiskInfo | None:
        target = self._selected_target()
        return target.disk if target else None

    def _disk_changed(self):
        target = self._selected_target()
        if target is None:
            self.confirm_text.setText("Confirm the selected install target.")
            self.disk_warning.setText("No target is selected. Nothing will be written.")
            self._update_confirm_state()
            return
        disk = target.disk
        self.disk_info.set("Device", disk.path)
        self.disk_info.set("Capacity", fmt_size(target.size))
        self.disk_info.set("Model", disk.model.strip() or "Unknown / virtual disk")
        self.disk_info.set("Transport", disk.tran or ("removable" if str(disk.rm) in ("1", "true") else "unknown"))
        rc, parts = run_capture(["lsblk", "-nr", "-o", "NAME,FSTYPE,SIZE", disk.path])
        part_lines = [line.strip() for line in parts.splitlines()[1:] if line.strip()]
        if target.mode == "free-space":
            self.disk_info.set("Current contents", "; ".join(part_lines) + "  ?  existing partitions preserved")
            self.confirm_text.setText(f"Install only in unallocated space on {disk.path}; preserve existing partitions.")
            self.disk_warning.setText(f"Creates one new ext4 root partition in the selected free range. Reuses {target.efi_partition} without formatting it. Windows and other data partitions are not changed.")
            self.install_btn.setText("Install in free space")
        else:
            contents = "; ".join(part_lines) if part_lines else "No partitions (empty disk)"
            self.disk_info.set("Current contents", contents + "  ?  ENTIRE DISK WILL BE ERASED")
            self.confirm_text.setText(f"I understand that every partition on {disk.path} will be erased.")
            self.disk_warning.setText("All existing operating systems, files and data on this disk will be permanently destroyed. Back up anything important first.")
            self.install_btn.setText("Erase disk and install CoreSec Linux")
        self._update_confirm_state()

    def _update_confirm_state(self, *_):
        target = self._selected_target()
        minimum = 20 * 1024**3 if target and target.mode == "free-space" else 8 * 1024**3
        ok = bool(target and target.size >= minimum) and self.confirm_switch.isChecked() and not self.running
        self.disk_next.setEnabled(ok)

    # ================================================================ page 1
    def _build_account_page(self):
        t = load_tokens()
        lay = QVBoxLayout()
        lay.setSpacing(14)
        intro = Card(hi=True, margins=(22, 18, 22, 18), spacing=6)
        intro.v.addWidget(make_label("STEP 2 OF 4  ·  ACCOUNT", "Kicker", 5, 600, "JetBrains Mono", 2.0, color=t["accent_hi"]))
        intro.v.addWidget(make_label("Create your account", "H1", 14, 600, "Space Grotesk", -0.3))
        intro.v.addWidget(make_label("This user is an administrator in the wheel group. Your password is required for sudo and administrative actions on the installed system.", "Body", 8, wrap=True))
        lay.addWidget(intro)

        form = Card(margins=(20, 18, 20, 18), spacing=10)
        _card_title(form, "Computer & user", "The account is created inside the installed system with zsh, the CoreSec shell and CoreSec Navy/Pistachio theme.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)

        def add_field(row: int, label: str, widget: QWidget, hint: str = ""):
            grid.addWidget(make_label(label, "Muted", 7), row, 0, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(widget, row, 1)
            if hint:
                grid.addWidget(make_label(hint, "Dim", 6, wrap=True), row, 2)

        self.hostname_edit = QLineEdit("coresec")
        self.hostname_edit.setPlaceholderText("coresec")
        add_field(0, "Computer name", self.hostname_edit, "Letters, digits and hyphens; used on the network.")
        self.user_edit = QLineEdit("coresec")
        self.user_edit.setPlaceholderText("username")
        add_field(1, "Username", self.user_edit, "Lowercase letters, digits, underscore or hyphen.")
        self.pw_edit = QLineEdit()
        self.pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw_edit.setPlaceholderText("At least 8 characters")
        add_field(2, "User password", self.pw_edit, "Used for login, lock screen and sudo.")
        self.pw2_edit = QLineEdit()
        self.pw2_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw2_edit.setPlaceholderText("Repeat the password")
        add_field(3, "Confirm password", self.pw2_edit)
        self.root_pw_edit = QLineEdit()
        self.root_pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.root_pw_edit.setPlaceholderText("At least 8 characters")
        add_field(4, "Root password", self.root_pw_edit, "Emergency administration account; separate from daily use.")
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        form.v.addLayout(grid)

        self.show_pw = QCheckBox("Show passwords while typing")
        self.show_pw.toggled.connect(self._toggle_pw_visibility)
        form.v.addWidget(self.show_pw)
        self.account_error = make_label("", "Danger", 7, wrap=True)
        form.v.addWidget(self.account_error)
        lay.addWidget(form)

        nav = QHBoxLayout()
        b_back = make_button("←  Back")
        b_back.clicked.connect(lambda: self._go(0))
        nav.addWidget(b_back)
        nav.addStretch(1)
        b_next = make_button("Continue to system  →", "primary")
        b_next.clicked.connect(self._account_next)
        nav.addWidget(b_next)
        lay.addLayout(nav)
        lay.addStretch(1)

        # Keep references for validation disable
        self.account_next = b_next
        self.account_back = b_back
        self.add_page("2 · Account", self.scroll_page(lay))

    def _toggle_pw_visibility(self, show: bool):
        mode = QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password
        for w in (self.pw_edit, self.pw2_edit, self.root_pw_edit):
            w.setEchoMode(mode)

    def _valid_account(self) -> str | None:
        host = self.hostname_edit.text().strip()
        user = self.user_edit.text().strip()
        if not re.match(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$", host):
            return "Computer name must start and end with a letter or digit and contain only letters, digits and hyphens (max 63 characters)."
        if not re.match(r"^[a-z_][a-z0-9_-]{0,31}$", user) or user == "root":
            return "Username must start with a lowercase letter or underscore, use lowercase letters/digits/_/-, max 32 characters, and not be root."
        if len(self.pw_edit.text()) < 8:
            return "User password must be at least 8 characters."
        if self.pw_edit.text() != self.pw2_edit.text():
            return "User passwords do not match."
        if len(self.root_pw_edit.text()) < 8:
            return "Root password must be at least 8 characters."
        return None

    def _account_next(self):
        err = self._valid_account()
        self.account_error.setText(err or "")
        if err:
            return
        self._go(2)

    # ================================================================ page 2
    def _build_system_page(self):
        t = load_tokens()
        lay = QVBoxLayout()
        lay.setSpacing(14)
        intro = Card(hi=True, margins=(22, 18, 22, 18), spacing=6)
        intro.v.addWidget(make_label("STEP 3 OF 4  ·  SYSTEM", "Kicker", 5, 600, "JetBrains Mono", 2.0, color=t["accent_hi"]))
        intro.v.addWidget(make_label("Regional & input settings", "H1", 14, 600, "Space Grotesk", -0.3))
        intro.v.addWidget(make_label("Choose the system timezone, language locale and keyboard layout. Locale data is generated in the target system so applications and terminals use proper UTF-8.", "Body", 8, wrap=True))
        lay.addWidget(intro)

        card = Card(margins=(20, 18, 20, 18), spacing=10)
        _card_title(card, "Locale, timezone and keyboard")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)

        self.tz_combo = QComboBox()
        self.tz_combo.setEditable(True)
        self.tz_combo.addItems(TIMEZONES)
        cur_tz = current_timezone()
        idx = self.tz_combo.findText(cur_tz)
        if idx >= 0:
            self.tz_combo.setCurrentIndex(idx)
        else:
            self.tz_combo.setEditText(cur_tz if cur_tz else "UTC")
        self.locale_combo = QComboBox()
        self.locale_combo.addItems(LOCALES)
        self.locale_combo.setCurrentText("en_US.UTF-8")
        self.keymap_combo = QComboBox()
        self.keymap_combo.setEditable(True)
        self.keymap_combo.addItems(KEYMAPS)
        self.keymap_combo.setCurrentText("us")

        grid.addWidget(make_label("Timezone", "Muted", 7), 0, 0)
        grid.addWidget(self.tz_combo, 0, 1)
        grid.addWidget(make_label("IANA zone, e.g. Europe/Berlin.", "Dim", 6), 0, 2)
        grid.addWidget(make_label("Locale", "Muted", 7), 1, 0)
        grid.addWidget(self.locale_combo, 1, 1)
        grid.addWidget(make_label("UTF-8 locale generated into the installed system.", "Dim", 6), 1, 2)
        grid.addWidget(make_label("Keyboard layout", "Muted", 7), 2, 0)
        grid.addWidget(self.keymap_combo, 2, 1)
        grid.addWidget(make_label("XKB / console keymap code, e.g. us, de, gb, fr.", "Dim", 6), 2, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        card.v.addLayout(grid)
        self.system_error = make_label("", "Danger", 7, wrap=True)
        card.v.addWidget(self.system_error)
        note = make_label(
            "The CoreSec installer keeps the Arch package manager configured with the official repositories and installs real NetworkManager, "
            "PipeWire, BlueZ, UPower, SDDM and KDE Plasma services. No network connection is required during installation.", "Muted", 6, wrap=True)
        card.v.addWidget(note)
        lay.addWidget(card)

        nav = QHBoxLayout()
        b_back = make_button("←  Back")
        b_back.clicked.connect(lambda: self._go(1))
        nav.addWidget(b_back)
        nav.addStretch(1)
        b_next = make_button("Continue to review  →", "primary")
        b_next.clicked.connect(self._system_next)
        nav.addWidget(b_next)
        lay.addLayout(nav)
        lay.addStretch(1)
        self.add_page("3 · System", self.scroll_page(lay))

    def _valid_system(self) -> str | None:
        tz = self.tz_combo.currentText().strip()
        loc = self.locale_combo.currentText().strip()
        key = self.keymap_combo.currentText().strip()
        if not re.match(r"^[A-Za-z0-9_+./-]+$", tz) or not (Path("/usr/share/zoneinfo") / tz).is_file():
            return f"Unknown timezone: {tz or '(empty)'}"
        if not re.match(r"^[a-z]{2,3}(_[A-Z]{2})?\.[A-Za-z0-9-]+$", loc):
            return f"Invalid locale: {loc or '(empty)'}"
        if not re.match(r"^[A-Za-z0-9_.-]+$", key):
            return f"Invalid keyboard layout: {key or '(empty)'}"
        return None

    def _system_next(self):
        err = self._valid_system()
        self.system_error.setText(err or "")
        if err:
            return
        self._update_summary()
        self._go(3)

    # ================================================================ page 3
    def _build_install_page(self):
        t = load_tokens()
        lay = QVBoxLayout()
        lay.setSpacing(14)
        intro = Card(hi=True, margins=(22, 18, 22, 18), spacing=6)
        intro.v.addWidget(make_label("STEP 4 OF 4  ·  REVIEW & INSTALL", "Kicker", 5, 600, "JetBrains Mono", 2.0, color=t["accent_hi"]))
        intro.v.addWidget(make_label("Ready to install CoreSec Linux", "H1", 14, 600, "Space Grotesk", -0.3))
        intro.v.addWidget(make_label("Review the target and layout carefully. The final confirmation describes exactly which partitions will be changed.", "Body", 8, wrap=True))
        lay.addWidget(intro)

        summary = Card(margins=(20, 18, 20, 18), spacing=10)
        _card_title(summary, "Installation summary")
        self.summary = KVGrid(key_width=150)
        for k in ("Install target", "Layout", "Computer name", "User", "Root account", "Timezone", "Locale", "Keyboard", "Bootloader", "Services"):
            self.summary.add(k, "—", mono=k in ("Target disk", "Layout"))
        summary.v.addWidget(self.summary)

        warn = QFrame()
        warn.setObjectName("Card")
        wl = QHBoxLayout(warn)
        wl.setContentsMargins(16, 12, 16, 12)
        wl.addWidget(make_label(
            "Whole-disk mode erases the selected disk. Free-space mode creates a root partition only in the selected unallocated range and does not format the existing EFI or Windows partitions.", "Danger", 7, wrap=True), 1)
        summary.v.addWidget(warn)
        lay.addWidget(summary)

        bar_row = QHBoxLayout()
        bar_row.setSpacing(10)
        self.back_install = make_button("←  Back")
        self.back_install.clicked.connect(lambda: self._go(2))
        bar_row.addWidget(self.back_install)
        bar_row.addStretch(1)
        self.install_btn = make_button("Install CoreSec Linux", "green")
        self.install_btn.clicked.connect(self._start_install)
        bar_row.addWidget(self.install_btn)
        summary.v.addLayout(bar_row)

        prog = Card(margins=(20, 16, 20, 18), spacing=10)
        _card_title(prog, "Progress")
        prow = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 7)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        prow.addWidget(self.progress, 1)
        self.progress_label = make_label("Idle — nothing has been written yet.", "Muted", 7)
        prow.addWidget(self.progress_label)
        prog.v.addLayout(prow)
        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(210)
        self.log.setPlaceholderText("Installer output will appear here when installation starts.")
        prog.v.addWidget(self.log)
        self.post_row = QHBoxLayout()
        self.post_row.addStretch(1)
        self.reboot_btn = make_button("Reboot now", "primary")
        self.reboot_btn.clicked.connect(self._reboot)
        self.close_btn = make_button("Close installer")
        self.close_btn.clicked.connect(self.close)
        self.reboot_btn.hide()
        self.close_btn.hide()
        self.post_row.addWidget(self.reboot_btn)
        self.post_row.addWidget(self.close_btn)
        prog.v.addLayout(self.post_row)
        lay.addWidget(prog)
        lay.addStretch(1)
        self.add_page("4 · Install", self.scroll_page(lay))

    def _update_summary(self):
        target = self._selected_target()
        disk = target.disk if target else None
        if target and target.mode == "free-space":
            self.summary.set("Install target", f"{disk.path} · free space {fmt_size(target.size)}")
            self.summary.set("Layout", f"New ext4 root in sectors {target.start_sector}–{target.end_sector}; reuse {target.efi_partition} without formatting")
            self.summary.set("Bootloader", "UEFI GRUB · existing Windows EFI files preserved")
        else:
            self.summary.set("Install target", f"{disk.path if disk else '—'} · entire disk erased" if disk else "—")
            self.summary.set("Layout", "GPT · 1 MiB BIOS boot · 512 MiB FAT32 ESP · ext4 root (rest of disk)")
            self.summary.set("Bootloader", "GRUB for UEFI (CoreSec + removable fallback) and BIOS")
        self.summary.set("Computer name", self.hostname_edit.text().strip())
        self.summary.set("User", f"{self.user_edit.text().strip()}  ·  zsh  ·  wheel administrator")
        self.summary.set("Root account", "Separate root password set")
        self.summary.set("Timezone", self.tz_combo.currentText().strip())
        self.summary.set("Locale", self.locale_combo.currentText().strip())
        self.summary.set("Keyboard", self.keymap_combo.currentText().strip())
        self.summary.set("Services", "SDDM (CoreSec theme) · NetworkManager · Bluetooth · fstrim · KDE Plasma 6")

    def _go(self, index: int):
        if self.running:
            return
        if index == 3:
            err = self._valid_account() or self._valid_system()
            if err:
                QMessageBox.warning(self, "CoreSec Installer", err)
                return
            self._update_summary()
        self.switch_page(index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)

    # ================================================================ install
    def _append_log(self, text: str):
        self.log.appendPlainText(text)

    def _start_install(self):
        if self.running:
            return
        err = self._valid_account() or self._valid_system()
        if err:
            QMessageBox.warning(self, "CoreSec Installer", err)
            return
        target = self._selected_target()
        if target is None or not self.confirm_switch.isChecked():
            QMessageBox.warning(self, "CoreSec Installer", "Select an install target and confirm its partitioning plan.")
            return
        d = target.disk
        if not which("coresec-install-core") and not Path(BACKEND).exists():
            QMessageBox.critical(self, "CoreSec Installer", f"Installer backend not found at {BACKEND}.\nThis installer is only available on the CoreSec live medium.")
            return
        if target.mode == "free-space":
            confirm_title = "Confirm free-space install"
            confirm_text = (f"Create a Linux root partition only in the selected unallocated space on {d.path}?\n\n"
                            f"The existing EFI partition {target.efi_partition} will be reused without formatting. "
                            "Existing Windows and data partitions will not be erased.")
        else:
            confirm_title = "Confirm whole-disk erase"
            confirm_text = (f"Permanently erase ALL data on {d.path} and install CoreSec Linux?\n\n"
                            "This action cannot be undone. Every partition on this disk will be recreated.")
        r = QMessageBox.warning(
            self, confirm_title, confirm_text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if r != QMessageBox.StandardButton.Yes:
            return

        # Secrets are passed through a user-only temporary file; the backend reads and deletes it.
        fd, path = tempfile.mkstemp(prefix="coresec-install-", suffix=".secrets")
        try:
            os.chmod(path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(f"USER_PASSWORD={self.pw_edit.text()}\n")
                f.write(f"ROOT_PASSWORD={self.root_pw_edit.text()}\n")
        except Exception as e:
            QMessageBox.critical(self, "CoreSec Installer", f"Could not prepare installer credentials: {e}")
            return
        self._secrets_path = path

        backend_args = [
            "--disk", d.path,
            "--mode", target.mode,
            "--hostname", self.hostname_edit.text().strip(),
            "--username", self.user_edit.text().strip(),
            "--timezone", self.tz_combo.currentText().strip(),
            "--locale", self.locale_combo.currentText().strip(),
            "--keymap", self.keymap_combo.currentText().strip(),
            "--secrets-file", path,
            "--automatic",
        ]
        if target.mode == "free-space":
            backend_args.extend([
                "--free-start-sector", str(target.start_sector),
                "--free-end-sector", str(target.end_sector),
                "--efi-partition", target.efi_partition,
            ])
        program = BACKEND if Path(BACKEND).exists() else "coresec-install-core"
        args = list(backend_args)
        if os.geteuid() != 0:
            program_new = "sudo"
            args = ["-n", program] + backend_args
            program = program_new

        self.running = True
        self.success = False
        self._buffer = ""
        self.log.clear()
        self.progress.setValue(0)
        self.progress_label.setText("Starting installer…")
        self.install_btn.setEnabled(False)
        self.back_install.setEnabled(False)
        self.reboot_btn.hide()
        self.close_btn.hide()
        for b in self.nav_buttons:
            b.setEnabled(False)
        self._append_log(f"$ {program} {' '.join(a if a != path else '<secrets-file>' for a in args)}")

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("CORESEC_INSTALL_LOG", "/tmp/coresec-install.log")
        proc.setProcessEnvironment(env)
        proc.readyReadStandardOutput.connect(self._on_output)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_proc_error)
        self.process = proc
        proc.start(program, args)

    def _on_proc_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and self.running:
            self._append_log("Failed to start installer backend (sudo or backend missing).")
            self._finish(False, "Installer backend could not be started.")

    def _on_output(self):
        if not self.process:
            return
        data = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._buffer += data
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            self._handle_line(line.rstrip("\r"))

    def _handle_line(self, line: str):
        if line.startswith("::step::"):
            step = line[len("::step::"):].strip()
            if step in STEPS:
                val, label = STEPS[step]
                self.progress.setValue(val)
                self.progress_label.setText(label)
            self._append_log(line)
        elif line.startswith("::error::"):
            self.progress_label.setText(line[len("::error::"):].strip()[:120])
            self._append_log(line[len("::error::"):].strip())
        elif line.startswith("::warn::") or line.startswith("::info::"):
            self._append_log(line.split("::", 2)[2])
        elif line.strip():
            self._append_log(line)

    def _on_finished(self, exit_code: int, exit_status: QProcess.ExitStatus):
        if self.process:
            rest = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
            if rest:
                self._buffer += rest
            while "\n" in self._buffer:
                line, self._buffer = self._buffer.split("\n", 1)
                self._handle_line(line.rstrip("\r"))
            if self._buffer.strip():
                self._handle_line(self._buffer.strip())
                self._buffer = ""
        ok = exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0
        self._finish(ok, "CoreSec Linux installed successfully." if ok else f"Installation failed (exit code {exit_code}). Nothing else was changed on the target; review the log above.")

    def _cleanup_secrets(self):
        if self._secrets_path:
            try:
                os.unlink(self._secrets_path)
            except FileNotFoundError:
                pass
            except Exception:
                pass
            self._secrets_path = ""

    def _finish(self, ok: bool, message: str):
        self.running = False
        self.success = ok
        self._cleanup_secrets()
        self.process = None
        self.progress_label.setText(message)
        if ok:
            self.progress.setValue(7)
            self._append_log("")
            self._append_log("✓ CoreSec Linux installed successfully on " + (self._selected_disk().path if self._selected_disk() else "the target disk"))
            self._append_log("Remove the installation medium, then reboot into your new CoreSec Linux desktop.")
            self.reboot_btn.show()
            self.close_btn.show()
            self.back_install.setEnabled(False)
            self.install_btn.setText("Installed")
        else:
            self.back_install.setEnabled(True)
            self.install_btn.setEnabled(True)
            for b in self.nav_buttons:
                b.setEnabled(True)
            self.progress_label.setText(message[:150])
            QMessageBox.critical(self, "CoreSec Installer", message + "\n\nThe full log is available below and at /tmp/coresec-install.log.")

    def _reboot(self):
        if self.running:
            return
        if os.geteuid() == 0:
            launch_detached(["systemctl", "reboot"])
        else:
            if not launch_detached(["sudo", "-n", "systemctl", "reboot"]):
                launch_detached(["qdbus6", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown.reboot"])

    def closeEvent(self, e):
        if self.running:
            QMessageBox.warning(self, "CoreSec Installer", "Installation is in progress. Wait for it to finish before closing the installer.")
            e.ignore()
            return
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.Installer")
    apply_style(app, "CoreSec Installer")
    w = InstallerWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
