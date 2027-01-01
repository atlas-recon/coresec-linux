#!/usr/bin/env python3
"""CoreSec System Monitor — live CPU, memory, disk, network, hardware and process monitor."""
from __future__ import annotations

import os
import platform
import socket
import sys
import time
from pathlib import Path

import psutil
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    KVGrid, Card, CoreSecWindow, RingGauge, Sparkline, StatCard, apply_style, load_tokens,
    make_font, make_label, run_cmd, which,
)


def fmt_bytes(n: float) -> str:
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0 or unit == "TiB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n:.0f} B"
        n /= 1024.0
    return f"{n:.1f} TiB"


def fmt_uptime(seconds: float) -> str:
    s = int(seconds)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    if d:
        return f"{d}d {h}h {m}m"
    if h:
        return f"{h}h {m}m"
    return f"{m}m {s}s"


def fmt_freq(mhz: float | None) -> str:
    if not mhz:
        return "—"
    return f"{mhz / 1000:.2f} GHz" if mhz >= 1000 else f"{mhz:.0f} MHz"


class MiniBars(QWidget):
    """Horizontal meter for each CPU thread."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: list[float] = []
        self.setMinimumHeight(82)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, vals: list[float]):
        self.values = [max(0.0, min(100.0, float(v))) for v in vals]
        self.update()

    def paintEvent(self, event):
        t = load_tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        n = len(self.values)
        if n == 0:
            p.setPen(QColor(t["muted"]))
            p.setFont(make_font("JetBrains Mono", 6))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "WAITING FOR CPU SAMPLES…")
            p.end()
            return
        cols = min(n, 16)
        rows = (n + cols - 1) // cols
        gap_x, gap_y = 10, 9
        bw = max(4.0, (w - 12 - gap_x * (cols - 1)) / cols)
        bh = max(8.0, (h - 6 - gap_y * (rows - 1)) / rows)
        for i, v in enumerate(self.values):
            r, c = divmod(i, cols)
            x = 6 + c * (bw + gap_x)
            y = 3 + r * (bh + gap_y)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["surface3"]))
            p.drawRoundedRect(int(x), int(y), int(bw), int(bh), 4, 4)
            if v > 0.5:
                col = QColor(t["accent2"]) if v > 88 else QColor(t["accent"])
                p.setBrush(col)
                p.drawRoundedRect(int(x), int(y), max(3, int(bw * v / 100.0)), int(bh), 4, 4)
        p.end()


class MonitorWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "System Monitor",
            "CORESEC MONITOR",
            "System Monitor",
            "Live, real-time insight into CPU, memory, storage and processes. Every value is read from this system.",
        )
        self.first_tick = True
        self.psutil = psutil
        self._build_overview()
        self._build_processes()
        self._build_hardware()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    # ------------------------------------------------------------------ overview
    def _build_overview(self):
        page = QWidget()
        root = QVBoxLayout()
        root.setSpacing(14)

        self.card_cpu = StatCard("Processor", "—", "—")
        self.card_mem = StatCard("Memory", "—", "—")
        self.card_disk = StatCard("Disk /", "—", "—", accent=True)
        self.card_up = StatCard("Uptime", "—", "live session")
        cards = QHBoxLayout()
        cards.setSpacing(12)
        for c in (self.card_cpu, self.card_mem, self.card_disk, self.card_up):
            cards.addWidget(c, 1)
        root.addLayout(cards)

        row = QHBoxLayout()
        row.setSpacing(12)
        gauge_card = Card(margins=(18, 14, 18, 12), spacing=6)
        gauge_card.set_header("Live utilisation", "Sampled every second through the Linux kernel interfaces")
        gauges = QHBoxLayout()
        gauges.setSpacing(8)
        self.g_cpu = RingGauge("CPU", "load", "#8B5CF6")
        self.g_mem = RingGauge("Memory", "used", "#B9A7FF")
        self.g_swap = RingGauge("Swap", "used", "#39FF14")
        for g in (self.g_cpu, self.g_mem, self.g_swap):
            gauges.addWidget(g, 1)
        gauge_card.v.addLayout(gauges)
        row.addWidget(gauge_card, 3)

        trend = Card(margins=(18, 14, 18, 14), spacing=8)
        trend.set_header("Activity trend", "Last 70 samples")
        self.spark_cpu = Sparkline("#8B5CF6")
        self.spark_cpu.setMinimumHeight(74)
        self.spark_mem = Sparkline("#B9A7FF")
        self.spark_mem.setMinimumHeight(74)
        trend.v.addWidget(make_label("CPU %", "Kicker", 4, 600, "JetBrains Mono", 1.5))
        trend.v.addWidget(self.spark_cpu, 1)
        trend.v.addWidget(make_label("MEMORY %", "Kicker", 4, 600, "JetBrains Mono", 1.5))
        trend.v.addWidget(self.spark_mem, 1)
        row.addWidget(trend, 2)
        root.addLayout(row)

        threads = Card(margins=(18, 14, 18, 14), spacing=8)
        self.threads_title = make_label("CPU threads", "CardTitle")
        threads.set_header("Per-thread load", "Each bar represents one logical CPU")
        self.thread_bars = MiniBars()
        threads.v.addWidget(self.thread_bars)
        self.load_line = make_label("", "Muted", 7)
        threads.v.addWidget(self.load_line)
        root.addWidget(threads)
        root.addStretch(1)
        self.overview = self.scroll_page(root)
        self.add_page("Overview", self.overview, "◉")

    # ----------------------------------------------------------------- processes
    def _build_processes(self):
        page = QWidget()
        root = QVBoxLayout()
        root.setSpacing(12)
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.proc_summary = make_label("Reading process table…", "Muted", 8)
        bar.addWidget(self.proc_summary, 1)
        self.pause_btn = QPushButton("Pause sampling")
        self.pause_btn.setProperty("variant", "secondary")
        self.pause_btn.setCheckable(True)
        self.pause_btn.clicked.connect(self._toggle_pause)
        bar.addWidget(self.pause_btn)
        root.addLayout(bar)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["PID", "Process", "User", "CPU %", "MEM %", "RESIDENT", "STATE"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(False)
        self.table.setMinimumHeight(480)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        for c in (3, 4, 5, 6):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(0, 76)
        root.addWidget(self.table, 1)
        self.processes = self.scroll_page(root)
        self.add_page("Processes", self.processes, "▤")

    # ------------------------------------------------------------------ hardware
    def _build_hardware(self):
        page = QWidget()
        root = QVBoxLayout()
        root.setSpacing(12)

        left = Card(margins=(18, 16, 18, 16), spacing=8)
        left.set_header("Machine", "Firmware and platform identifiers")
        self.hw_machine = KVGrid()
        for key in ("Hostname", "Kernel", "Distribution", "Architecture", "Boot time", "Uptime"):
            self.hw_machine.add(key)
        left.v.addWidget(self.hw_machine)

        cpu = Card(margins=(18, 16, 18, 16), spacing=8)
        cpu.set_header("Processor", "Details from /proc/cpuinfo")
        self.hw_cpu = KVGrid()
        for key in ("Model", "Logical CPUs", "Physical cores", "Frequency", "Load average", "Temperature"):
            self.hw_cpu.add(key)
        cpu.v.addWidget(self.hw_cpu)

        mem = Card(margins=(18, 16, 18, 16), spacing=8)
        mem.set_header("Memory", "Physical memory and swap")
        self.hw_mem = KVGrid()
        for key in ("Total", "Available", "Used", "Cached", "Swap total", "Swap used"):
            self.hw_mem.add(key)
        mem.v.addWidget(self.hw_mem)

        right = Card(margins=(18, 16, 18, 16), spacing=8)
        right.set_header("Graphics & storage", "Adapters, partitions and usage")
        self.hw_gpu = make_label("Detecting graphics adapters…", "Mono", 7, wrap=True)
        right.v.addWidget(self.hw_gpu)
        self.hw_disks = KVGrid()
        for key in ("Mount /", "Partitions", "Battery", "Audio", "Bluetooth", "Network"):
            self.hw_disks.add(key)
        right.v.addWidget(self.hw_disks)
        right.v.addStretch(1)

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(left, 0, 0, 2, 1)
        grid.addWidget(cpu, 0, 1)
        grid.addWidget(mem, 1, 1)
        grid.addWidget(right, 0, 2, 2, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        root.addLayout(grid)
        root.addStretch(1)
        self.hardware = self.scroll_page(root)
        self.add_page("Hardware", self.hardware, "▣")
        self._hardware_filled = False
        self._fill_static_hardware()

    def _fill_static_hardware(self):
        try:
            os_release = {}
            for line in Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    os_release[k] = v.strip().strip('"')
        except Exception:
            os_release = {}
        boot = psutil.boot_time()
        self.hw_machine.set("Hostname", socket.gethostname())
        self.hw_machine.set("Kernel", platform.release())
        self.hw_machine.set("Distribution", os_release.get("PRETTY_NAME", "CoreSec Linux"))
        self.hw_machine.set("Architecture", platform.machine())
        self.hw_machine.set("Boot time", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(boot)))
        self.hw_machine.set("Uptime", fmt_uptime(time.time() - boot))

        model = platform.processor() or "Unknown"
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.lower().startswith("model name"):
                    model = line.split(":", 1)[1].strip()
                    break
        except Exception:
            pass
        self.hw_cpu.set("Model", model)
        self.hw_cpu.set("Logical CPUs", str(psutil.cpu_count(logical=True)))
        phys = psutil.cpu_count(logical=False)
        self.hw_cpu.set("Physical cores", str(phys or "—"))
        try:
            f = psutil.cpu_freq()
            self.hw_cpu.set("Frequency", fmt_freq(f.current if f else None))
        except Exception:
            self.hw_cpu.set("Frequency", "—")
        self.hw_cpu.set("Load average", "  ".join(f"{v:.2f}" for v in os.getloadavg()))

        try:
            st = psutil.sensors_temperatures()
        except Exception:
            st = {}
        temps = []
        for name, entries in (st or {}).items():
            for e in entries[:1]:
                temps.append(f"{name} {e.current:.0f}°C")
        self.hw_cpu.set("Temperature", " · ".join(temps[:3]) if temps else "No sensor exposed")

        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        self.hw_mem.set("Total", fmt_bytes(vm.total))
        self.hw_mem.set("Available", fmt_bytes(vm.available))
        self.hw_mem.set("Used", f"{fmt_bytes(vm.used)}  ({vm.percent:.1f}%)")
        self.hw_mem.set("Cached", fmt_bytes(getattr(vm, "cached", 0) + getattr(vm, "buffers", 0)))
        self.hw_mem.set("Swap total", fmt_bytes(sw.total) if sw.total else "No swap configured")
        self.hw_mem.set("Swap used", f"{fmt_bytes(sw.used)}  ({sw.percent:.1f}%)" if sw.total else "—")

        # GPU from lspci (if the package exists in the live medium).
        gpu_lines: list[str] = []
        if which("lspci"):
            rc, out, _ = run_cmd(["lspci"], timeout=5)
            if rc == 0:
                for line in out.splitlines():
                    low = line.lower()
                    if any(k in low for k in ("vga compatible", "3d controller", "display controller")):
                        gpu_lines.append(line.split(": ", 1)[-1].strip() if ": " in line else line.strip())
        self.hw_gpu.setText("\n".join(f"• {g}" for g in gpu_lines) if gpu_lines else "No PCI graphics adapter reported (virtual or unknown display).")

        try:
            du = psutil.disk_usage("/")
            self.hw_disks.set("Mount /", f"{fmt_bytes(du.used)} / {fmt_bytes(du.total)}  ({du.percent:.1f}%)")
        except Exception:
            self.hw_disks.set("Mount /", "—")
        parts = []
        try:
            for part in psutil.disk_partitions(all=False):
                if part.fstype:
                    parts.append(f"{part.device} → {part.mountpoint} ({part.fstype})")
        except Exception:
            pass
        self.hw_disks.set("Partitions", "\n".join(parts[:6]) if parts else "—")
        try:
            bat = psutil.sensors_battery()
            if bat is not None:
                plug = "plugged in" if bat.power_plugged else "on battery"
                self.hw_disks.set("Battery", f"{bat.percent:.0f}% · {plug}")
            else:
                self.hw_disks.set("Battery", "AC powered / no battery")
        except Exception:
            self.hw_disks.set("Battery", "—")
        self.hw_disks.set("Audio", "PipeWire + WirePlumber" if Path("/usr/bin/pipewire").exists() else "Not detected")
        self.hw_disks.set("Bluetooth", "BlueZ + Plasma Bluetooth" if Path("/usr/bin/bluetoothctl").exists() else "Not detected")

    # -------------------------------------------------------------------- timers
    def _toggle_pause(self, checked: bool):
        if checked:
            self.timer.stop()
            self.pause_btn.setText("Resume sampling")
        else:
            self.timer.start(1000)
            self.pause_btn.setText("Pause sampling")
            self.refresh()

    def refresh(self):
        try:
            cpu = psutil.cpu_percent(interval=None)
            per = psutil.cpu_percent(interval=None, percpu=True)
            vm = psutil.virtual_memory()
            sw = psutil.swap_memory()
            du = psutil.disk_usage("/")
        except Exception:
            return
        try:
            f = psutil.cpu_freq()
            freq = fmt_freq(f.current if f else None)
        except Exception:
            freq = "—"
        self.card_cpu.set(f"{cpu:.0f}%", f"{freq} · {psutil.cpu_count()} threads")
        self.card_mem.set(f"{vm.percent:.0f}%", f"{fmt_bytes(vm.used)} of {fmt_bytes(vm.total)}")
        self.card_disk.set(f"{du.percent:.0f}%", f"{fmt_bytes(du.free)} free of {fmt_bytes(du.total)}")
        self.card_up.set(fmt_uptime(time.time() - psutil.boot_time()), f"{psutil.pids().__len__()} processes")

        self.g_cpu.set_animated(cpu)
        self.g_mem.set_animated(vm.percent)
        self.g_swap.set_animated(sw.percent if sw.total else 0.0)
        self.spark_cpu.push(cpu)
        self.spark_mem.push(vm.percent)
        self.thread_bars.set_values(per)
        self.threads_title.setText(f"CPU threads · {len(per)} logical")
        load = os.getloadavg()
        self.load_line.setText(
            f"Load average  {load[0]:.2f}  {load[1]:.2f}  {load[2]:.2f}     ·     "
            f"Processes {len(psutil.pids())}     ·     Tasks {len(psutil.pids())}     ·     Up {fmt_uptime(time.time() - psutil.boot_time())}"
        )

        # Update hardware page live values.
        boot = psutil.boot_time()
        self.hw_machine.set("Uptime", fmt_uptime(time.time() - boot))
        self.hw_mem.set("Available", fmt_bytes(vm.available))
        self.hw_mem.set("Used", f"{fmt_bytes(vm.used)}  ({vm.percent:.1f}%)")
        if sw.total:
            self.hw_mem.set("Swap used", f"{fmt_bytes(sw.used)}  ({sw.percent:.1f}%)")
        self.hw_disks.set("Mount /", f"{fmt_bytes(du.used)} / {fmt_bytes(du.total)}  ({du.percent:.1f}%)")

        # Process table every other tick when visible.
        self._tick_count = getattr(self, "_tick_count", 0) + 1
        if self._tick_count % 2 == 1 and self.stack.currentIndex() == 1 and not self.pause_btn.isChecked():
            self.refresh_processes()

    def refresh_processes(self):
        rows = []
        for p in psutil.process_iter(["pid", "name", "username", "cpu_percent", "memory_percent", "memory_info", "status"]):
            try:
                info = p.info
                cpu = info.get("cpu_percent") or 0.0
                mem = info.get("memory_percent") or 0.0
                rss = (info.get("memory_info").rss if info.get("memory_info") else 0)
                rows.append((info.get("pid", 0), info.get("name") or "?", info.get("username") or "—", cpu, mem, rss, info.get("status") or "—"))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        # Prime cpu_percent for next time; the next call returns real deltas.
        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except Exception:
                pass
        rows.sort(key=lambda r: (r[3], r[4]), reverse=True)
        top = rows[:36]
        self.proc_summary.setText(f"{len(rows)} processes running  ·  showing the {len(top)} most CPU-active now  ·  refresh every 2 s")
        self.table.setRowCount(len(top))
        for r, row in enumerate(top):
            values = [str(row[0]), row[1], row[2], f"{row[3]:.1f}", f"{row[4]:.2f}", fmt_bytes(row[5]), row[6]]
            for c, v in enumerate(values):
                item = QTableWidgetItem(v)
                if c in (0, 3, 4, 5):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(r, c, item)

    def switch_page(self, index: int):
        super().switch_page(index)
        if index == 1 and not self.pause_btn.isChecked():
            self.refresh_processes()

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.SystemMonitor")
    apply_style(app, "CoreSec System Monitor")
    w = MonitorWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
