# Dazzle DVC170 on Linux

Experimental userspace capture and TCP broadcaster for the Pinnacle Dazzle DVC170 (`2304:021e`). It talks to the GO7007 encoder over libusb/PyUSB and uses the existing Linux GO7007 firmware package. It does not patch or replace the kernel driver.

This is an early hardware bring-up project. On a Raspberry Pi 3B+ running Debian 13, it has booted the encoder with Debian's firmware, captured MPEG-2 video and stereo audio, and delivered both over TCP as MPEG-TS. The ADV7180 has locked to a Toshiba DVD player over NTSC composite, and VLC displayed the DVD player's welcome screen. Other sources and extended capture quality still need testing.

## Hardware and software

- Pinnacle Dazzle DVC170, USB ID `2304:021e`
- Raspberry Pi 3B+ tested, Debian 13 Trixie arm64, Linux `6.18.65+rpt-rpi-v8`
- Composite video uses ADV7180 input AIN5; the tested NTSC input select value is `0x54` (NTSC standard bits plus input `0x04`).
- Tested USB bulk endpoints: OUT `0x02`; IN `0x84` (interrupt/status), `0x86` (video), and `0x88` (audio).

The project is based on the working [DVC170 macOS userspace driver](https://github.com/rjadr/dazzle-dvc170-macos), with Linux support for PyUSB, shared-library loading, and the TCP broadcaster. See [hardware notes](docs/hardware.md), [capture format and timing](docs/capture-format.md), and [development notes](docs/development.md).

## Install on Debian

Enable Debian's `non-free-firmware` repository component, then run:

```sh
git clone https://github.com/schedion/dazzle-dvc170-linux.git
cd dazzle-dvc170-linux
sudo ./scripts/install.sh
```

The installer uses `firmware-misc-nonfree` for `go7007fw.bin` and `go7007tv.bin`; the firmware binaries are not included in this repository. If apt cannot find `firmware-misc-nonfree`, enable the `non-free-firmware` component in the Debian source configuration and run the installer again.

If the Debian boot image does not work with another hardware revision, Pinnacle's legacy [PCLEUSB2x32.exe driver installer](http://cdn.pinnaclesys.com/SupportFiles/Hardware_Installer/PCLEUSB2x32.exe) is an optional reference source for the DVC170-specific boot firmware. It is not downloaded or redistributed here. The tested Pi works with Debian's firmware; extraction notes are available in the [upstream DVC170 userspace project](https://github.com/rjadr/dazzle-dvc170-macos#setup). Do not add extracted firmware or the installer to this repository.

The service opens a TCP listener on port 5000 and waits for a client. Open this URL in VLC on the client:

```text
tcp://PI_ADDRESS:5000
```

The service currently forces NTSC-M, matching the Pi's earlier V4L2 configuration. To use PAL, edit `/etc/systemd/system/dvc170-stream.service` and remove `--ntsc` from `ExecStart`, then run:

```sh
sudo systemctl daemon-reload
sudo systemctl restart dvc170-stream.service
```

The service handles one VLC client at a time. When the client disconnects, it stops the encoder session and returns to listening without requiring a systemd restart. A client that connects but stops reading is disconnected after a 15 second send timeout. The USB device is reset when the service starts.

When the ADV7180 reports no analog signal, the service loops a local fallback clip to the VLC connection and displays it directly on the Pi's HDMI output. When composite signal returns, it switches back to DVC170 capture. The clip is not included in this repository. To use your own file, copy it to `/opt/dvc170-linux/media/fallback.mp4`, then start `dvc170-hdmi-fallback.service`; the stream service uses the same file for VLC when there is no signal. HDMI playback is software-scaled to 1080p at 15 fps; CPU use may be significant on the Pi 3B+.

## Manual capture

After installing dependencies and building the native helper with `make`, capture a short MPEG-2/PCM sample without a display:

```sh
python3 -m dazzle.capture /tmp/capture.mpg --duration 10 --no-preview --ntsc
```

The command also writes `/tmp/capture.mpg.wav` and muxes an MKV when FFmpeg is available. A live capture stream can be started manually with `python3 -m dazzle.stream --ntsc --port 5000`.

## Troubleshooting

- `video decoder: NO SIGNAL`: check that the source is actively playing and its yellow RCA jack is a video/AV **output** connected to the DVC170 composite input. Try `--input svideo` only when using S-Video.
- The HDMI fallback is enabled only when `/opt/dvc170-linux/media/fallback.mp4` exists. It is a local media file and is not distributed with this project.
- No USB device: check `lsusb` for `2304:021e` and use a powered USB hub if the Pi reports undervoltage or USB resets.
- Missing GO7007 firmware: install Debian's `firmware-misc-nonfree` package and confirm `/lib/firmware/go7007/go7007fw.bin` and `go7007tv.bin` exist.
- Kernel driver claims the device: stop/disable any service that writes `2304 021e` to the GO7007 driver's `new_id`. The userspace program attempts to detach a bound kernel interface, but it cannot take over while another process is actively streaming.
- Collect basic system details with `sudo ./scripts/diagnose.sh`.

## Current scope

This repository contains the userspace implementation only. It does not yet contain a DVC170 kernel board profile, DKMS package, or upstream kernel patch. Analog picture capture is confirmed with one Toshiba DVD player; extended stability, other source devices, and audio quality remain unverified.

## License

Project code is GPL-2.0-only; see [LICENSE](LICENSE). GO7007 firmware remains under its separate Micronas terms and is obtained from the Debian firmware package. No Pinnacle Windows installer or Pinnacle-only firmware is redistributed here.
