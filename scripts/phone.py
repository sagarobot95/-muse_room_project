"""The iPhone as the camera: receives what the Blackmagic Camera app streams (SRT) and hands it to camera.py as JPEG pictures.

It is a program of its own, in its own container, because it listens to the network. The app does not send the passphrase of its settings file (3.6, 2026-12-27), so there is no
encryption: instead only the iPhone at the other end of the cable is let in, by its address in the network of its Personal Hotspot. ffmpeg only hears what passes that gate.
config/phone has the settings file for the app, the socket where camera.py gets the pictures, and state.json, which is only written while pictures arrive.

usage: phone.py                       receives, all the time
       phone.py --settings <name=address>...    writes the settings file for the app
       phone.py --hand                gives the settings file to the phone's browser, for 15 minutes
"""
import http.server
import json
import os
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from xml.sax.saxutils import escape

FOLDER = os.environ.get("MUSE_PHONE", "/work/config/phone")
PORT, HAND, INSIDE = 9710, 9711, 9700
IPHONE = "172.20.10.1"          # what every iPhone calls itself in the network of its Personal Hotspot
LATENCY = 60                    # ms that lost packets may take to arrive again. Over a cable nothing gets lost
HEAD = struct.Struct("<Id")     # length of the picture, and when it arrived (monotonic)


class Gate:
    """Passes packets between the iPhone and ffmpeg, and drops everybody else's."""

    def __init__(self, port=PORT, inside=INSIDE, friend=IPHONE):
        self.friend, self.inside, self.lines, self.refused = friend, inside, {}, set()
        self.s = self.open()
        self.s.bind(("0.0.0.0", port))
        threading.Thread(target=self.run, daemon=True).start()

    def open(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
        s.setblocking(False)
        return s

    def line(self, sender):
        """One way to ffmpeg for every connection of the phone. Old ones are closed."""
        if sender not in self.lines:
            while len(self.lines) > 3:
                self.lines.pop(next(iter(self.lines))).close()
            self.lines[sender] = self.open()
            self.lines[sender].connect(("127.0.0.1", self.inside))
        return self.lines[sender]

    def run(self):
        while True:
            for s in select.select([self.s, *self.lines.values()], [], [])[0]:
                try:
                    for _ in range(64):
                        if s is self.s:
                            data, sender = s.recvfrom(2048)
                            if sender[0] == self.friend:
                                self.line(sender).send(data)
                            elif sender[0] not in self.refused and len(self.refused) < 20:
                                self.refused.add(sender[0])
                                print("refused, not the iPhone on the cable:", sender[0], flush=True)
                        else:
                            data = s.recv(2048)
                            self.s.sendto(data, next(k for k, v in self.lines.items() if v is s))
                except (OSError, StopIteration, ValueError):        # nothing more to read, or ffmpeg is not listening at this moment
                    pass


def settings(servers):
    """The file that Blackmagic Camera imports. The pictures only travel through a cable, so they are hardly compressed."""
    places = "".join(f"<server><name>{escape(n)}</name><url>srt://{escape(a)}:{PORT}</url></server>" for n, a in servers)
    sizes = "".join(f'<config resolution="{size}" fps="{fps}"><bitrate>{rate}</bitrate><audio-bitrate>256000</audio-bitrate><keyframe-interval>1</keyframe-interval></config>'
                    for size, fps, rate in (("HD", 30, 40000000), ("HD", 60, 60000000), ("720p", 30, 20000000), ("720p", 60, 30000000)))
    return f"""<?xml version="1.0" encoding="UTF-8" ?>
<streaming><service><name>Muse Room</name><servers>{places}</servers><profiles><profile><name>Muse Room</name><low-latency/>{sizes}</profile></profiles></service></streaming>
"""


def command(port=INSIDE):
    return ["ffmpeg", "-hide_banner", "-nostats", "-loglevel", "info", "-fflags", "nobuffer", "-flags", "low_delay", "-analyzeduration", "500000", "-probesize", "5000000", "-threads", "1",
            "-f", "mpegts", "-mode", "listener", "-latency", str(LATENCY * 1000), "-timeout", "2000000", "-listen_timeout", "-1", "-i", f"srt://127.0.0.1:{port}",
            "-map", "0:v:0", "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease:flags=bicubic:out_range=pc:out_color_matrix=bt601,format=yuvj420p,pad=1920:1080:-1:-1",
            "-c:v", "mjpeg", "-threads", "2", "-q:v", "2", "-fps_mode", "passthrough", "-flush_packets", "1", "-f", "mpjpeg", "-"]


class Door:
    """Everybody who connects to the socket gets every picture. Who cannot keep up is let go, and connects again."""

    def __init__(self):
        self.guests, self.path = [], FOLDER + "/pictures"
        if os.path.exists(self.path):
            os.remove(self.path)
        self.s = socket.socket(socket.AF_UNIX)
        self.s.bind(self.path)
        self.s.listen()
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            guest = self.s.accept()[0]
            guest.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8 << 20)
            guest.settimeout(1)
            self.guests.append(guest)

    def give(self, picture, when):
        for guest in list(self.guests):
            try:
                guest.sendall(HEAD.pack(len(picture), when) + picture)
            except OSError:
                self.guests.remove(guest)
                guest.close()


def pictures(pipe):
    """The JPEG pictures in what ffmpeg writes."""
    left = b""
    while True:
        while not (m := re.search(rb"Content-length: (\d+)\r\n\r\n", left[:400], re.I)) or len(left) < m.end() + int(m[1]):
            part = pipe.read(1 << 20)
            if not part:
                return
            left += part
        end = m.end() + int(m[1])
        yield left[m.end():end]
        left = left[end:]


def note(what):
    with open(FOLDER + "/state.json.tmp", "w") as f:
        json.dump(what, f)
    os.replace(FOLDER + "/state.json.tmp", FOLDER + "/state.json")


def receive(door, port=INSIDE):
    p = subprocess.Popen(command(port), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    about = {}

    def listen():
        for line in p.stderr:
            line = line.decode(errors="replace").strip()
            if (m := re.search(r"Stream #0.*Video: (.*)", line)) and not about:
                about["video"] = m[1][:200]
                if size := re.search(r"\b(\d{3,4})x(\d{3,4})\b", m[1]):
                    about["lines"] = min(int(size[1]), int(size[2]))
                print("the phone sends", m[1][:200], flush=True)
            elif re.search(r"error|fail|reject|invalid", line, re.I):
                print("ffmpeg:", line[:300], flush=True)
    threading.Thread(target=listen, daemon=True).start()
    told = count = 0
    try:
        for picture in pictures(p.stdout):
            now = time.monotonic()
            door.give(picture, now)
            count += 1
            if now - told > 1:
                note(about)
                told = now
    finally:
        p.kill()
        p.wait()
        if os.path.exists(FOLDER + "/state.json"):          # no camera any more, at once
            os.remove(FOLDER + "/state.json")
    if count:
        print(f"the phone stopped after {count} pictures", flush=True)


def hand():
    with open(FOLDER + "/muse-room.xml", "rb") as f:
        data = f.read()

    class Give(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.path != "/":
                return self.send_error(404)
            self.send_response(200)
            for k, v in (("Content-Type", "application/octet-stream"), ("Content-Disposition", 'attachment; filename="muse-room.xml"'), ("Content-Length", str(len(data))), ("Cache-Control", "no-store")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
            print("the phone has fetched the settings file", flush=True)
    server = http.server.ThreadingHTTPServer(("0.0.0.0", HAND), Give)
    threading.Timer(900, server.shutdown).start()
    server.serve_forever()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    if sys.argv[1:2] == ["--settings"]:
        with open(os.open(FOLDER + "/muse-room.xml", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(settings([a.split("=", 1) for a in sys.argv[2:]]))
    elif sys.argv[1:] == ["--hand"]:
        hand()
    elif sys.argv[1:] == ["--check"]:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(FOLDER + "/pictures")
    else:
        door, gate = Door(), Gate()
        print("waiting for the phone", flush=True)
        while True:
            receive(door)
            time.sleep(.5)
