#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Executed only in a disposable, privileged CI container. Creates a plain Arch VM.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && $(id -u) == 0 ]]
test -c /dev/kvm
rootdir="$PWD"
package="$rootdir/lab-package/ayusos-branding-0.1.0-1-any.pkg.tar.zst"
printf '%s  %s\n' 43db0396edf427a6e9ae47a006ba50c67a546806044b37fe9fc52ff993e801a5 "$package" | sha256sum --strict -c
guest=$(mktemp -d /tmp/branding-guest.XXXXXX)
results="$rootdir/vm-results"
mkdir -p "$results"
exec > >(tee "$results/setup.log") 2>&1
disk=/tmp/branding-guest.raw
qmp=/tmp/branding-guest.qmp
cleanup() {
  [[ -z "${vm:-}" ]] || kill "$vm" 2>/dev/null || true
  [[ -z "${server:-}" ]] || kill "$server" 2>/dev/null || true
  wait "${vm:-0}" 2>/dev/null || true
  if mountpoint -q "$guest"; then umount "$guest" || true; fi
}
trap cleanup EXIT
df -h
# Actual Arch root filesystem: no AyusOS ISO, no modifications to user's machine.
mount --bind "$guest" "$guest"
pacstrap -K -c -P "$guest" base linux plasma-desktop plasma-workspace sddm xorg-server mesa noto-fonts papirus-icon-theme pyside6 python curl konsole
test -r "$guest/etc/pacman.conf"
test -f "$guest/usr/bin/pacman"
# Keep the signed repository policies; remove only CI-specific unrecognized directive in guest.
sed -i '/^DisableSandboxNetwork$/d' "$guest/etc/pacman.conf"
arch-chroot "$guest" pacman --version
install -Dm644 "$package" "$guest/opt/ayusos-vm-lab/ayusos-branding.pkg.tar.zst"
# arch-chroot temporarily mounts a fresh tmpfs over /tmp; keep payload under /opt.
arch-chroot "$guest" test -r /opt/ayusos-vm-lab/ayusos-branding.pkg.tar.zst
arch-chroot "$guest" pacman -U --noconfirm /opt/ayusos-vm-lab/ayusos-branding.pkg.tar.zst
arch-chroot "$guest" pacman -Qkk ayusos-branding
arch-chroot "$guest" useradd -m -G video,render,users -s /bin/bash lab
# A disposable VM account, not any existing person's password.
printf 'lab:branding-test-only\n' | arch-chroot "$guest" chpasswd
printf 'disposable-ci-vm\n' >"$guest/etc/ayusos-branding-lab"
printf 'branding-lab\n' >"$guest/etc/hostname"
printf '/dev/vda / ext4 defaults 0 1\n' >"$guest/etc/fstab"
mkdir -p "$guest/etc/systemd/network" "$guest/etc/sddm.conf.d" "$guest/home/lab/.config/autostart" "$guest/opt/ayusos-vm-lab"
cat >"$guest/etc/systemd/network/20-wired.network" <<'EOF'
[Match]
Name=en* eth*
[Network]
DHCP=yes
EOF
test -f "$guest/usr/share/wayland-sessions/plasma.desktop"
cat >"$guest/etc/sddm.conf.d/99-lab.conf" <<'EOF'
[Autologin]
User=lab
Session=plasma.desktop
Relogin=false
EOF
cat >"$guest/home/lab/.config/autostart/branding-lab.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=AyusOS disposable lab
Exec=/usr/bin/python /opt/ayusos-vm-lab/guest.py
Terminal=false
EOF
cp "$rootdir/tests/vm/guest.py" "$guest/opt/ayusos-vm-lab/guest.py"
arch-chroot "$guest" chown -R lab:lab /home/lab
systemctl --root="$guest" enable sddm systemd-networkd
systemctl --root="$guest" set-default graphical.target
sed -i 's/^MODULES=.*/MODULES=(virtio_pci virtio_blk virtio_net virtio_gpu)/' "$guest/etc/mkinitcpio.conf"
sed -i 's/ autodetect / /g' "$guest/etc/mkinitcpio.conf"
printf 'KEYMAP=us\n' >"$guest/etc/vconsole.conf"
arch-chroot "$guest" mkinitcpio -P
# Terminate only the disposable guest keyring agent, not the host keyring.
arch-chroot "$guest" gpgconf --homedir /etc/pacman.d/gnupg --kill all || true
findmnt -R "$guest" || true
# A simple bind mount should be the only remaining mount before imaging.
if ! umount "$guest"; then
  findmnt -R "$guest" || true
  exit 1
fi
truncate -s 20G "$disk"
mkfs.ext4 -F -d "$guest" "$disk"
python "$rootdir/tests/vm/server.py" "$results" >"$results/server.log" 2>&1 &
server=$!
qemu-system-x86_64 -enable-kvm -machine q35 -cpu host -smp 4 -m 4096 \
  -kernel "$guest/boot/vmlinuz-linux" -initrd "$guest/boot/initramfs-linux.img" \
  -append 'root=/dev/vda rw console=tty0 console=ttyS0' \
  -drive "file=$disk,format=raw,if=virtio" \
  -netdev user,id=network -device virtio-net-pci,netdev=network \
  -device virtio-rng-pci -device qemu-xhci -device usb-tablet \
  -vga virtio -display none -qmp "unix:$qmp,server=on,wait=off" \
  -serial "file:$results/serial.log" -no-reboot >"$results/qemu.log" 2>&1 &
vm=$!
for attempt in $(seq 1 270); do
  for stage in before applied restored; do
    if [[ -f "$results/stage-$stage" && ! -f "$results/ack-$stage" ]]; then
      python - "$qmp" "$results/$stage.ppm" <<'PY'
import json,socket,sys
s=socket.socket(socket.AF_UNIX);s.settimeout(10);s.connect(sys.argv[1]);f=s.makefile('rwb',buffering=0)
assert 'QMP' in json.loads(f.readline())
def call(cmd,args=None):
    value={'execute':cmd}
    if args:value['arguments']=args
    f.write(json.dumps(value).encode()+b'\n')
    while True:
        reply=json.loads(f.readline())
        if 'error' in reply:raise RuntimeError(reply['error'])
        if 'return' in reply:return
call('qmp_capabilities');call('screendump',{'filename':sys.argv[2]})
PY
      magick "$results/$stage.ppm" "$results/$stage.png"
      rm "$results/$stage.ppm"
      printf 'ok\n' >"$results/ack-$stage"
    fi
  done
  if [[ -f "$results/result.json" ]]; then
    cat "$results/result.json"
    python - "$results/result.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]));assert d["ok"] and "REAL_PLASMA_APPLY_PASS" in d["log"] and "REAL_PLASMA_RESTORE_PASS" in d["log"],d
PY
    echo REAL_ARCH_PLASMA_BRANDING_VM_PASS
    exit 0
  fi
  kill -0 "$vm" || { cat "$results/qemu.log";exit 1; }
  sleep 5
done
tail -80 "$results/serial.log" || true
exit 1
