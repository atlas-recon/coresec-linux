#!/usr/bin/env bash
# Downloads the official Arch Linux ISO, bootstrap tarball and their GPG signatures
# into the WSL build area and verifies the published SHA-256 checksums.
# Safe: downloads only. GPG signature verification is done inside the Arch build root.
set -euo pipefail
DL=/opt/coresec/downloads
mkdir -p "$DL"
cd "$DL"
BASE=https://geo.mirror.pkgbuild.com/iso/latest
VER=2026.12.01
ISO="archlinux-${VER}-x86_64.iso"
BOOT="archlinux-bootstrap-${VER}-x86_64.tar.zst"

curl -fsSL --retry 3 -o sha256sums.txt "$BASE/sha256sums.txt"
for f in "$ISO" "$ISO.sig" "$BOOT" "$BOOT.sig"; do
  if [[ ! -s "$f" ]]; then
    echo "Downloading $f ..."
    curl -fL --retry 3 --retry-delay 2 -C - -o "$f" "$BASE/$f"
  fi
done

grep -E "  (${ISO}|archlinux-x86_64.iso)$" sha256sums.txt > iso.sha256
grep -E "  (${BOOT}|archlinux-bootstrap-x86_64.tar.zst)$" sha256sums.txt > bootstrap.sha256
sha256sum -c iso.sha256
sha256sum -c bootstrap.sha256
echo "CHECKSUMS_OK"
ls -lh "$ISO" "$ISO.sig" "$BOOT" "$BOOT.sig" sha256sums.txt
