#!/usr/bin/env bash
# Installs build and VM-test tooling inside the existing WSL2 Kali environment only.
# This does not modify Windows, disks, partitions, or bootloaders.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
# The Kali WSL image has a stale Docker apt source that breaks `apt-get update`.
# Ignore third-party sources for this invocation only; do not edit Kali's apt config.
APT_OPTS=(-o Dir::Etc::sourcelist=/etc/apt/sources.list.d/kali.sources -o Dir::Etc::sourceparts=-)
apt-get "${APT_OPTS[@]}" update -qq
apt-get "${APT_OPTS[@]}" install -y -qq --no-install-recommends \
  arch-install-scripts zstd rsync librsvg2-bin imagemagick python3-pil python3-numpy \
  squashfs-tools xorriso qemu-system-x86 qemu-utils ovmf \
  mtools dosfstools e2fsprogs xz-utils zlib1g-dev liblzma-dev \
  > /tmp/coresec-apt.log 2>&1
echo "HOST_TOOLS_OK"
for c in arch-chroot zstd rsync rsvg-convert convert python3 mkfs.fat xorriso qemu-system-x86_64 qemu-img; do
  printf '%-24s %s\n' "$c" "$(command -v "$c" || echo MISSING)"
done
