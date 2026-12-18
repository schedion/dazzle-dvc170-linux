# DVC170 capture format and timing

This note records what the current PyUSB capture engine configures and what has been observed in existing Pi captures. Configured values are not a substitute for a controlled recording from a stable analog source.

## Configured capture

The current broadcaster starts the GO7007 with NTSC MPEG-2 video at 720x480, nominal 30000/1001 frames per second, a 4:3 aspect ratio, an 8 Mbit/s target bitrate, and a 15-picture GOP. The encoder firmware is configured for stereo 16-bit audio at 48 kHz.

## Data read from USB

- Video arrives on bulk endpoint `0x86`; audio arrives on bulk endpoint `0x88`.
- PyUSB reads up to 4096 bytes at a time. A USB read is a transport chunk, not a video frame or audio packet boundary.
- The video parser removes GO7007 private stream markers before output. It skips the 12-byte payload after `00 00 01 F5` timestamp markers and skips length-prefixed VBI data after `00 00 01 F6`. It preserves the MPEG start-code stream. It does not currently expose frame boundaries or those timestamp values.
- The resulting video is an MPEG-2 elementary bytestream (`systemstream=false`), not MPEG-TS or a framed-per-frame API. The GO7007 kernel parser likewise documents that hardware does not delimit video frames; it discovers frame boundaries from MPEG start codes. [Kernel parser source](https://codebrowser.dev/linux/linux/drivers/media/usb/go7007/go7007-driver.c.html)
- The audio endpoint is raw interleaved PCM. A Pi WAV sample probes as `pcm_s16le`, 48,000 Hz, 2 channels, 16 bits, 1,536,000 bit/s.

## Timing and frame properties

The current Python parser does not preserve or interpret the private video timestamp records. It emits arbitrary-sized elementary-stream chunks. The live FFmpeg path supplies nominal `30000/1001` video rate and generates mux timing; audio timing comes from its 48 kHz sample count. Thus the current stream has no source PTS/DTS carried from the capture engine.

An existing Pi sample probes as MPEG-2 Main, 720x480, nominal 30000/1001, and `field_order=progressive`. Its paired WAV is 10.026667 seconds, while the raw video contains 268 decoded frames. That is shorter than 10.026667 seconds at 29.97 fps, so this sample does not establish A/V sync or prove how interlaced VHS motion is represented. A controlled source-on recording is still needed before fixing GStreamer timestamps and archival field handling.

## GStreamer input caps to start from

Treat video as a byte stream and let an MPEG video parser find picture boundaries. Candidate caps are:

```text
video/mpeg, mpegversion=2, systemstream=false
audio/x-raw, format=S16LE, layout=interleaved, rate=48000, channels=2
```

The capture owner should timestamp parsed video frames and audio samples against a shared monotonic clock (or first determine whether the GO7007 timestamp payload can be decoded and used). Do not assign one video timestamp per 4096-byte USB read.
