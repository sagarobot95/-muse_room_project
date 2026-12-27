"""Live view of the camera with LUTs: http://127.0.0.1:8771, also shown on the control page. Reads the Cam Link 4K only while somebody watches or a take
is recorded: then it also keeps every picture, see video.py, and shows it again for the page.

The camera sends S-Log video. The Cam Link's MJPEG mode stretches it from video levels (16-235) to 0-255 and drops nothing; raw 4K loses frames
on this laptop (PROGRESS.md, 2026-12-26). LUTs expect the levels before that stretch, so camera.html undoes it. The look itself: look.py.

Instead of it an iPhone can be the camera: phone.py receives its stream and hands over the same kind of JPEG.
"""
import fcntl
import glob
import json
import mmap
import os
import queue
import re
import select
import signal
import socket
import struct
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

import look
import video
import webcam
from look import lut_files, read_cube

PORT = 8771
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
PAGE = "/work/scripts/camera.html"
TAKES = "/work/recordings"
NAME = "Cam Link"               # only this device is ever opened, never the laptop's own camera
STREAM = "/work/config/phone/pictures"            # phone.py: what the Blackmagic Camera app of the iPhone sends
VIDEOS = "/sys/class/video4linux"
WIDTH, HEIGHT, FPS = 1920, 1080, 30


def ioc(direction, number, size):
    return direction << 30 | size << 16 | ord("V") << 8 | number


def find_device():
    """The iPhone while it streams, otherwise the Cam Link, or None."""
    if streams():
        return STREAM
    for path in sorted(glob.glob(VIDEOS + "/video*"), key=lambda p: int(re.sub(r"\D", "", p.rsplit("/", 1)[1]))):
        try:
            with open(path + "/name") as f:
                if NAME in f.read():
                    return "/dev/" + os.path.basename(path)     # the first one has the picture, the second only extra data
        except OSError:
            pass
    return None


def streams():
    """What phone.py knows about the picture, while pictures arrive."""
    try:
        path = os.path.dirname(STREAM) + "/state.json"
        if time.time() - os.path.getmtime(path) < 4:
            with open(path) as f:
                return json.load(f) or {"lines": HEIGHT}
    except (OSError, ValueError):
        pass
    return None


def source():
    """For the page: which camera there is, and how many lines its picture has."""
    path = find_device()
    if path == STREAM:
        return {"connected": True, "source": "iphone", "lines": (streams() or {}).get("lines", HEIGHT)}
    return {"connected": path is not None, "source": "camlink" if path else None, "lines": HEIGHT}


def frames(path, stop):
    """JPEG pictures from the capture device, each with its time (monotonic) and number, until stop() is true. OSError when it is unplugged, busy or sends nothing."""
    if path == STREAM:
        yield from streamed(path, stop)
        return
    maps = []
    with open(path, "rb+", buffering=0) as f:
        try:
            form = bytearray(208)
            struct.pack_into("<I", form, 0, 1)
            struct.pack_into("<4I", form, 8, WIDTH, HEIGHT, int.from_bytes(b"MJPG", "little"), 1)
            fcntl.ioctl(f, ioc(3, 5, 208), form)
            if struct.unpack_from("<2I", form, 8) != (WIDTH, HEIGHT) or form[16:20] != b"MJPG":
                raise OSError("the picture format is not available")
            rate = bytearray(204)
            struct.pack_into("<5I", rate, 0, 1, 0, 0, 1, FPS)
            fcntl.ioctl(f, ioc(3, 22, 204), rate)
            ask = bytearray(struct.pack("<5I", 4, 1, 1, 0, 0))
            fcntl.ioctl(f, ioc(3, 8, 20), ask)

            def buffer(i=0):
                b = bytearray(88)
                struct.pack_into("<2I", b, 0, i, 1)
                struct.pack_into("<I", b, 60, 1)
                return b

            for i in range(struct.unpack_from("<I", ask)[0]):
                b = buffer(i)
                fcntl.ioctl(f, ioc(3, 9, 88), b)
                maps.append(mmap.mmap(f.fileno(), struct.unpack_from("<I", b, 72)[0], offset=struct.unpack_from("<I", b, 64)[0]))
                fcntl.ioctl(f, ioc(3, 15, 88), b)
            fcntl.ioctl(f, ioc(1, 18, 4), struct.pack("<i", 1))
            while not stop():
                if not select.select([f], [], [], 2)[0]:
                    raise TimeoutError("no picture for 2 seconds")
                b = buffer()
                fcntl.ioctl(f, ioc(3, 17, 88), b)
                i, _, used, flags = struct.unpack_from("<4I", b)
                picture = maps[i][:used]
                seconds, micro = struct.unpack_from("<2q", b, 24)
                number, = struct.unpack_from("<I", b, 56)
                when = seconds + micro / 1e6 if flags & 0xE000 == 0x2000 else time.monotonic()      # the driver's own time, when it uses this clock
                fcntl.ioctl(f, ioc(3, 15, 88), b)
                if not flags & 0x40 and picture[:2] == b"\xff\xd8":
                    yield picture, when, number
            fcntl.ioctl(f, ioc(1, 19, 4), struct.pack("<i", 1))
        finally:
            for m in maps:
                m.close()


def streamed(path, stop):
    """The same from phone.py."""
    head = struct.Struct("<Id")
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        s.connect(path)
        f, number = s.makefile("rb", 1 << 20), 0
        while not stop():
            size, when = head.unpack(f.read(head.size).ljust(head.size, b"\0"))
            picture = f.read(size)
            if not size or len(picture) < size:
                raise OSError("the stream has ended")
            number += 1
            yield picture, when, number


class Camera:
    def __init__(self):
        self.new, self.viewers, self.picture, self.count, self.problem = threading.Condition(), 0, None, 0, ""
        self.tape = None                # a queue while a take is recorded

    def put(self, picture, problem=""):
        with self.new:
            self.picture, self.problem = picture, problem
            self.count += 1
            self.new.notify_all()

    def run(self):
        while True:
            with self.new:
                while not self.viewers:
                    self.new.wait()
            name, off = "Cam Link", "Is the camera on?"
            try:
                path = find_device()
                if not path:
                    raise FileNotFoundError
                if path == STREAM:
                    name, off = "iPhone", "Is it still streaming?"
                for picture, when, number in frames(path, lambda: not self.viewers):
                    if self.tape:
                        self.tape.put((picture, when, number))
                    self.put(picture)
                continue
            except FileNotFoundError:
                problem = "No camera is connected. Start the iPhone's stream."
            except TimeoutError:
                problem = f"The {name} sends no picture. {off}"
            except PermissionError:
                problem = f"The {name} may not be opened. See MUSE_VIDEO_GID in compose.yaml."
            except OSError as e:
                problem = f"Another program is using the {name}." if e.errno == 16 else f"The connection to the {name} was lost. Trying again."
                print("camera:", e, flush=True)
            self.put(None, problem)
            time.sleep(1)

    def record(self, folder):
        """Keeps every picture until the recorder has enough."""
        tape, pictures, trouble = video.Tape(folder, "iphone" if find_device() == STREAM else "camlink"), queue.SimpleQueue(), ""
        with self.new:
            self.problem = ""
            self.tape = pictures
            self.viewers += 1
            self.new.notify_all()
        try:
            while video.asked(TAKES) == folder or not pictures.empty():
                try:
                    tape.add(*pictures.get(timeout=.1))
                    tape.tell("")
                except queue.Empty:
                    tape.tell(self.problem)
        except OSError as e:
            trouble = f"The picture could not be written: {e.strerror}."
            print("camera:", e, flush=True)
        finally:
            with self.new:
                self.tape = None
                self.viewers -= 1
            tape.close(trouble or self.problem)
        while trouble and video.asked(TAKES) == folder:
            time.sleep(.5)

    def takes(self):
        while True:
            folder = video.asked(TAKES)
            if folder:
                try:
                    self.record(folder)
                except OSError as e:
                    print("camera: this take gets no picture:", e, flush=True)
                    time.sleep(1)
            time.sleep(.1)

    def watch(self):
        """The newest picture each time, or a text when there is a problem. A slow viewer skips pictures instead of falling behind."""
        with self.new:
            self.viewers += 1
            seen = self.count
            self.new.notify_all()
        try:
            while True:
                with self.new:
                    self.new.wait_for(lambda: self.count != seen, 5)
                    seen, picture, problem = self.count, self.picture, self.problem
                yield picture or json.dumps({"problem": problem}).encode()
        finally:
            with self.new:
                self.viewers -= 1


camera = Camera()
shown = {}


def films(folder):
    """The pictures of the take that is looked at, read once."""
    key = folder, os.path.getmtime(f"{folder}/{video.TIMES}")
    if key not in shown:
        shown.clear()
        shown[key] = video.Film(folder)
    return shown[key]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def head(self, code, kind, size=None):
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                     ("Content-Security-Policy", "frame-ancestors http://127.0.0.1:8770 http://localhost:8770")):
            self.send_header(k, v)
        if size is not None:
            self.send_header("Content-Length", str(size))
        self.end_headers()

    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.head(code, kind, len(data))
        self.wfile.write(data)

    def do_GET(self):
        # Other websites must not even switch the camera on.
        if self.headers.get("Host") not in HOSTS or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reply(403, {"error": "refused"})
        try:
            page, _, query = self.path.partition("?")
            if page == "/":                                 # ?view: only the picture, for ui_v2. &take=...: the picture of a take
                with open(PAGE, "rb") as f:
                    self.reply(200, f.read(), "text/html; charset=utf-8")
            elif self.path == "/ready":
                self.reply(200, {"ready": True})
            elif self.path == "/look":
                self.reply(200, look.read())
            elif self.path == "/luts":
                self.reply(200, list(lut_files()))
            elif self.path.startswith("/lut/"):
                path = lut_files().get(unquote(self.path.removeprefix("/lut/")))
                if not path:
                    return self.reply(404, {"error": "There is no LUT with that name."})
                try:
                    size, table = read_cube(path)
                except (ValueError, IndexError) as e:
                    return self.reply(422, {"error": f"This LUT cannot be used: {e}."})
                self.reply(200, struct.pack("<I", size) + table.astype("<f4").tobytes(), "application/octet-stream")
            elif m := re.fullmatch(r"/take/([A-Za-z0-9_-]+)/(times|\d+)", self.path):          # when each picture was made, in seconds of the take, or one picture
                folder = f"{TAKES}/{m[1]}"
                film = films(folder) if video.has(folder) else None
                if not film or m[2] != "times" and int(m[2]) >= len(film.rows):
                    return self.reply(404, {"error": "This take has no such picture."})
                self.reply(200, film.rows["time"].tobytes() if m[2] == "times" else film.picture(int(m[2])), "application/octet-stream" if m[2] == "times" else "image/jpeg")
            elif self.path == "/live":          # each picture or JSON text after its length
                self.head(200, "application/octet-stream")
                self.connection.settimeout(10)
                watching = camera.watch()
                try:
                    for data in watching:
                        self.wfile.write(struct.pack("<I", len(data)) + data)
                finally:
                    watching.close()
            else:
                self.reply(404, {"error": "not found"})
        except OSError:                         # the viewer is gone
            self.close_connection = True


    def do_POST(self):
        origin = self.headers.get("Origin")
        if self.headers.get("Host") not in HOSTS or (origin or "http://" + self.headers["Host"]).removeprefix("http://") not in HOSTS or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "refused"})
        if self.path != "/look":
            return self.reply(404, {"error": "not found"})
        try:
            self.reply(200, look.change(json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 10000)))))
        except look.LookError as e:
            self.reply(409, {"error": str(e)})
        except (ValueError, TypeError, AttributeError):
            self.reply(400, {"error": "bad request"})


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/ready"), timeout=5).read()
        sys.exit()
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))       # what is on the disk of a running take stays usable
    threading.Thread(target=camera.run, daemon=True).start()
    threading.Thread(target=camera.takes, daemon=True).start()
    threading.Thread(target=webcam.Webcam(camera).run, daemon=True).start()
    print("camera view ready", flush=True)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    server.serve_forever()
