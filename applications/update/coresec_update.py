#!/usr/bin/env python3
"""CoreSec Update Manager — real pacman update listing with privileged refresh and upgrade."""
from __future__ import annotations

import os
import shlex
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QProcess, Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QLineEdit, QHBoxLayout, QHeaderView,
    QMessageBox, QPlainTextEdit, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    Card, CoreSecWindow, StatCard, apply_style, is_live, launch_detached, load_tokens, make_button,
    make_label, run_cmd, which,
)


@dataclass
class Update:
    name: str
    installed: str
    available: str


def parse_updates(text: str) -> list[Update]:
    updates = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] == "->":
            updates.append(Update(parts[0], parts[1], parts[3]))
    return updates


def last_db_sync() -> str:
    times = []
    try:
        for p in Path("/var/lib/pacman/sync").glob("*.db"):
            times.append(p.stat().st_mtime)
    except Exception:
        pass
    if not times:
        return "never"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(max(times)))


def last_upgrade() -> str:
    try:
        lines = Path("/var/log/pacman.log").read_text(encoding="utf-8", errors="replace").splitlines()
        for line in reversed(lines):
            if "starting full system upgrade" in line:
                return line[1:17]
    except Exception:
        pass
    return "not recorded"


def sudo_prefix() -> list[str]:
    rc, _, _ = run_cmd(["sudo", "-n", "true"], timeout=3)
    if rc == 0:
        return ["sudo", "-n"]
    if which("pkexec"):
        return ["pkexec"]
    return ["sudo"]


class UpdateWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Update Manager",
            "CORESEC UPDATES",
            "Update Manager",
            "Real pacman updates from the configured Arch Linux repositories. Nothing is simulated; your package database is the source of truth.",
        )
        self.process: QProcess | None = None
        self.process_kind = ""
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_status)
        self.timer.start(15000)
        self.refresh_updates()

    def _build_ui(self):
        root = QVBoxLayout()
        root.setSpacing(14)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.c_count = StatCard("Updates available", "—", "from pacman -Qu", accent=True)
        self.c_sync = StatCard("Sync databases", "—", "last refreshed")
        self.c_upgrade = StatCard("Last upgrade", "—", "from pacman.log")
        self.c_mode = StatCard("Mode", "Live medium" if is_live() else "Installed", "Configured repositories")
        for c in (self.c_count, self.c_sync, self.c_upgrade, self.c_mode):
            cards.addWidget(c, 1)
        root.addLayout(cards)

        if is_live():
            live_note = Card(margins=(18, 12, 18, 12), spacing=4, hi=True)
            live_note.v.addWidget(make_label(
                "LIVE MEDIUM  ·  Changes made here apply only to the running live system and disappear on reboot. "
                "To keep updates permanently, install CoreSec Linux to a disk first.", "CardSub", wrap=True))
            root.addWidget(live_note)

        toolbar = Card(margins=(16, 12, 16, 12), spacing=8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter updates by package name…")
        self.search.textChanged.connect(self._apply_filter)
        row.addWidget(self.search, 1)
        self.btn_refresh = make_button("Check + upgrade", "secondary")
        self.btn_refresh.setToolTip("Run a complete pacman -Syu system upgrade; avoids an unsafe sync-only partial-upgrade state")
        self.btn_refresh.clicked.connect(self.refresh_databases)
        row.addWidget(self.btn_refresh)
        self.btn_upgrade = make_button("Upgrade now", "primary")
        self.btn_upgrade.setToolTip("Run a full system upgrade: pacman -Syu --noconfirm")
        self.btn_upgrade.clicked.connect(self.upgrade_system)
        row.addWidget(self.btn_upgrade)
        self.btn_term = make_button("Open in terminal", "green")
        self.btn_term.setToolTip("Open Konsole with an interactive sudo pacman -Syu so you can review every prompt")
        self.btn_term.clicked.connect(self.open_terminal_upgrade)
        row.addWidget(self.btn_term)
        toolbar.v.addLayout(row)
        root.addWidget(toolbar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Package", "Installed", "Available"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(250)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.doubleClicked.connect(self._copy_selected)
        root.addWidget(self.table, 2)

        log_card = Card(margins=(16, 12, 16, 12), spacing=6)
        self.log_title = make_label("Activity log", "CardTitle")
        log_card.set_header("Activity log", "Output from pacman commands is shown here verbatim")
        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        self.log.setMinimumHeight(140)
        self.log.setPlaceholderText("No command has been run in this window yet. Click “Refresh databases” or “Upgrade now”.")
        log_card.v.addWidget(self.log)
        root.addWidget(log_card, 1)
        root.addWidget(make_label("Tip: double-click an update to copy its package name. Official Arch repositories only — CoreSec Linux adds no third-party binary repositories.", "Dim", 6, wrap=True))
        self.page = self.scroll_page(root)
        self.add_page("Updates", self.page, "⇪")

    def refresh_status(self):
        self.c_sync.set(last_db_sync(), "local database timestamp")
        self.c_upgrade.set(last_upgrade(), "from pacman.log")
        self.c_mode.set("Live medium" if is_live() else "Installed", "Configured repositories")

    def refresh_updates(self):
        rc, out, err = run_cmd(["pacman", "-Qu"], timeout=25)
        updates: list[Update] = []
        if rc == 0:
            updates = parse_updates(out)
        elif rc == 1 and not out.strip():
            # pacman -Qu exits 1 when there is nothing to upgrade
            updates = []
        else:
            self.log.appendPlainText(f"$ pacman -Qu\n{err or out or 'pacman returned exit code ' + str(rc)}")
        self.updates = updates
        self._fill_table(updates)
        self.c_count.set(str(len(updates)), "upgrades available" if updates else "matches sync databases")
        self.refresh_status()
        self.btn_upgrade.setEnabled(bool(updates) and self.process is None)

    def _fill_table(self, updates: list[Update]):
        filt = getattr(self, "search", None).text().strip().lower() if getattr(self, "search", None) else ""
        rows = [u for u in updates if not filt or filt in u.name.lower()]
        self.table.setRowCount(len(rows))
        for r, u in enumerate(rows):
            for c, v in enumerate((u.name, u.installed, u.available)):
                item = QTableWidgetItem(v)
                if c == 0:
                    item.setFont(QFont("JetBrains Mono", 10))
                self.table.setItem(r, c, item)
        if not rows:
            self.table.setRowCount(1)
            self.table.setSpan(0, 0, 1, 3)
            txt = "No updates match the filter." if updates else "System is up to date with the current sync databases."
            item = QTableWidgetItem(txt)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(0, 0, item)
            self.table.setRowHidden(0, False)
        else:
            self.table.clearSpans()

    def _apply_filter(self, _text: str):
        if hasattr(self, "updates"):
            self._fill_table(self.updates)

    def _copy_selected(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0)
        if item:
            QApplication.clipboard().setText(item.text())

    def _append_log(self, text: str):
        self.log.appendPlainText(text.rstrip("\n"))
        sb = self.log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _set_busy(self, busy: bool, kind: str = ""):
        self.process_kind = kind if busy else ""
        for b in (self.btn_refresh, self.btn_upgrade, self.btn_term, self.search):
            b.setEnabled(not busy)
        if not busy and hasattr(self, "updates"):
            self.btn_upgrade.setEnabled(bool(self.updates))
        if busy:
            self.btn_refresh.setText("Working…" if kind == "upgrade" else "Check + upgrade")
            self.btn_upgrade.setText("Upgrading…" if kind == "upgrade" else "Upgrade now")
        else:
            self.btn_refresh.setText("Check + upgrade")
            self.btn_upgrade.setText("Upgrade now")

    def _run_privileged(self, args: list[str], kind: str):
        if self.process is not None:
            QMessageBox.information(self, "Update Manager", "A package operation is already running. Please wait for it to finish.")
            return
        if which("pacman") is None:
            QMessageBox.warning(self, "Update Manager", "pacman was not found on this system.")
            return
        cmd = sudo_prefix() + args
        self._append_log("$ " + " ".join(shlex.quote(a) for a in cmd))
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(self._read_output)
        p.finished.connect(self._process_finished)
        p.errorOccurred.connect(self._process_error)
        self.process = p
        self._set_busy(True, kind)
        p.start(cmd[0], cmd[1:])

    def _read_output(self):
        if self.process is None:
            return
        data = self.process.readAllStandardOutput()
        text = bytes(data).decode("utf-8", "replace")
        if text:
            self._append_log(text)

    def _process_finished(self, code: int, status):
        self._append_log(f"[process finished with exit code {code}]")
        kind = self.process_kind
        self.process = None
        self._set_busy(False)
        if kind == "upgrade" and code == 0:
            self.refresh_updates()
            self.c_upgrade.set(last_upgrade(), "from pacman.log")
            QMessageBox.information(self, "Update Manager", "The package upgrade completed successfully.")
        elif kind == "refresh":
            self.refresh_updates()
            if code != 0:
                QMessageBox.warning(self, "Update Manager", "Refreshing the package databases did not complete. See the activity log for details.")
        elif kind == "upgrade":
            self.refresh_updates()
            QMessageBox.warning(self, "Update Manager", "The upgrade did not complete successfully. Review the activity log before trying again.")

    def _process_error(self, error):
        if self.process is not None:
            self._append_log(f"[could not start command: {self.process.errorString()}]")

    def refresh_databases(self):
        if is_live():
            self._run_privileged(["pacman", "-Syu", "--noconfirm"], "upgrade")
        else:
            r = QMessageBox.question(
                self, "Check and upgrade",
                "Synchronize package databases and apply the complete system upgrade now?\n\nThis runs: pacman -Syu --noconfirm\nYou may be asked for administrator authentication.")
            if r == QMessageBox.StandardButton.Yes:
                self._run_privileged(["pacman", "-Syu", "--noconfirm"], "upgrade")

    def upgrade_system(self):
        n = len(getattr(self, "updates", []))
        if n == 0:
            return
        r = QMessageBox.question(
            self, "Upgrade system",
            f"Upgrade {n} package(s) now?\n\nThis runs: pacman -Syu --noconfirm\n\n"
            "A full system upgrade is recommended. If you prefer to review each prompt, cancel and choose “Open in terminal”.")
        if r == QMessageBox.StandardButton.Yes:
            self._run_privileged(["pacman", "-Syu", "--noconfirm"], "upgrade")

    def open_terminal_upgrade(self):
        cmd = ["konsole", "--profile", "CoreSec", "-e", "bash", "-lc", "sudo pacman -Syu; echo; read -n 1 -s -r -p 'Press any key to close…'"]
        if which("konsole"):
            if launch_detached(cmd):
                return
        self._run_privileged(["pacman", "-Syu"], "upgrade")

    def closeEvent(self, e):
        if self.process is not None:
            r = QMessageBox.question(self, "Update Manager", "A package operation is still running. Close the window anyway?\nThe pacman process will keep running in the background.")
            if r != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
        self.timer.stop()
        super().closeEvent(e)


def main() -> int:
    if "--list" in sys.argv:
        rc, out, err = run_cmd(["pacman", "-Qu"], timeout=25)
        updates = parse_updates(out)
        if not updates:
            print("System is up to date with the current sync databases." if rc in (0, 1) else f"Could not query pacman: {err}")
            return 0
        for u in updates:
            print(f"{u.name}  {u.installed} -> {u.available}")
        return 0
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.UpdateManager")
    apply_style(app, "CoreSec Update Manager")
    w = UpdateWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
