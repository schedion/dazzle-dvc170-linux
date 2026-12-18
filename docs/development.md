# Development

## Build and run

```sh
sudo apt install build-essential python3-usb libusb-1.0-0 ffmpeg firmware-misc-nonfree usbutils
make
python3 -m dazzle.capture /tmp/capture.mpg --duration 10 --no-preview --ntsc
```

Run commands from the repository root so Python resolves the `dazzle` package and the native helper. The native C code ports the GO7007 firmware-image generator and USB video pipe parser; it builds as `dazzle/libdazzle.so` on Linux.

## USB ownership

The userspace program claims interface 0 with PyUSB and detaches a bound kernel driver when possible. Do not run the kernel V4L2 stream and userspace capture concurrently. The included systemd unit resets the DVC170 with `usbreset` before startup and listens before opening the USB device. The TCP server serves one client at a time; after disconnect or a 15 second send timeout, it stops the capture session and returns to `accept()` without restarting the service. It polls ADV7180 lock during capture and sends a looping local clip to both TCP and HDMI while signal is absent, then switches back to the DVC170 when lock returns.

## TCP stream format

The broadcaster reads MPEG elementary video from the GO7007 and PCM 48 kHz stereo audio, then uses FFmpeg to mux MPEG-2/MP2 into MPEG-TS. A Python TCP listener accepts one client on port 5000. VLC/FFprobe can read `tcp://PI_ADDRESS:5000`.

## Project provenance

The HPI transport and startup flow are derived from Linux's GO7007 driver. The userspace architecture and DVC170-specific hardware findings build on [rjadr/dazzle-dvc170-macos](https://github.com/rjadr/dazzle-dvc170-macos), whose GPL-2.0 license is preserved here. New Linux portability and TCP service code is distributed under the same license.
