# Firmware

No firmware binaries are bundled here. Install Debian's `firmware-misc-nonfree` package from the `non-free-firmware` repository component. The tested package provides:

- `/lib/firmware/go7007/go7007fw.bin` — encoder boot image
- `/lib/firmware/go7007/go7007tv.bin` — GO7007 encoder templates used to generate the runtime configuration

On the tested Debian 13 arm64 package, these SHA-256 hashes were observed:

```text
3099a74ec78dd2eb96be2e4309a534754a021536bf7e8ec11125051db87e652e  go7007fw.bin
071e95d7b2a0c480652c00c38677dc03a58bcb3cd90e4625a1dd428010f6b31c  go7007tv.bin
```

Package versions may change these hashes. Debian's `/usr/share/doc/firmware-misc-nonfree/copyright` documents the Micronas firmware terms. The firmware may be redistributed only with its license document, and the license prohibits modifying, tampering with, or reverse engineering the firmware. This repository avoids redistributing it.

The Pinnacle `go7007fw.bin` extracted from `PCLEUSB2x32.exe` is a different build and is not required by the tested Debian 13 configuration. It did work in initial bring-up, but it is not included here. If another hardware revision needs it, Pinnacle's legacy [PCLEUSB2x32.exe installer](http://cdn.pinnaclesys.com/SupportFiles/Hardware_Installer/PCLEUSB2x32.exe) is referenced as an optional source; extraction notes are in the [upstream DVC170 userspace project](https://github.com/rjadr/dazzle-dvc170-macos#setup). The runtime accepts a locally extracted boot image through `GO7007_BOOT_FIRMWARE=/path/to/go7007fw.bin`. Never commit the installer or extracted Pinnacle firmware to this repository.
