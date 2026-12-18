"""Stream DVC170 video/audio as MPEG-TS to one TCP client."""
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
from .capture import add_device_args, start_device, start_readers


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    add_device_args(ap)
    ap.add_argument('--host', default='0.0.0.0', help='TCP listen address')
    ap.add_argument('--port', type=int, default=5000, help='TCP listen port')
    ap.add_argument('--duration', type=float, help='optional run time in seconds')
    args = ap.parse_args()
    if args.format not in ('mpeg1', 'mpeg2'):
        ap.error('live TCP streaming currently supports MPEG-1 or MPEG-2 video')
    if args.no_audio:
        ap.error('live streaming currently expects the DVC170 audio input')

    stop = threading.Event()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((args.host, args.port))
    server.listen(1)
    server.settimeout(1.0)
    print(f'Waiting for VLC at tcp://PI_ADDRESS:{args.port}', flush=True)

    client = None
    go = None
    proc = None
    video_out = audio_out = None
    threads = []
    video_bytes = audio_bytes = 0

    def request_stop(*_):
        stop.set()
        if proc is not None and proc.poll() is None:
            proc.kill()
        if client is not None:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    try:
        while not stop.is_set():
            try:
                client, peer = server.accept()
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                print(f'Client connected from {peer[0]}:{peer[1]}', flush=True)
                break
            except socket.timeout:
                continue
        if client is None:
            return

        go = start_device(args)
        vq, aq, threads = start_readers(go, args, stop)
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
            '-mpegts_flags', '+resend_headers', '-flush_packets', '1',
            '-f', 'mpegts', 'pipe:1',
        ]
        proc = subprocess.Popen(cmd, pass_fds=(video_r, audio_r), stdout=subprocess.PIPE)
        os.close(video_r)
        os.close(audio_r)
        video_out = os.fdopen(video_w, 'wb', buffering=0)
        audio_out = os.fdopen(audio_w, 'wb', buffering=0)

        def forward_stream():
            try:
                while True:
                    data = proc.stdout.read(65536)
                    if not data:
                        break
                    client.sendall(data)
            except OSError as e:
                print(f'TCP client disconnected: {e}', file=sys.stderr, flush=True)
            finally:
                stop.set()

        forwarder = threading.Thread(target=forward_stream, daemon=True)
        forwarder.start()
        started = time.monotonic()
        while not stop.is_set():
            if args.duration and time.monotonic() - started >= args.duration:
                break
            if proc.poll() is not None:
                raise RuntimeError(f'ffmpeg exited with status {proc.returncode}')
            try:
                chunk = vq.get(timeout=0.05)
                if chunk is None:
                    stop.set()
                    break
                data = parser.feed(chunk)
                if data:
                    video_out.write(data)
                    video_bytes += len(data)
            except queue.Empty:
                pass
            while not aq.empty():
                chunk = aq.get_nowait()
                if chunk is None:
                    stop.set()
                    break
                audio_out.write(chunk)
                audio_bytes += len(chunk)
    except (BrokenPipeError, ConnectionError, OSError, RuntimeError) as e:
        print(f'stream ended: {e}', file=sys.stderr, flush=True)
    finally:
        stop.set()
        if video_out:
            video_out.close()
        if audio_out:
            audio_out.close()
        if proc:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        for thread in threads:
            thread.join(timeout=1)
        if go:
            try:
                go.write_interrupt(0x0001, 0x0001)
            except Exception as e:
                print(f'encoder stop warning: {e}', file=sys.stderr)
            go.close()
        if client:
            client.close()
        server.close()
        if go:
            print(f'captured {video_bytes} video bytes and {audio_bytes} audio bytes', flush=True)


if __name__ == '__main__':
    main()
