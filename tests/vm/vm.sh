#!/usr/bin/env bash
# =============================================================================
# CoreSec Linux VM verification helper (QEMU + KVM, headless VNC + QMP).
#
#   vm.sh start <name> <uefi|bios> <cd|disk> [disk.qcow2]
#   vm.sh stop  <name>
#   vm.sh shot  <name> <out.png>
#   vm.sh mon   <name> "info status"
#
# Environment:
#   CORESEC_ISO     ISO image (default: staged archiso output)
#   CORESEC_VM_ROOT work directory (default /opt/coresec/vm)
#   VM_MEM          RAM in MiB (default 4096)
#   VM_CPUS         vCPUs (default 4)
#   VM_VNC          VNC display number (default per name)
#   DISK_SIZE       size for a newly created qcow2 disk (default 24G)
#   VM_VGA          QEMU VGA device (default virtio; alternatives: std, qxl)
#   VM_XRES/VM_YRES resolution requested from virtio-vga (default 1440x900)
#   VM_EXTRA        extra QEMU arguments (evaluated by the shell)
# =============================================================================
set -Eeuo pipefail

VM_ROOT="${CORESEC_VM_ROOT:-/opt/coresec/vm}"
ISO="${CORESEC_ISO:-/opt/coresec/archroot/opt/coresec/out/coresec-1.0-x86_64.iso}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QMP_TOOL="$SCRIPT_DIR/qmp.py"
QEMU="${QEMU:-qemu-system-x86_64}"
OVMF_CODE="${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE_4M.fd}"
OVMF_VARS_SRC="${OVMF_VARS_SRC:-/usr/share/OVMF/OVMF_VARS_4M.fd}"
VM_MEM="${VM_MEM:-4096}"
VM_CPUS="${VM_CPUS:-4}"
VM_VGA="${VM_VGA:-virtio}"
VM_XRES="${VM_XRES:-1440}"
VM_YRES="${VM_YRES:-900}"
DISK_SIZE="${DISK_SIZE:-24G}"

die() { echo "vm.sh: $*" >&2; exit 1; }

vnc_for_name() {
    case "$1" in
        live-uefi) echo 5 ;;
        live-bios) echo 6 ;;
        disk-uefi) echo 7 ;;
        disk-bios) echo 8 ;;
        *) echo 9 ;;
    esac
}

start_vm() {
    local name="$1" fw="$2" boot="$3" disk="${4:-}"
    [ -n "$name" ] || die "name required"
    local dir="$VM_ROOT/$name"
    rm -rf "$dir"; mkdir -p "$dir"
    local qmp="$dir/qmp.sock"
    local vnc="${VM_VNC:-$(vnc_for_name "$name")}"

    local serial_args
    if [ "${VM_SERIAL_SOCK:-0}" = "1" ]; then
        # Bidirectional serial console (login over ttyS0) with a copy of the
        # whole transcript in serial.log. Used by the automated boot tests with
        # a kernel command line containing console=ttyS0,115200.
        serial_args=(-chardev "socket,id=cs-serial,path=$dir/serial.sock,server=on,wait=off,logfile=$dir/serial.log,logappend=on"
                     -serial chardev:cs-serial)
    else
        serial_args=(-serial "file:$dir/serial.log")
    fi
    local args=(-name "coresec-$name" -machine q35,accel=kvm -cpu host -smp "$VM_CPUS" -m "$VM_MEM"
        -global ICH9-LPC.disable_s3=1 -global ICH9-LPC.disable_s4=1
        -display none -vnc "127.0.0.1:$vnc" -monitor none
        -qmp "unix:$qmp,server=on,wait=off"
        "${serial_args[@]}"
        -rtc base=utc
        -device qemu-xhci -device usb-tablet
        -nic user,model=virtio-net-pci)
    case "$VM_VGA" in
        qxl) args+=(-device qxl-vga) ;;
        std) args+=(-vga std) ;;
        virtio) args+=(-device "virtio-vga,xres=$VM_XRES,yres=$VM_YRES") ;;
        *) args+=(-vga "$VM_VGA") ;;
    esac
    if [ "$fw" = "uefi" ]; then
        cp "$OVMF_VARS_SRC" "$dir/OVMF_VARS.fd"
        args+=(-drive "if=pflash,format=raw,readonly=on,file=$OVMF_CODE"
               -drive "if=pflash,format=raw,file=$dir/OVMF_VARS.fd")
    fi
    if [ "$boot" = "cd" ]; then
        args+=(-drive "file=$ISO,media=cdrom,readonly=on,format=raw" -boot order=d,menu=off)
    else
        args+=(-boot order=c,menu=off)
    fi
    if [ -n "$disk" ]; then
        if [ ! -f "$disk" ]; then
            qemu-img create -f qcow2 "$disk" "$DISK_SIZE" >/dev/null
        fi
        args+=(-drive "file=$disk,if=virtio,format=qcow2,cache=writeback")
    fi
    # shellcheck disable=SC2206
    [ -n "${VM_EXTRA:-}" ] && args+=(${VM_EXTRA})

    printf '%s\n' "${args[@]}" > "$dir/qemu.args"
    if [ "${VM_FOREGROUND:-0}" = "1" ]; then
        # Run QEMU in the foreground so it stays alive for as long as the
        # calling shell/session lives (WSL sends SIGHUP to detached children
        # when the launching session closes, and QEMU exits on SIGHUP).
        echo "running $name in foreground (fw=$fw boot=$boot vnc=127.0.0.1:$vnc qmp=$qmp)"
        echo $$ > "$dir/qemu.pid"
        exec "$QEMU" "${args[@]}" > "$dir/qemu.log" 2>&1
    fi
    echo "starting $name (fw=$fw boot=$boot vnc=127.0.0.1:$vnc qmp=$qmp)"
    setsid "$QEMU" "${args[@]}" < /dev/null > "$dir/qemu.log" 2>&1 &
    echo $! > "$dir/qemu.pid"
    for _ in $(seq 1 50); do
        [ -S "$qmp" ] && break
        sleep 0.2
    done
    [ -S "$qmp" ] || { cat "$dir/qemu.log" >&2; die "QMP socket did not appear"; }
    echo "pid=$(cat "$dir/qemu.pid")"
}

action="${1:-}"; shift || true
case "$action" in
    start)
        [ $# -ge 3 ] || die "usage: vm.sh start <name> <uefi|bios> <cd|disk> [disk]"
        start_vm "$@"
        ;;
    stop)
        name="${1:-}"; [ -n "$name" ] || die "name required"
        dir="$VM_ROOT/$name"
        if [ -S "$dir/qmp.sock" ]; then
            python3 "$QMP_TOOL" "$dir/qmp.sock" quit >/dev/null 2>&1 || true
        fi
        if [ -f "$dir/qemu.pid" ]; then
            pid=$(cat "$dir/qemu.pid")
            for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
            kill -9 "$pid" 2>/dev/null || true
        fi
        echo "stopped $name"
        ;;
    shot)
        name="${1:-}"; out="${2:-}"; [ -n "$out" ] || die "usage: vm.sh shot <name> <out.png>"
        python3 "$QMP_TOOL" "$VM_ROOT/$name/qmp.sock" shot "$out"
        ;;
    mon)
        name="${1:-}"; shift || true
        python3 "$QMP_TOOL" "$VM_ROOT/$name/qmp.sock" mon "$@"
        ;;
    *)
        sed -n '2,20p' "${BASH_SOURCE[0]}"
        exit 1
        ;;
esac
