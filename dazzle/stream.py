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
from .capture import add_device_args, start_device, start_readers


def stream_client(client, args, shutdown):
    """Capture for one client; return after disconnect so the listener can recover."""
    session_stop = threading.Event()
    go = proc = None
    video_out = audio_out = None
    readers = []
    video_bytes = audio_bytes = 0

    def stop_session():
        session_stop.set()
        if proc is not None and proc.poll() is None:
            proc.kill()

    try:
        go = start_device(args)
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
                while not session_stop.is_set():
                    data = proc.stdout.read(65536)
                    if not data:
                        break
                    client.sendall(data)
            except (OSError, socket.timeout) as e:
                print(f'TCP client disconnected or stalled: {e}', file=sys.stderr, flush=True)
            finally:
                session_stop.set()

        threading.Thread(target=forward_stream, daemon=True).start()
        started = time.monotonic()
        while not shutdown.is_set() and not session_stop.is_set():
            if args.duration and time.monotonic() - started >= args.duration:
                break
            if proc.poll() is not None:
                raise RuntimeError(f'ffmpeg exited with status {proc.returncode}')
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
        print(f'client session ended: {e}', file=sys.stderr, flush=True)
    finally:
        stop_session()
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
        for thread in readers:
            thread.join(timeout=5.5)  # USB reads use a 5 second timeout.
        if go:
            try:
                go.write_interrupt(0x0001, 0x0001)
            except Exception as e:
                print(f'encoder stop warning: {e}', file=sys.stderr, flush=True)
            go.close()
        try:
            client.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        client.close()
        print(f'client session ended; captured {video_bytes} video bytes and {audio_bytes} audio bytes', flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    add_device_args(ap)
    ap.add_argument('--host', default='0.0.0.0', help='TCP listen address')
    ap.add_argument('--port', type=int, default=5000, help='TCP listen port')
    ap.add_argument('--duration', type=float, help='optional run time per client in seconds')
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
            client.settimeout(15.0)  # recover from clients that stop reading without closing TCP
            print(f'Client connected from {peer[0]}:{peer[1]}', flush=True)
            stream_client(client, args, shutdown)
            if not shutdown.is_set():
                print(f'Waiting for next VLC client at tcp://PI_ADDRESS:{args.port}', flush=True)
    finally:
        server.close()


if __name__ == '__main__':
    main()
