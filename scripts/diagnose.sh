#!/bin/sh
set -u

echo '=== OS / kernel ==='
cat /etc/os-release 2>/dev/null || true
uname -a

echo '=== USB device/tree ==='
lsusb -d 2304:021e 2>/dev/null || true
lsusb -t 2>/dev/null || true

echo '=== Firmware package/files ==='
dpkg-query -W -f='${Status} ${Version}\n' firmware-misc-nonfree 2>/dev/null || true
ls -lh /lib/firmware/go7007/go7007fw.bin /lib/firmware/go7007/go7007tv.bin 2>/dev/null || true
sha256sum /lib/firmware/go7007/go7007fw.bin /lib/firmware/go7007/go7007tv.bin 2>/dev/null || true

echo '=== Stream service ==='
systemctl status dvc170-stream.service --no-pager -l 2>/dev/null || true
ss -ltnp 'sport = :5000' 2>/dev/null || true

echo '=== Recent kernel log ==='
dmesg | tail -n 40
