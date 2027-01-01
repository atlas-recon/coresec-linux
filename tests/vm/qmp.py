#!/usr/bin/env python3
"""Minimal QEMU QMP helper used by the CoreSec Linux VM verification tests.

Only the Python standard library is required for control; PNG screenshots
additionally use Pillow when available (falling back to ImageMagick convert).

Examples:
    qmp.py /opt/coresec/vm/qmp.sock shot /opt/coresec/vm/desktop.png
    qmp.py /opt/coresec/vm/qmp.sock key ret
    qmp.py /opt/coresec/vm/qmp.sock type "coresec-info"
    qmp.py /opt/coresec/vm/qmp.sock move 960 540 click
    qmp.py /opt/coresec/vm/qmp.sock mon "info status"
    qmp.py /opt/coresec/vm/qmp.sock quit
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

KEYMAP = {
    " ": "spc", "!": ("shift", "1"), '"': ("shift", "apostrophe"), "#": ("shift", "3"),
    "$": ("shift", "4"), "%": ("shift", "5"), "&": ("shift", "7"), "'": "apostrophe",
    "(": ("shift", "9"), ")": ("shift", "0"), "*": ("shift", "8"), "+": ("shift", "equal"),
    ",": "comma", "-": "minus", ".": "dot", "/": "slash", ":": ("shift", "semicolon"),
    ";": "semicolon", "<": ("shift", "comma"), "=": "equal", ">": ("shift", "dot"),
    "?": ("shift", "slash"), "@": ("shift", "2"), "[": "bracket_left", "\\": "backslash",
    "]": "bracket_right", "^": ("shift", "6"), "_": ("shift", "minus"), "`": "grave_accent",
    "{": ("shift", "bracket_left"), "|": ("shift", "backslash"), "}": ("shift", "bracket_right"),
    "~": ("shift", "grave_accent"),
}
SPECIAL = {
    "ret": "ret", "enter": "ret", "esc": "esc", "tab": "tab", "spc": "spc", "space": "spc",
    "backspace": "backspace", "delete": "delete", "up": "up", "down": "down", "left": "left",
    "right": "right", "home": "home", "end": "end", "pgup": "pgup", "pgdn": "pgdn",
    "ctrl": "ctrl", "shift": "shift", "alt": "alt", "meta": "meta_l", "f1": "f1", "f2": "f2",
    "f3": "f3", "f4": "f4", "f5": "f5", "f6": "f6", "f7": "f7", "f8": "f8", "f9": "f9",
    "f10": "f10", "f11": "f11", "f12": "f12", "minus": "minus", "equal": "equal",
}


class QMP:
    def __init__(self, path: str, timeout: float = 20.0):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        self.sock.connect(path)
        self.buf = b""
        self._read_message()  # greeting
        self.cmd("qmp_capabilities")

    def _read_message(self):
        while b"\n" not in self.buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("QMP connection closed")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8", "replace"))

    def cmd(self, execute: str, arguments: dict | None = None):
        msg = {"execute": execute, "id": execute}
        if arguments is not None:
            msg["arguments"] = arguments
        self.sock.sendall((json.dumps(msg) + "\r\n").encode())
        while True:
            reply = self._read_message()
            if reply.get("id") == execute:
                if "error" in reply:
                    raise RuntimeError(f"QMP {execute} failed: {reply['error']}")
                return reply.get("return")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def _keys(seq) -> list[dict]:
    if isinstance(seq, str):
        seq = [seq]
    return [{"type": "qcode", "data": k} for k in seq]


def send_combo(q: QMP, keys, hold_ms: int = 40):
    q.cmd("send-key", {"keys": _keys(keys), "hold-time": hold_ms})


def type_text(q: QMP, text: str, delay: float = 0.035):
    for ch in text:
        if ch == "\n":
            send_combo(q, "ret")
        elif ch == "\t":
            send_combo(q, "tab")
        elif ch in KEYMAP:
            send_combo(q, KEYMAP[ch])
        elif ch.isupper():
            send_combo(q, ["shift", ch.lower()])
        else:
            send_combo(q, ch)
        time.sleep(delay)


def screendump(q: QMP, out_path: str, width: int | None = None, height: int | None = None):
    fd, ppm = tempfile.mkstemp(suffix=".ppm", prefix="coresec-shot-")
    os.close(fd)
    try:
        args = {"filename": ppm}
        if width and height:
            args.update({"format": "png", "width": width, "height": height})
            os.unlink(ppm)
            q.cmd("screendump", args)
            if os.path.exists(ppm):
                shutil.move(ppm, out_path)
                return
        q.cmd("screendump", {"filename": ppm})
        try:
            from PIL import Image  # type: ignore
            Image.open(ppm).save(out_path)
        except Exception:
            subprocess.run(["convert", ppm, out_path], check=True)
    finally:
        for p in (ppm,):
            if os.path.exists(p):
                os.unlink(p)


def move_mouse(q: QMP, x: int, y: int, width: int = 1920, height: int = 1080, relative: bool = False):
    if relative:
        q.cmd("input-send-event", {"events": [{"type": "rel", "data": {"axis": "x", "value": x}},
                                               {"type": "rel", "data": {"axis": "y", "value": y}}]})
    else:
        ax = max(0, min(32767, int(x * 32767 / width)))
        ay = max(0, min(32767, int(y * 32767 / height)))
        q.cmd("input-send-event", {"events": [{"type": "abs", "data": {"axis": "x", "value": ax}},
                                               {"type": "abs", "data": {"axis": "y", "value": ay}}]})


def click(q: QMP, button: str = "left"):
    q.cmd("input-send-event", {"events": [{"type": "btn", "data": {"down": True, "button": button}}]})
    time.sleep(0.08)
    q.cmd("input-send-event", {"events": [{"type": "btn", "data": {"down": False, "button": button}}]})


def main() -> int:
    ap = argparse.ArgumentParser(description="CoreSec Linux QMP helper")
    ap.add_argument("socket", help="QMP unix socket path")
    ap.add_argument("action", choices=["shot", "key", "type", "mon", "move", "click", "quit", "raw"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--delay", type=float, default=0.035)
    ap.add_argument("--hold", type=int, default=60)
    ns = ap.parse_args()
    q = QMP(ns.socket)
    try:
        if ns.action == "shot":
            screendump(q, ns.args[0])
        elif ns.action == "key":
            for k in ns.args:
                send_combo(q, SPECIAL.get(k, k), ns.hold)
                time.sleep(0.08)
        elif ns.action == "type":
            type_text(q, ns.args[0], ns.delay)
        elif ns.action == "mon":
            out = q.cmd("human-monitor-command", {"command-line": " ".join(ns.args)})
            if out:
                sys.stdout.write(out)
        elif ns.action == "move":
            x, y = int(ns.args[0]), int(ns.args[1])
            move_mouse(q, x, y, ns.width, ns.height)
            time.sleep(0.15)
            if len(ns.args) > 2 and ns.args[2] == "click":
                click(q)
        elif ns.action == "click":
            click(q)
        elif ns.action == "quit":
            try:
                q.cmd("quit")
            except Exception:
                pass
        elif ns.action == "raw":
            print(json.dumps(q.cmd(ns.args[0], json.loads(ns.args[1]) if len(ns.args) > 1 else None), indent=2))
    finally:
        q.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
