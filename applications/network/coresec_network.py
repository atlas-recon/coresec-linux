#!/usr/bin/env python3
"""CoreSec Network Monitor — live interface throughput, addresses, routes and socket activity."""
from __future__ import annotations

import os
import socket
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

import psutil
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corelib.coresec_ui import (  # noqa: E402
    KVGrid, Card, CoreSecWindow, Sparkline, StatCard, apply_style, load_tokens,
    make_label, run_cmd, which,
)


def fmt_rate(bytes_per_sec: float) -> str:
    v = float(bytes_per_sec)
    if v < 1024:
        return f"{v:.0f} B/s"
    if v < 1024 ** 2:
        return f"{v / 1024:.1f} KiB/s"
    if v < 1024 ** 3:
        return f"{v / 1024 ** 2:.2f} MiB/s"
    return f"{v / 1024 ** 3:.2f} GiB/s"


def fmt_bytes(n: float) -> str:
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0 or unit == "TiB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n:.0f} B"
        n /= 1024.0
    return f"{n:.1f} TiB"


def read_text(path: str, default: str = "") -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return default


def default_route() -> tuple[str, str]:
    best_iface, best_gw = "", ""
    try:
        lines = Path("/proc/net/route").read_text().splitlines()[1:]
        for line in lines:
            parts = line.split()
            if len(parts) < 4:
                continue
            iface, dest, gw, flags = parts[0], parts[1], parts[2], int(parts[3], 16)
            if dest == "00000000" and flags & 0x2:
                # little endian hex address
                try:
                    raw = bytes.fromhex(gw)
                    best_gw = ".".join(str(b) for b in raw[::-1])
                except Exception:
                    best_gw = gw
                best_iface = iface
                break
    except Exception:
        pass
    return best_iface, best_gw


def dns_servers() -> list[str]:
    servers = []
    for line in read_text("/etc/resolv.conf").splitlines():
        if line.startswith("nameserver"):
            parts = line.split()
            if len(parts) > 1:
                servers.append(parts[1])
    return servers


class NetworkWindow(CoreSecWindow):
    def __init__(self):
        super().__init__(
            "Network Monitor",
            "CORESEC NETWORK",
            "Network Monitor",
            "Real-time throughput, interface health, addresses and active connections from this machine.",
        )
        self.prev_totals = None
        self.prev_time = None
        self.prev_iface = {}
        self.sock_cache: dict[int, str] = {}
        self._tick = 0
        self.hist_dn: deque[float] = deque([0.0] * 70, maxlen=70)
        self.hist_up: deque[float] = deque([0.0] * 70, maxlen=70)
        self._build_overview()
        self._build_interfaces()
        self._build_connections()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self._prime()
        self.refresh()

    def _prime(self):
        try:
            self.prev_totals = psutil.net_io_counters()
            self.prev_iface = {n: (c.bytes_recv, c.bytes_sent) for n, c in psutil.net_io_counters(pernic=True).items()}
        except Exception:
            self.prev_totals = None
        self.prev_time = time.monotonic()

    # ------------------------------------------------------------------ overview
    def _build_overview(self):
        root = QVBoxLayout()
        root.setSpacing(14)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.card_dn = StatCard("Download", "0 B/s", "current throughput")
        self.card_up = StatCard("Upload", "0 B/s", "current throughput", accent=True)
        self.card_ifaces = StatCard("Interfaces", "—", "active")
        self.card_conns = StatCard("Connections", "—", "active sockets")
        for c in (self.card_dn, self.card_up, self.card_ifaces, self.card_conns):
            row.addWidget(c, 1)
        root.addLayout(row)

        trend = Card(margins=(18, 14, 18, 16), spacing=8)
        trend.set_header("Throughput · last 70 seconds", "Pearl white = download, silver = upload. Sampled once per second.")
        self.spark_dn = Sparkline("#B9A7FF")
        self.spark_up = Sparkline("#39FF14")
        self.spark_dn.setMinimumHeight(74)
        self.spark_up.setMinimumHeight(74)
        trend.v.addWidget(make_label("DOWNLOAD", "Kicker", 4, 600, "JetBrains Mono", 1.6))
        trend.v.addWidget(self.spark_dn)
        trend.v.addWidget(make_label("UPLOAD", "Kicker", 4, 600, "JetBrains Mono", 1.6, color=load_tokens()["accent2_text"]))
        trend.v.addWidget(self.spark_up)
        root.addWidget(trend)

        lower = QHBoxLayout()
        lower.setSpacing(12)
        info = Card(margins=(18, 14, 18, 14), spacing=8)
        info.set_header("Connection context", "Routing and resolver information")
        self.kv = KVGrid()
        for key in ("Default route", "Gateway", "DNS resolvers", "Hostname", "Traffic since boot"):
            self.kv.add(key, mono=key in ("Gateway", "DNS resolvers", "Traffic since boot"))
        info.v.addWidget(self.kv)
        lower.addWidget(info, 1)

        tip = Card(margins=(18, 14, 18, 14), spacing=8, hi=True)
        tip.set_header("Network tools", "Open KDE Plasma's native connection editor")
        tip.v.addWidget(make_label("Configure Wi-Fi, wired links, VPNs and proxies with Plasma's NetworkManager applet or System Settings.", "CardSub", wrap=True))
        btn_row = QHBoxLayout()
        nm = make_label("NetworkManager", "PillGreen" if psutil.net_if_stats() else "Pill")
        btn_row.addWidget(nm)
        btn_row.addStretch(1)
        b1 = QPushButton("Open connection editor")
        b1.setProperty("variant", "primary")
        b1.clicked.connect(self._open_nm_editor)
        btn_row.addWidget(b1)
        tip.v.addLayout(btn_row)
        self.nm_hint = make_label("", "Dim", 6, wrap=True)
        tip.v.addWidget(self.nm_hint)
        lower.addWidget(tip, 1)
        root.addLayout(lower)
        root.addStretch(1)
        self.overview = self.scroll_page(root)
        self.add_page("Overview", self.overview, "◉")

    def _open_nm_editor(self):
        for cmd in (["nm-connection-editor"], ["kcmshell6", "kcm_networkmanagement"], ["systemsettings", "kcm_networkmanagement"]):
            if which(cmd[0]):
                run_cmd(cmd, timeout=5, shell=False) if False else None
                from corelib.coresec_ui import launch_detached
                if launch_detached(cmd):
                    return
        self.nm_hint.setText("NetworkManager editor not available. Install network-manager-applet or use Plasma System Settings → Network.")

    # ---------------------------------------------------------------- interfaces
    def _build_interfaces(self):
        root = QVBoxLayout()
        root.setSpacing(12)
        self.iface_grid = QGridLayout()
        self.iface_grid.setSpacing(12)
        self.iface_host = QWidget()
        self.iface_host.setLayout(self.iface_grid)
        self.iface_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addWidget(self.iface_host)
        root.addStretch(1)
        self.interfaces_page = self.scroll_page(root)
        self.add_page("Interfaces", self.interfaces_page, "▤")

    # --------------------------------------------------------------- connections
    def _build_connections(self):
        root = QVBoxLayout()
        root.setSpacing(12)
        bar = QHBoxLayout()
        self.conn_summary = make_label("Collecting socket table…", "Muted", 8)
        bar.addWidget(self.conn_summary, 1)
        b = QPushButton("Refresh now")
        b.clicked.connect(self.refresh_connections)
        bar.addWidget(b)
        root.addLayout(bar)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Process", "Proto", "Local address", "Remote address", "State", "PID"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(460)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, 1)
        self.connections_page = self.scroll_page(root)
        self.add_page("Connections", self.connections_page, "◎")

    # -------------------------------------------------------------------- refresh
    def refresh(self):
        self._tick += 1
        now = time.monotonic()
        try:
            cur = psutil.net_io_counters()
        except Exception:
            return
        dt = max(0.05, now - (self.prev_time or now))
        dn = up = 0.0
        if self.prev_totals is not None:
            dn = max(0.0, (cur.bytes_recv - self.prev_totals.bytes_recv) / dt)
            up = max(0.0, (cur.bytes_sent - self.prev_totals.bytes_sent) / dt)
        self.hist_dn.append(dn)
        self.hist_up.append(up)
        self.prev_totals = cur
        self.prev_time = now

        self.card_dn.set(fmt_rate(dn), f"total ↓ {fmt_bytes(cur.bytes_recv)}")
        self.card_up.set(fmt_rate(up), f"total ↑ {fmt_bytes(cur.bytes_sent)}")
        self.spark_dn.set_values(list(self.hist_dn))
        self.spark_up.set_values(list(self.hist_up))

        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        reactive = sum(1 for s in stats.values() if s.isup)
        self.card_ifaces.set(f"{reactive} / {len(stats)}", "up / total")
        self.kv.set("Hostname", socket.gethostname())
        iface, gw = default_route()
        self.kv.set("Default route", f"{iface or 'none'}  →  {gw or 'no gateway'}")
        self.kv.set("Gateway", gw or "—")
        self.kv.set("DNS resolvers", "\n".join(dns_servers()[:4]) or "none configured")
        self.kv.set("Traffic since boot", f"↓ {fmt_bytes(cur.bytes_recv)}   ↑ {fmt_bytes(cur.bytes_sent)}")

        if self._tick % 2 == 1 and self.stack.currentIndex() == 1:
            self.refresh_interfaces()
        if self._tick % 2 == 0 and self.stack.currentIndex() == 2:
            self.refresh_connections()

    def refresh_interfaces(self):
        # Clear old cards.
        while self.iface_grid.count():
            item = self.iface_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()
            counters = psutil.net_io_counters(pernic=True)
        except Exception:
            return
        names = sorted(stats.keys(), key=lambda n: (n == "lo", n))
        row = col = 0
        for name in names:
            st = stats[name]
            c = counters.get(name)
            card = Card(margins=(18, 14, 18, 14), spacing=6)
            head = QHBoxLayout()
            title = make_label(name, "CardTitle", 10, 600, "Space Grotesk")
            head.addWidget(title)
            head.addStretch(1)
            state = "UP" if st.isup else "DOWN"
            head.addWidget(make_label(f"{state} · {st.speed} Mb/s" if st.speed else state, "PillGreen" if st.isup else "Pill"))
            card.v.addLayout(head)
            lines = []
            for a in addrs.get(name, []):
                if a.family == socket.AF_INET:
                    lines.append(f"IPv4   {a.address}/{self._prefix(a.netmask)}")
                elif a.family == socket.AF_INET6:
                    lines.append(f"IPv6   {a.address.split('%')[0]}")
                elif getattr(socket, "AF_PACKET", None) and a.family == socket.AF_PACKET:
                    lines.append(f"MAC    {a.address}")
            state_text = read_text(f"/sys/class/net/{name}/operstate", "unknown")
            lines.append(f"State  {state_text.upper()}  ·  MTU {st.mtu}")
            if c:
                lines.append(f"Total  ↓ {fmt_bytes(c.bytes_recv)}   ↑ {fmt_bytes(c.bytes_sent)}")
                lines.append(f"Packet ↓ {c.packets_recv:,}   ↑ {c.packets_sent:,}   drops {c.dropin + c.dropout}")
            for ln in lines:
                card.v.addWidget(make_label(ln, "Mono", 6, wrap=False))
            self.iface_grid.addWidget(card, row, col)
            col += 1
            if col >= 2:
                col = 0
                row += 1
        if not names:
            self.iface_grid.addWidget(make_label("No network interfaces reported by the kernel.", "Muted"), 0, 0)

    @staticmethod
    def _prefix(mask: str | None) -> str:
        if not mask:
            return "?"
        try:
            return str(sum(bin(int(x)).count("1") for x in mask.split(".")))
        except Exception:
            return "?"

    def refresh_connections(self):
        try:
            conns = psutil.net_connections(kind="inet")
        except Exception:
            conns = []
        def key(c):
            st = (c.status or "").upper()
            return (0 if st not in ("LISTEN", "NONE") else 1, c.pid or 999999)
        conns = sorted(conns, key=key)[:120]
        active = sum(1 for c in conns if (c.status or "").upper() == "ESTABLISHED")
        listen = sum(1 for c in conns if (c.status or "").upper() == "LISTEN")
        self.card_conns.set(str(len(conns)), f"{active} established · {listen} listening")
        self.conn_summary.setText(f"{len(conns)} inet sockets shown  ·  {active} established  ·  {listen} listening  ·  refresh every 2 s")
        self.table.setRowCount(len(conns))
        for r, c in enumerate(conns):
            name = "—"
            if c.pid:
                if c.pid not in self.sock_cache:
                    try:
                        self.sock_cache[c.pid] = psutil.Process(c.pid).name()
                    except Exception:
                        self.sock_cache[c.pid] = "—"
                name = self.sock_cache[c.pid]
            if isinstance(c.laddr, tuple):
                local = f"{c.laddr.ip}:{c.laddr.port}" if len(c.laddr) >= 2 else str(c.laddr)
            else:
                local = str(c.laddr or "—")
            if isinstance(c.raddr, tuple) and c.raddr:
                remote = f"{c.raddr.ip}:{c.raddr.port}" if len(c.raddr) >= 2 else str(c.raddr)
            else:
                remote = "*"
            proto = "TCP" if c.type == socket.SocketKind.SOCK_STREAM else "UDP"
            vals = [name, proto, local, remote, (c.status or "—"), str(c.pid or "—")]
            for col, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if col in (4, 5):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(r, col, item)

    def switch_page(self, index: int):
        super().switch_page(index)
        if index == 1:
            self.refresh_interfaces()
        elif index == 2:
            self.refresh_connections()

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("org.coresec.NetworkMonitor")
    apply_style(app, "CoreSec Network Monitor")
    w = NetworkWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
