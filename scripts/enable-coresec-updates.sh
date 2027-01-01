#!/usr/bin/env bash
set -Eeuo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
    echo "Run this script with sudo: sudo bash $0" >&2
    exit 1
fi

EXPECTED_FINGERPRINT=90A21B5E860DB3F1CE65D930F45A31238F6EA07F
KEY_URL=https://raw.githubusercontent.com/atlas-recon/coresec-linux/main/packaging/signing
TMP_DIR="$(mktemp -d /tmp/coresec-pacman-bootstrap.XXXXXX)"
trap 'rm -rf -- "$TMP_DIR"' EXIT

command -v curl >/dev/null 2>&1 || { echo "curl is required" >&2; exit 1; }
command -v gpg >/dev/null 2>&1 || { echo "gpg is required" >&2; exit 1; }
command -v pacman-key >/dev/null 2>&1 || { echo "pacman-key is required" >&2; exit 1; }

curl --fail --silent --show-error --location "$KEY_URL/coresec.gpg" -o "$TMP_DIR/coresec.gpg"
curl --fail --silent --show-error --location "$KEY_URL/coresec-trusted" -o "$TMP_DIR/coresec-trusted"
ACTUAL_FINGERPRINT="$(gpg --batch --show-keys --with-colons "$TMP_DIR/coresec.gpg" | awk -F: '$1 == "fpr" { print $10; exit }')"
[ "$ACTUAL_FINGERPRINT" = "$EXPECTED_FINGERPRINT" ] || {
    echo "CoreSec signing-key fingerprint mismatch; pacman configuration was not changed." >&2
    exit 1
}

install -D -m 644 "$TMP_DIR/coresec.gpg" /usr/share/pacman/keyrings/coresec.gpg
install -D -m 644 "$TMP_DIR/coresec-trusted" /usr/share/pacman/keyrings/coresec-trusted
pacman-key --populate coresec

PACMAN_CONF=/etc/pacman.conf
cp -a "$PACMAN_CONF" "$PACMAN_CONF.coresec-backup.$(date +%Y%m%d%H%M%S)"
python3 - "$PACMAN_CONF" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines()
repo_servers = {
    "core": "Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch",
    "extra": "Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch",
    "multilib": "Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch",
}
coresec_server = "Server = https://raw.githubusercontent.com/atlas-recon/coresec-linux/pacman-repo/$repo/os/$arch"
sections = set()
current = None
has_server = False
has_siglevel = False
result = []

def finish_section():
    if current in repo_servers and not has_server:
        result.append(repo_servers[current])
    elif current == "coresec":
        if not has_siglevel:
            result.append("SigLevel = Required DatabaseOptional")
        if not has_server:
            result.append(coresec_server)

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        finish_section()
        current = stripped[1:-1]
        sections.add(current)
        has_server = False
        has_siglevel = False
        result.append(line)
        continue
    if current in repo_servers and stripped.startswith("Server ="):
        has_server = True
    if current == "coresec" and stripped.startswith("Server ="):
        has_server = True
    if current == "coresec" and stripped.startswith("SigLevel ="):
        has_siglevel = True
    result.append(line)
finish_section()
missing = {"core", "extra"} - sections
if missing:
    raise SystemExit("Missing required pacman repositories: " + ", ".join(sorted(missing)))
if "coresec" not in sections:
    result.extend(["", "[coresec]", "SigLevel = Required DatabaseOptional", coresec_server])
path.write_text("\n".join(result) + "\n", encoding="utf-8")
PY

pacman -Syu coresec-release
