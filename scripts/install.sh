#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this script with sudo." >&2
    exit 1
fi

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
install_dir=/opt/dvc170-linux

apt-get update
apt-get install -y build-essential python3-usb libusb-1.0-0 ffmpeg usbutils firmware-misc-nonfree

make -C "$project_dir"
systemctl stop dvc170-stream.service 2>/dev/null || true
install -d "$install_dir/dazzle" "$install_dir/native"
cp -R "$project_dir/dazzle/." "$install_dir/dazzle/"
cp -R "$project_dir/native/." "$install_dir/native/"
make -C "$install_dir/native"
install -m 0644 "$project_dir/systemd/dvc170-stream.service" /etc/systemd/system/dvc170-stream.service
install -m 0644 "$project_dir/systemd/dvc170-hdmi-fallback.service" /etc/systemd/system/dvc170-hdmi-fallback.service

if systemctl list-unit-files dvc170-bind.service --no-legend 2>/dev/null | grep -q dvc170-bind.service; then
    systemctl disable --now dvc170-bind.service || true
fi

systemctl daemon-reload
if [ -f "$install_dir/media/fallback.mp4" ]; then
    systemctl enable --now dvc170-hdmi-fallback.service
else
    systemctl enable dvc170-hdmi-fallback.service
fi
systemctl enable --now dvc170-stream.service
