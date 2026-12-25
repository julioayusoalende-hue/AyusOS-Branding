#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Executed only in a disposable, privileged CI container. Creates a plain Arch VM.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && $(id -u) == 0 ]]
test -c /dev/kvm
rootdir="$PWD"
distro=${DISTRO:-arch}
case "$distro" in arch|cachyos|endeavouros|manjaro) ;; *) exit 2;; esac
package="$rootdir/lab-package/ayusos-branding-0.1.1-1-any.pkg.tar.zst"
printf '%s  %s\n' 84f6cffe8e4cca195cae59f07f6f169413856b526dac94448355b46df472efe3 "$package" | sha256sum --strict -c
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
# Derivative root files are extracted from their authentic, verified release ISO.
# The separate guest disk and test login are fixtures, not a Calamares installation.
# No repo identities are fabricated; never copy Arch's repos into a derivative.
kernel=linux
kernel_file=vmlinuz-linux
initrd_file=initramfs-linux.img
if [[ "$distro" == arch ]]; then
  mount --bind "$guest" "$guest"
  pacstrap -K -c -P "$guest" base linux plasma-desktop plasma-workspace sddm xorg-server mesa noto-fonts papirus-icon-theme pyside6 python curl konsole
  test -r "$guest/etc/pacman.conf"
  sed -i '/^DisableSandboxNetwork$/d' "$guest/etc/pacman.conf"
else
  iso=/tmp/branding-"$distro".iso
  case "$distro" in
    cachyos)
      url=https://build.cachyos.org/ISO/desktop/261123/cachyos-desktop-linux-261123.iso
      expected=bb9d4c4091ef6445e78f1a67052d9d3f22bdff2608f3b2e226bac99bb0b708ec
      algorithm=sha256sum
      kernel=linux-cachyos
      kernel_file=vmlinuz-linux-cachyos
      initrd_file=initramfs-linux-cachyos.img
      ;;
    endeavouros)
      url=https://mirror.accum.se/mirror/endeavouros/iso/EndeavourOS_Titan-Nova-2026.08.15.iso
      expected=3f83bd745e9d5d518bdf6fc9a24092fb5347da449a6e109c6572bf999097b8b548c4cf1848fdfb3c7c2823f558c3f5b51a127060d9c5b81b9ad89b4041bee7fa
      algorithm=sha512sum
      ;;
    manjaro)
      url=https://download.manjaro.org/kde/27.1/manjaro-kde-27.1-minimal-261217-linux73.iso
      algorithm=sha256sum
      curl -fL --retry 2 --max-time 60 "$url.sha256" -o "$results/official-checksum"
      expected=$(grep -Eo '[a-fA-F0-9]{64}' "$results/official-checksum" | head -n1)
      [[ "$expected" =~ ^[a-fA-F0-9]{64}$ ]]
      kernel=linux73
      kernel_file=vmlinuz-7.3-x86_64
      initrd_file=initramfs-7.3-x86_64.img
      ;;
  esac
  printf '%s\n' "$url" > "$results/iso-source"
  curl -fL --http1.1 --retry 2 --retry-all-errors --connect-timeout 30 --max-time 1200 "$url" -o "$iso"
  printf '%s  %s\n' "$expected" "$iso" | "$algorithm" --strict -c
  bsdtar -tf "$iso" > "$results/iso-files.txt"
  extract=$(mktemp -d /tmp/branding-iso.XXXXXX)
  if [[ "$distro" == manjaro ]]; then
    for layer in rootfs desktopfs mhwdfs; do
      mapfile -t matches < <(grep -E "(^|/)${layer}\\.sfs$" "$results/iso-files.txt")
      if [[ "$layer" == mhwdfs && ${#matches[@]} == 0 ]]; then continue; fi
      [[ ${#matches[@]} == 1 ]]
      bsdtar -xf "$iso" -C "$extract" "${matches[0]}"
      unsquashfs -f -d "$guest" "$extract/${matches[0]}"
      rm "$extract/${matches[0]}"
    done
  else
    mapfile -t images < <(grep -E '(^|/)airootfs\.(sfs|erofs|squashfs)$' "$results/iso-files.txt")
    [[ ${#images[@]} == 1 ]]
    bsdtar -xf "$iso" -C "$extract" "${images[0]}"
    image="$extract/${images[0]}"
    if [[ "$image" == *.erofs ]]; then
      fsck.erofs --extract="$guest" "$image"
    else
      unsquashfs -f -d "$guest" "$image"
    fi
    rm "$image"
  fi
  rm "$iso"
  mount --bind "$guest" "$guest"
  test -r "$guest/etc/pacman.conf"
  # Verify the authentic distro ID and package sources in the extracted root.
  arch-chroot "$guest" cat /etc/os-release | tee "$results/os-release-before"
  grep -E '^ID="?'"$distro"'"?$' "$results/os-release-before"
  arch-chroot "$guest" pacman-conf --repo-list | tee "$results/guest-repositories"
  # The official Manjaro ISO is on stable; refresh its disposable guest mirrorlist
  # using the distro's own tool after the default entry returned 404.
  if [[ "$distro" == manjaro ]]; then
    arch-chroot "$guest" pacman-mirrors --get-branch | tee "$results/manjaro-branch"
    grep -Fxq stable "$results/manjaro-branch"
    arch-chroot "$guest" pacman-mirrors --fasttrack 5
  fi
  # A live image creates its keyring and mirror lists during boot. Initialize
  # only from the official keyring files contained in the verified image.
  if [[ "$distro" == cachyos || "$distro" == endeavouros || "$distro" == manjaro ]]; then
    arch-chroot "$guest" ls /usr/share/pacman/keyrings
    arch-chroot "$guest" pacman-key --init
    arch-chroot "$guest" pacman-key --populate archlinux "$distro"
  fi
  if [[ "$distro" == endeavouros ]]; then
    install -d -o 65534 -g 65534 -m700 "$guest/opt/ayusos-vm-lab/mirrors"
    arch-chroot "$guest" runuser -u nobody -- env HOME=/opt/ayusos-vm-lab/mirrors timeout 180 rate-mirrors --save /opt/ayusos-vm-lab/mirrors/arch-mirrorlist --disable-comments-in-file arch --max-delay=21600
    arch-chroot "$guest" runuser -u nobody -- env HOME=/opt/ayusos-vm-lab/mirrors timeout 180 rate-mirrors --save /opt/ayusos-vm-lab/mirrors/eos-mirrorlist --disable-comments-in-file endeavouros
    grep -Eq '^Server[[:space:]]*=' "$guest/opt/ayusos-vm-lab/mirrors/arch-mirrorlist"
    grep -Eq '^Server[[:space:]]*=' "$guest/opt/ayusos-vm-lab/mirrors/eos-mirrorlist"
    install -m644 "$guest/opt/ayusos-vm-lab/mirrors/arch-mirrorlist" "$guest/etc/pacman.d/mirrorlist"
    install -m644 "$guest/opt/ayusos-vm-lab/mirrors/eos-mirrorlist" "$guest/etc/pacman.d/endeavouros-mirrorlist"
  fi
  # The old EndeavourOS ISO contains Plasma 6.7's X11 session, which conflicts
  # with the current Plasma 6.8 Wayland desktop. Remove just this obsolete
  # session package from the disposable guest before its full upgrade.
  if [[ "$distro" == endeavouros ]] && arch-chroot "$guest" pacman -Q plasma-x11-session >/dev/null 2>&1; then
    arch-chroot "$guest" pacman -R --noconfirm plasma-x11-session
  fi
  # Install prerequisites from the derivative's own verified repositories.
  arch-chroot "$guest" pacman -Syu --noconfirm --needed "$kernel" mkinitcpio pyside6 papirus-icon-theme sddm xorg-server mesa noto-fonts python curl konsole
  # Live roots may not retain /boot images. Reinstall their own kernel.
  arch-chroot "$guest" pacman -S --noconfirm "$kernel"
fi
test -r "$guest/etc/pacman.conf"
test -f "$guest/usr/bin/pacman"
arch-chroot "$guest" pacman --version
install -Dm644 "$package" "$guest/opt/ayusos-vm-lab/ayusos-branding.pkg.tar.zst"
# arch-chroot temporarily mounts a fresh tmpfs over /tmp; keep payload under /opt.
arch-chroot "$guest" test -r /opt/ayusos-vm-lab/ayusos-branding.pkg.tar.zst
arch-chroot "$guest" pacman -U --noconfirm /opt/ayusos-vm-lab/ayusos-branding.pkg.tar.zst
arch-chroot "$guest" pacman -Qkk ayusos-branding
arch-chroot "$guest" useradd -m -G video,render,users -s /bin/bash lab
# A disposable VM account, not any existing person's password.
printf 'lab:branding-test-only\n' | arch-chroot "$guest" chpasswd
printf 'disposable-ci-vm:%s\n' "$distro" >"$guest/etc/ayusos-branding-lab"
printf 'branding-lab\n' >"$guest/etc/hostname"
# Initialize the disposable image offline; Manjaro's extracted live root
# otherwise pauses at systemd-firstboot's interactive timezone prompt.
arch-chroot "$guest" systemd-firstboot --locale=C.UTF-8 --keymap=us --timezone=UTC --hostname=branding-lab
# Pre-existing root credentials are not modified; this VM uses only lab.

printf '/dev/vda / ext4 defaults 0 1\n' >"$guest/etc/fstab"
mkdir -p "$guest/etc/systemd/network" "$guest/etc/sddm.conf.d" "$guest/home/lab/.config/autostart" "$guest/opt/ayusos-vm-lab"
cat >"$guest/etc/systemd/network/20-wired.network" <<'EOF'
[Match]
Name=en* eth*
[Network]
DHCP=yes
EOF
test -f "$guest/usr/share/wayland-sessions/plasma.desktop"
# Use the highest-priority SDDM config in this disposable guest only.
cat >"$guest/etc/sddm.conf" <<'EOF'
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
systemctl --root="$guest" enable --force sddm
if [[ -f "$guest/usr/lib/systemd/system/NetworkManager.service" ]]; then
  systemctl --root="$guest" enable NetworkManager
else
  systemctl --root="$guest" enable systemd-networkd
fi
systemctl --root="$guest" set-default graphical.target
sed -i 's/^MODULES=.*/MODULES=(virtio_pci virtio_blk virtio_net virtio_gpu)/' "$guest/etc/mkinitcpio.conf"
sed -i 's/ autodetect / /g' "$guest/etc/mkinitcpio.conf"
printf 'KEYMAP=us\n' >"$guest/etc/vconsole.conf"
# Build an initramfs for the extracted guest's ext4 disk, not the live ISO.
# The explicit -c deliberately ignores the live image's archiso.conf drop-in
# which otherwise attempts to mount nonexistent installation media.
cat >"$guest/opt/ayusos-vm-lab/mkinitcpio.conf" <<'EOF'
MODULES=(virtio_pci virtio_blk virtio_net virtio_gpu ext4)
BINARIES=()
FILES=()
HOOKS=(base udev modconf block filesystems keyboard fsck)
COMPRESSION="zstd"
EOF
arch-chroot "$guest" mkinitcpio -c /opt/ayusos-vm-lab/mkinitcpio.conf -k "/boot/$kernel_file" -g "/boot/$initrd_file"
arch-chroot "$guest" lsinitcpio -c "/boot/$initrd_file" | tee "$results/guest-initramfs-config"
grep -q 'HOOKS=(base udev modconf block filesystems keyboard fsck)' "$results/guest-initramfs-config"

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
  -kernel "$guest/boot/$kernel_file" -initrd "$guest/boot/$initrd_file" \
  -append 'root=/dev/vda rw console=tty0 console=ttyS0 systemd.firstboot=no' \
  -drive "file=$disk,format=raw,if=virtio" \
  -netdev user,id=network -device virtio-net-pci,netdev=network \
  -device virtio-rng-pci -device qemu-xhci -device usb-tablet \
  -vga virtio -display none -qmp "unix:$qmp,server=on,wait=off" \
  -serial "file:$results/serial.log" -no-reboot >"$results/qemu.log" 2>&1 &
vm=$!
for attempt in $(seq 1 270); do
  for stage in before applied restored recovered; do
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
if d.get("distro")=="arch": assert "REAL_PLASMA_INTERRUPTION_RECOVERY_PASS" in d["log"],d
PY
    echo "REAL_BRANDING_VM_PASS:$distro"
    exit 0
  fi
  kill -0 "$vm" || { cat "$results/qemu.log";exit 1; }
  sleep 5
done
tail -80 "$results/serial.log" || true
exit 1
