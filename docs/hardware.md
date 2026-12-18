# Hardware findings

## DVC170 board

The tested unit enumerates as USB `2304:021e`, one vendor-specific interface, high-speed USB 2.0, bus-powered. The interface has four bulk endpoints:

| Endpoint | Direction | Role |
| --- | --- | --- |
| `0x02` | OUT | GO7007 firmware/configuration upload |
| `0x84` | IN | HPI interrupt/status words |
| `0x86` | IN | Encoded video stream |
| `0x88` | IN | Audio stream |

This matches the GO7007 EZ-USB transport used by existing Linux code. The DVC170 board has a GO7007SB encoder and an ADV7180 video decoder. The decoder was identified on the GO7007's onboard I2C adapter at 7-bit address `0x21`, IDENT register `0x11` returning `0x1b`.

The userspace driver reports composite on ADV7180 AIN5 (`INSEL 0x04`) and S-Video on AIN1/AIN2 (`INSEL 0x06`). On the Pi, a Toshiba DVD player locked on AIN5 with NTSC-M/J (`INSEL 0x54`, status `0x0f`); VLC displayed the DVD welcome screen. A scan of AIN1–AIN8 found lock only on AIN5 with the yellow RCA source connected. This confirms the composite path for this source, while other sources and long-run capture remain to be tested.

The board also has an audio codec at `0x1a`. The userspace driver initializes it as a write-only WM8731/TLV320AIC23-style codec and configures 48 kHz stereo I2S.

## GO7007 / FX2 sequence

The userspace transport follows the GO7007 HPI operations: reset the encoder/FX2 interface, upload the boot image to endpoint `0x02`, configure the decoder and audio codec through GO7007 I2C, construct the encoder configuration from `go7007tv.bin`, upload it, then read endpoints `0x86` and `0x88`.

The Cypress FX2 GPIO pins 5 and 6 must remain high for GO7007 reset and audio clock behavior. The current userspace code leaves them unchanged.

## Kernel profile mismatch

Forcing this USB ID into the generic Matrix II kernel profile selects an SAA7115 at `0x20`, not the DVC170's ADV7180 at `0x21`. The userspace implementation avoids that incorrect board profile. No kernel driver patch is part of this repository yet.
