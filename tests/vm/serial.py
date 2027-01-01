#!/usr/bin/env python3
"""Serial-console helper for the CoreSec Linux VM tests.

Talks to the Unix socket created by `vm.sh` when `VM_SERIAL_SOCK=1` is set
(the guest kernel command line must contain `console=ttyS0,115200`).

Examples:
    serial.py /opt/coresec/vm/live-uefi/serial.sock run "coresec-info"
    serial.py /opt/coresec/vm/live-uefi/serial.sock run "cat /etc/os-release" --user coresec --password coresec
    serial.py /opt/coresec/vm/live-uefi/serial.sock login coresec coresec
    serial.py /opt/coresec/vm/live-uefi/serial.sock send "echo hi\n"

Each `run` opens a fresh connection, logs in on the ttyS0 getty, runs the
command, prints the command output between the echoed command and a unique
sentinel, and exits with the command's exit status.
"""
from __future__ import annotations

import argparse
import codecs
import re
import socket
import sys
import time

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]")


def clean(text: str) -> str:
    text = ANSI.sub("", text)
    return text.replace("\r\n", "\n").replace("\r", "")


class Serial:
    def __init__(self, path: str, timeout: float = 30.0):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        self.sock.connect(path)
        self.buf = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def send(self, text: str):
        self.sock.sendall(text.encode("utf-8", "replace"))

    def read_until(self, pattern, timeout: float = 30.0, quiet: bool = False) -> str:
        """Read until regex `pattern` matches the accumulated buffer."""
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        deadline = time.time() + timeout
        while True:
            cleaned = clean(self.buf)
            m = rx.search(cleaned)
            if m:
                out = cleaned
                self.buf = cleaned[m.end():]
                return out
            if time.time() > deadline:
                out = clean(self.buf)
                self.buf = ""
                if quiet:
                    return out
                raise TimeoutError(f"timeout waiting for {pattern!r}; buffer was:\n{out[-3000:]}")
            self.sock.settimeout(max(0.05, min(1.0, deadline - time.time())))
            try:
                data = self.sock.recv(65536)
                if not data:
                    raise ConnectionError("serial socket closed")
                self.buf += self.decoder.decode(data)
            except socket.timeout:
                continue

    def drain(self, seconds: float = 0.5) -> str:
        end = time.time() + seconds
        while time.time() < end:
            self.sock.settimeout(max(0.05, end - time.time()))
            try:
                data = self.sock.recv(65536)
                if not data:
                    break
                self.buf += self.decoder.decode(data)
            except socket.timeout:
                break
        out = clean(self.buf)
        self.buf = ""
        return out

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


BASH_PROMPT = r"bash-[0-9.]+[#$]\s*$"
LOGIN_PATTERNS = r"(login: |Password: |Type one of the keys in parentheses --- |(?:[\u276f\u279c]|CS>|[%$#])\s*$)"


def _bash_login(s: Serial, user: str, password: str, timeout: float) -> None:
    """Log in on the getty (or use the existing serial shell) and switch the
    interactive shell to bash --norc --noprofile for deterministic I/O."""
    deadline = time.time() + timeout
    sent_user = sent_pass = False
    while time.time() < deadline:
        wait = min(5.0, max(0.2, deadline - time.time()))
        out = s.read_until(LOGIN_PATTERNS, timeout=wait, quiet=True)
        tail = out[-300:]
        if re.search(r"Type one of the keys in parentheses ---\s*$", tail):
            s.send("q\r")            # decline zsh first-run wizard
            sent_pass = True
            time.sleep(0.3)
        elif not sent_user and re.search(r"login: ", tail):
            s.send(user + "\r")
            sent_user = True
            time.sleep(0.2)
        elif sent_user and not sent_pass and re.search(r"Password: ", tail):
            s.send(password + "\r")
            sent_pass = True
            time.sleep(0.2)
        elif re.search(BASH_PROMPT, tail):
            return
        elif re.search(r"(?:[\u276f\u279c]|[%$#])\s*$", tail):
            # interactive shell prompt reached (zsh etc.): switch to plain bash
            s.send("exec bash --norc --noprofile\r")
            time.sleep(0.3)
            try:
                s.read_until(BASH_PROMPT, timeout=10.0, quiet=True)
                return
            except TimeoutError:
                continue
    raise TimeoutError("login did not reach a shell prompt")


def login(s: Serial, user: str, password: str, timeout: float = 90.0):
    # Output printed before this client connected was not delivered, so nudge
    # the tty with a newline to make getty/shell redraw its prompt.
    s.send("\r")
    time.sleep(0.15)
    _bash_login(s, user, password, timeout)
    s.drain(0.2)


def run_command(sock_path: str, command: str, user: str, password: str, timeout: float, raw: bool):
    s = Serial(sock_path, timeout=timeout)
    try:
        login(s, user, password, timeout=timeout)
        token = f"__CS_{int(time.time() * 1000) % 1000000}__"
        full = f"{command}; __cs_rc=$?; printf '\\n{token}RC=%s\\n' \"$__cs_rc\"\r"
        s.send(full)
        out = s.read_until(token + r"RC=\d+", timeout=timeout, quiet=False)
        m = re.search(token + r"RC=(\d+)", out)
        rc = int(m.group(1)) if m else 1
        # The output starts after the echoed command line.
        cleaned = clean(out)
        if not raw:
            lines = cleaned.split("\n")
            # Drop everything up to and including the echoed command line if present.
            for i, line in enumerate(lines):
                if token in line and "printf" in line:
                    lines = lines[i + 1:]
                    break
            else:
                # Fallback: drop leading lines up to the prompt/newline before the command echo.
                for i, line in enumerate(lines):
                    if token in line:
                        lines = lines[i + 1:]
                        break
            cleaned = "\n".join(lines)
            cleaned = cleaned.replace(f"\n{token}RC={rc}", "").strip("\n")
            # Remove trailing prompt fragment if present.
            cleaned = re.sub(r"\n?[╭]?─?─?\s*❯\s*$", "", cleaned)
        # Remove the sentinel line itself.
        cleaned = re.sub(r"\n?" + token + r"RC=\d+\s*$", "", cleaned)
        sys.stdout.write(cleaned)
        if cleaned and not cleaned.endswith("\n"):
            sys.stdout.write("\n")
        return rc
    finally:
        s.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="CoreSec Linux VM serial helper")
    ap.add_argument("socket")
    sub = ap.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run")
    r.add_argument("command")
    r.add_argument("--user", default="coresec")
    r.add_argument("--password", default="coresec")
    r.add_argument("--timeout", type=float, default=60.0)
    r.add_argument("--raw", action="store_true")
    sub.add_parser("login")
    lg = sub.choices["login"]
    lg.add_argument("user", nargs="?", default="coresec")
    lg.add_argument("password", nargs="?", default="coresec")
    lg.add_argument("--timeout", type=float, default=90.0)
    sub.add_parser("send").add_argument("text")
    ns = ap.parse_args()

    if ns.action == "run":
        return run_command(ns.socket, ns.command, ns.user, ns.password, ns.timeout, ns.raw)
    s = Serial(ns.socket)
    try:
        if ns.action == "login":
            login(s, ns.user, ns.password, ns.timeout)
            print("logged in (serial shell ready)")
            return 0
        if ns.action == "send":
            s.send(ns.text.encode().decode("unicode_escape"))
            time.sleep(0.5)
            sys.stdout.write(s.drain(1.0))
            return 0
    finally:
        s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
