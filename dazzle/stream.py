"""Stream DVC170 video/audio as MPEG-TS to one TCP client at a time."""
import argparse
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import time

from . import native
from .capture import add_device_args, adv7180_status, start_device, start_readers


def terminate(proc):
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def set_hdmi_fallback(enabled):
    action = 'start' if enabled else 'stop'
    try:
        result = subprocess.run(
            ['systemctl', action, 'dvc170-hdmi-fallback.service'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
        if result.returncode:
            print(f'could not {action} HDMI fallback service', file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f'could not {action} HDMI fallback service: {e}', file=sys.stderr, flush=True)


def run_fallback(client, args, go, shutdown):
    """Send the looping test clip to HDMI and TCP until signal returns."""
    if not os.path.isfile(args.fallback_video):
        raise RuntimeError(f'fallback video not found: {args.fallback_video}')
    rate = '30000/1001' if args.ntsc else '25'
    net_cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'warning', '-re', '-stream_loop', '-1',
        '-i', args.fallback_video, '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo',
        '-map', '0:v:0', '-map', '1:a:0', '-vf',
        'scale=720:480:force_original_aspect_ratio=decrease:flags=fast_bilinear,pad=720:480:(ow-iw)/2:(oh-ih)/2,setsar=8/9',
        '-r', rate, '-c:v', 'mpeg2video', '-b:v', '4M', '-g', '15',
        '-c:a', 'mp2', '-b:a', '128k', '-mpegts_flags', '+resend_headers+initial_discontinuity',
        '-flush_packets', '1', '-f', 'mpegts', 'pipe:1',
    ]
    net = None
    print(f'video decoder: NO SIGNAL; looping fallback on HDMI and TCP ({args.fallback_video})', flush=True)
    set_hdmi_fallback(True)
    try:
        net = subprocess.Popen(net_cmd, stdout=subprocess.PIPE)
        next_probe = time.monotonic() + 1.0
        while not shutdown.is_set():
            data = net.stdout.read1(65536)
            if not data:
                raise RuntimeError(f'fallback ffmpeg exited with status {net.poll()}')
            client.sendall(data)
            if time.monotonic() >= next_probe:
                locked, std = adv7180_status(go)
                if locked:
                    print(f'video decoder: signal returned ({std}); switching to DVC170', flush=True)
                    return True
                next_probe = time.monotonic() + 1.0
    except (BrokenPipeError, ConnectionError, OSError, socket.timeout) as e:
        print(f'fallback client disconnected or stalled: {e}', file=sys.stderr, flush=True)
    finally:
        terminate(net)
    return False


def run_live(client, args, go, shutdown):
    """Send DVC170 capture until signal loss, disconnect, or shutdown."""
    session_stop = threading.Event()
    proc = None
    video_out = audio_out = None
    readers = []
    video_bytes = audio_bytes = 0
    signal_lost = False
    set_hdmi_fallback(False)
    try:
        vq, aq, readers = start_readers(go, args, session_stop)
        parser = native.Parser()
        video_r, video_w = os.pipe()
        audio_r, audio_w = os.pipe()
        rate = '30000/1001' if args.ntsc else '25'
        cmd = [
            'ffmpeg', '-hide_banner', '-loglevel', 'warning', '-fflags', '+genpts',
            '-thread_queue_size', '256', '-probesize', '32', '-analyzeduration', '0',
            '-f', 'mpegvideo', '-framerate', rate, '-i', f'pipe:{video_r}',
            '-thread_queue_size', '256', '-probesize', '32', '-analyzeduration', '0',
            '-f', 's16le', '-ar', '48000', '-ac', '2', '-i', f'pipe:{audio_r}',
            '-c:v', 'copy', '-c:a', 'mp2', '-b:a', '128k',
            '-mpegts_flags', '+resend_headers+initial_discontinuity', '-flush_packets', '1',
            '-f', 'mpegts', 'pipe:1',
        ]
        proc = subprocess.Popen(cmd, pass_fds=(video_r, audio_r), stdout=subprocess.PIPE)
        os.close(video_r)
        os.close(audio_r)
        video_out = os.fdopen(video_w, 'wb', buffering=0)
        audio_out = os.fdopen(audio_w, 'wb', buffering=0)

        def forward_stream():
            try:
                while not session_stop.is_set():
                    data = proc.stdout.read1(65536)
                    if not data:
                        break
                    client.sendall(data)
            except (OSError, socket.timeout) as e:
                print(f'TCP client disconnected or stalled: {e}', file=sys.stderr, flush=True)
            finally:
                session_stop.set()

        threading.Thread(target=forward_stream, daemon=True).start()
        started = time.monotonic()
        next_probe = time.monotonic() + 1.0
        while not shutdown.is_set() and not session_stop.is_set():
            if args.duration and time.monotonic() - started >= args.duration:
                break
            if proc.poll() is not None:
                raise RuntimeError(f'ffmpeg exited with status {proc.returncode}')
            if time.monotonic() >= next_probe:
                locked, std = adv7180_status(go)
                if not locked:
                    print(f'video decoder: signal lost ({std}); switching to fallback', flush=True)
                    signal_lost = True
                    break
                next_probe = time.monotonic() + 1.0
            try:
                chunk = vq.get(timeout=0.05)
                if chunk is None:
                    break
                data = parser.feed(chunk)
                if data:
                    video_out.write(data)
                    video_bytes += len(data)
            except queue.Empty:
                pass
            while True:
                try:
                    chunk = aq.get_nowait()
                except queue.Empty:
                    break
                if chunk is None:
                    break
                audio_out.write(chunk)
                audio_bytes += len(chunk)
    except (BrokenPipeError, ConnectionError, OSError, RuntimeError) as e:
        print(f'live client session ended: {e}', file=sys.stderr, flush=True)
    finally:
        session_stop.set()
        if video_out:
            video_out.close()
        if audio_out:
            audio_out.close()
        terminate(proc)
        for thread in readers:
            thread.join(timeout=5.5)
        print(f'captured {video_bytes} video bytes and {audio_bytes} audio bytes', flush=True)
    return signal_lost


def stream_client(client, args, shutdown):
    while not shutdown.is_set():
        go = None
        try:
            go = start_device(args)
            locked, _ = adv7180_status(go)
            if locked:
                signal_lost = run_live(client, args, go, shutdown)
                if not signal_lost:
                    return
            else:
                signal_returned = run_fallback(client, args, go, shutdown)
                if not signal_returned:
                    return
        except (OSError, RuntimeError, socket.timeout) as e:
            print(f'client session ended: {e}', file=sys.stderr, flush=True)
            return
        finally:
            if go:
                if not shutdown.is_set():
                    try:
                        locked, _ = adv7180_status(go)
                        if not locked:
                            set_hdmi_fallback(True)
                    except Exception as e:
                        print(f'HDMI fallback signal check warning: {e}', file=sys.stderr, flush=True)
                try:
                    go.write_interrupt(0x0001, 0x0001)
                except Exception as e:
                    print(f'encoder stop warning: {e}', file=sys.stderr, flush=True)
                go.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    add_device_args(ap)
    ap.add_argument('--host', default='0.0.0.0', help='TCP listen address')
    ap.add_argument('--port', type=int, default=5000, help='TCP listen port')
    ap.add_argument('--duration', type=float, help='optional run time per client in seconds')
    ap.add_argument('--fallback-video', default='/opt/dvc170-linux/media/fallback.mp4',
                    help='looping file for HDMI and TCP when the analog input has no signal')
    args = ap.parse_args()
    if args.format not in ('mpeg1', 'mpeg2'):
        ap.error('live TCP streaming currently supports MPEG-1 or MPEG-2 video')
    if args.no_audio:
        ap.error('live streaming currently expects the DVC170 audio input')

    shutdown = threading.Event()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((args.host, args.port))
    server.listen(4)
    server.settimeout(1.0)

    def request_stop(*_):
        shutdown.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    print(f'Waiting for VLC at tcp://PI_ADDRESS:{args.port}', flush=True)
    try:
        while not shutdown.is_set():
            try:
                client, peer = server.accept()
            except socket.timeout:
                continue
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            client.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            client.settimeout(15.0)
            print(f'Client connected from {peer[0]}:{peer[1]}', flush=True)
            stream_client(client, args, shutdown)
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            client.close()
            if not shutdown.is_set():
                print(f'Waiting for next VLC client at tcp://PI_ADDRESS:{args.port}', flush=True)
    finally:
        server.close()


if __name__ == '__main__':
    main()
