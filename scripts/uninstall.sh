#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this script with sudo." >&2
    exit 1
fi

systemctl disable --now dvc170-stream.service || true
systemctl disable --now dvc170-hdmi-fallback.service || true
rm -f /etc/systemd/system/dvc170-stream.service
rm -f /etc/systemd/system/dvc170-hdmi-fallback.service
systemctl daemon-reload
rm -rf /opt/dvc170-linux

echo "Removed the DVC170 userspace broadcaster. Firmware-misc-nonfree and system tools were left installed."
