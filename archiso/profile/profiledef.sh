#!/usr/bin/env bash
# CoreSec Linux archiso profile definition (archiso 92 / mkarchiso).
# shellcheck disable=SC2034

iso_name="coresec"
iso_label="CORESEC_LINUX"
iso_publisher="CoreSec Solutions <https://coresec.example>"
iso_application="CoreSec Linux — Live Desktop & Installer"
iso_version="1.1"
install_dir="coresec"
kernel_params_x86_64="console=ttyS0,115200"
bootmodes=('bios.syslinux' 'uefi.grub')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
# zstd keeps the build fast and memory-friendly on 8 GB machines while still
# producing a compact live image (xz needs several GB of RAM for this rootfs).
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '1')
bootstrap_tarball_compression=('zstd' '-c' '-T0' '--auto-threads=logical' '--long' '-19')

file_permissions=(
  ["/etc/coresec"]="0:0:755"
  ["/etc/coresec/live"]="0:0:644"
  ["/etc/sudoers.d"]="0:0:750"
  ["/etc/sudoers.d/10-coresec-live"]="0:0:440"
  ["/root"]="0:0:750"
  ["/usr/local/bin/coresec-live-init"]="0:0:755"
  ["/usr/local/bin/coresec-install-core"]="0:0:755"
  ["/usr/local/bin/coresec-first-run"]="0:0:755"
  ["/usr/bin/coresec-effects"]="0:0:755"
  ["/usr/bin/coresec-monitor"]="0:0:755"
  ["/usr/bin/coresec-network"]="0:0:755"
  ["/usr/bin/coresec-settings"]="0:0:755"
  ["/usr/bin/coresec-theme"]="0:0:755"
  ["/usr/bin/coresec-update"]="0:0:755"
  ["/usr/bin/coresec-launcher"]="0:0:755"
  ["/usr/bin/coresec-terminal"]="0:0:755"
  ["/usr/bin/coresec-files"]="0:0:755"
  ["/usr/bin/coresec-installer"]="0:0:755"
  ["/usr/bin/coresec-welcome-app"]="0:0:755"
  ["/usr/bin/coresec-welcome"]="0:0:755"
  ["/usr/bin/coresec-info"]="0:0:755"
  ["/usr/bin/coresec-help"]="0:0:755"
  ["/etc/coresec/shell/coresec-welcome"]="0:0:755"
  ["/etc/coresec/shell/coresec-info"]="0:0:755"
  ["/usr/bin/coresec-customize"]="0:0:755"
  ["/usr/bin/coresec-lockscreen-feed"]="0:0:755"
  ["/usr/bin/coresec-android-setup"]="0:0:755"
  ["/usr/bin/coresec-dock-pin"]="0:0:755"
  ["/usr/local/bin/coresec-sysinfo"]="0:0:755"
  ["/usr/local/bin/coresec-weather"]="0:0:755"
  ["/usr/local/bin/coresec-depth-segment"]="0:0:755"
  ["/usr/local/bin/coresec-lockscreen-apply"]="0:0:755"
  ["/etc/sudoers.d/10-coresec-lockscreen"]="0:0:440"
  ["/etc/skel/Desktop"]="0:0:755"
  ["/etc/skel/Desktop/Home.desktop"]="0:0:755"
  ["/etc/skel/Desktop/Trash.desktop"]="0:0:755"
  ["/etc/skel/Desktop/This-PC.desktop"]="0:0:755"
  ["/etc/skel/Desktop/Terminal.desktop"]="0:0:755"
)
