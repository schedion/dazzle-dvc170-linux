# Dazzle DVC170 on Linux

Experimental userspace capture and TCP broadcaster for the Pinnacle Dazzle DVC170 (`2304:021e`). It talks to the GO7007 encoder over libusb/PyUSB and uses the existing Linux GO7007 firmware package. It does not patch or replace the kernel driver.

This is an early hardware bring-up project. On a Raspberry Pi 3B+ running Debian 13, it has booted the encoder with Debian's firmware, captured MPEG-2 video and stereo audio, and delivered both over TCP as MPEG-TS. The video decoder still reported `NO SIGNAL` during testing, so successful analog picture capture has not yet been confirmed.

## Hardware and software

- Pinnacle Dazzle DVC170, USB ID `2304:021e`
- Raspberry Pi 3B+ tested, Debian 13 Trixie arm64, Linux `6.18.65+rpt-rpi-v8`
- Composite video is believed to use ADV7180 input AIN5; the tested input select value is `0x04`.
- Tested USB bulk endpoints: OUT `0x02`; IN `0x84` (interrupt/status), `0x86` (video), and `0x88` (audio).

The project is based on the working [DVC170 macOS userspace driver](https://github.com/rjadr/dazzle-dvc170-macos), with Linux support for PyUSB, shared-library loading, and the TCP broadcaster. See [hardware notes](docs/hardware.md) and [development notes](docs/development.md).

## Install on Debian

Enable Debian's `non-free-firmware` repository component, then run:

```sh
git clone https://github.com/schedion/dazzle-dvc170-linux.git
cd dazzle-dvc170-linux
sudo ./scripts/install.sh
```

The installer uses `firmware-misc-nonfree` for `go7007fw.bin` and `go7007tv.bin`; the firmware binaries are not included in this repository. If apt cannot find `firmware-misc-nonfree`, enable the `non-free-firmware` component in the Debian source configuration and run the installer again.

If the Debian boot image does not work with another hardware revision, Pinnacle's legacy [PCLEUSB2x32.exe driver installer](http://cdn.pinnaclesys.com/SupportFiles/Hardware_Installer/PCLEUSB2x32.exe) is an optional reference source for the DVC170-specific boot firmware. It is not downloaded or redistributed here. The tested Pi works with Debian's firmware; extraction notes are available in the [upstream DVC170 userspace project](https://github.com/rjadr/dazzle-dvc170-macos#setup). Do not add extracted firmware or the installer to this repository.

The service opens a TCP listener on port 5000 and waits for one client. Open this URL in VLC on the client:

```text
tcp://PI_ADDRESS:5000
```

The service currently forces NTSC-M, matching the Pi's earlier V4L2 configuration. To use PAL, edit `/etc/systemd/system/dvc170-stream.service` and remove `--ntsc` from `ExecStart`, then run:

```sh
sudo systemctl daemon-reload
sudo systemctl restart dvc170-stream.service
```

The service resets the USB device on startup and after each client disconnect. Only one VLC client can connect at a time.

## Manual capture

After installing dependencies and building the native helper with `make`, capture a short MPEG-2/PCM sample without a display:

```sh
python3 -m dazzle.capture /tmp/capture.mpg --duration 10 --no-preview --ntsc
```

The command also writes `/tmp/capture.mpg.wav` and muxes an MKV when FFmpeg is available. A live capture stream can be started manually with `python3 -m dazzle.stream --ntsc --port 5000`.

## Troubleshooting

- `video decoder: NO SIGNAL`: check that the source is actively playing and its yellow RCA jack is a video/AV **output** connected to the DVC170 composite input. Try `--input svideo` only when using S-Video.
- No USB device: check `lsusb` for `2304:021e` and use a powered USB hub if the Pi reports undervoltage or USB resets.
- Missing GO7007 firmware: install Debian's `firmware-misc-nonfree` package and confirm `/lib/firmware/go7007/go7007fw.bin` and `go7007tv.bin` exist.
- Kernel driver claims the device: stop/disable any service that writes `2304 021e` to the GO7007 driver's `new_id`. The userspace program attempts to detach a bound kernel interface, but it cannot take over while another process is actively streaming.
- Collect basic system details with `sudo ./scripts/diagnose.sh`.

## Current scope

This repository contains the userspace implementation only. It does not yet contain a DVC170 kernel board profile, DKMS package, upstream kernel patch, or verified analog picture/audio quality report. The blue/no-signal output observed so far proves the network transport works, not that the analog source is locked.

## License

Project code is GPL-2.0-only; see [LICENSE](LICENSE). GO7007 firmware remains under its separate Micronas terms and is obtained from the Debian firmware package. No Pinnacle Windows installer or Pinnacle-only firmware is redistributed here.
