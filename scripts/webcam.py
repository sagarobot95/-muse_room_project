"""Call mode: the studio camera, with its look, as a webcam called "Muse Room" for call and streaming apps. Part of camera.py.

It needs the driver v4l2loopback on the laptop (README.md). The camera only appears in the apps while call mode is on and the studio camera gives a picture, so that nobody
chooses a black one. When the picture is lost during a call, the last one stays and then turns grey: an app must not lose its camera.
The camera is opened here once and kept open. ffmpeg only turns pictures into the look; it is started again when the look changes, which the apps do not notice.
"""
import fcntl
import glob
import json
import os
import select
import stat
import struct
import subprocess
import tempfile
import threading
import time

import call
import look
import video

NAME, WIDTH, HEIGHT = "Muse Room", 1280, 720
FRAME = WIDTH * HEIGHT * 3 // 2


def find():
    if os.environ.get("MUSE_WEBCAM"):               # for tests
        return os.environ["MUSE_WEBCAM"]
    for path in glob.glob("/sys/class/video4linux/video*"):
        try:
            with open(path + "/name") as f:
                if f.read().strip() == NAME:
                    return "/dev/" + os.path.basename(path)
        except OSError:
            pass
    return None


def prepare(f):
    """Tells the driver what will come. Returns the colour matrix that the apps will use."""
    if not stat.S_ISCHR(os.fstat(f.fileno()).st_mode):
        return "bt709"
    form = bytearray(208)
    struct.pack_into("<I", form, 0, 2)                                       # video output
    struct.pack_into("<8I", form, 8, WIDTH, HEIGHT, int.from_bytes(b"YU12", "little"), 1, WIDTH, FRAME, 3, 0xFEEDCAFE)      # 3: Rec. 709
    struct.pack_into("<4I", form, 40, 0, 2, 2, 1)
    fcntl.ioctl(f, 3 << 30 | 208 << 16 | ord("V") << 8 | 5, form)
    if struct.unpack_from("<2I", form, 8) != (WIDTH, HEIGHT) or form[16:20] != b"YU12":
        raise OSError("the virtual camera does not take this picture format")
    return "bt709" if struct.unpack_from("<I", form, 32)[0] == 3 else "bt601"


class Webcam:
    def __init__(self, camera):
        self.camera, self.process, self.told, self.when, self.lost = camera, None, None, 0, ""

    def tell(self, **now):
        """For the page and for the delay of the sound. Written again every two seconds, so that everybody sees that it is still true."""
        if now != self.told or time.monotonic() - self.when > 2:
            with open(call.PICTURE + ".tmp", "w") as f:
                json.dump(now, f)
            os.replace(call.PICTURE + ".tmp", call.PICTURE)
            self.told, self.when = now, time.monotonic()

    def run(self):
        while True:
            try:
                path = find()
                if path and call.read()["on"]:
                    self.send(path)
                self.tell(driver=bool(path), picture=False, problem="")
            except Exception as e:  # noqa: BLE001  (calls must never stop the camera program)
                print("webcam:", repr(e), flush=True)
                self.tell(driver=True, picture=False, problem="The virtual camera could not be used.")
                time.sleep(1)
            time.sleep(.3)

    def convert(self, setting, matrix, folder):
        """One ffmpeg: camera pictures in, finished pictures out. The pictures come with their size (mpjpeg), otherwise it would wait for the next one to see where one ends."""
        video.bake(setting, f"{folder}/look.cube", 33)
        chain = (f"scale={WIDTH}:{HEIGHT}:flags=area:in_color_matrix=bt601:in_range=pc,format=gbrp,lut3d=file={folder}/look.cube:interp=tetrahedral,"
                 f"scale=out_color_matrix={matrix}:out_range=tv,format=yuv420p")
        p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-fflags", "nobuffer", "-flags", "low_delay", "-probesize", "32", "-analyzeduration", "0", "-threads", "1", "-f", "mpjpeg",
                              "-i", "-", "-vf", chain, "-fps_mode", "passthrough", "-f", "rawvideo", "-flush_packets", "1", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        fcntl.fcntl(p.stdout, 1031, 1 << 20)            # a larger pipe: a whole picture is 1.4 MB
        os.set_blocking(p.stdout.fileno(), False)
        return p

    def feed(self, done):
        watching = self.camera.watch()
        try:
            for data in watching:
                if done.is_set():
                    return
                if data[:2] != b"\xff\xd8":
                    self.lost = json.loads(data).get("problem", "")
                    continue
                self.lost, p = "", self.process
                if p:
                    data = memoryview(b"--muse\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(data) + data + b"\r\n")
                    try:
                        while data:
                            data = data[p.stdin.write(data):]
                    except (OSError, ValueError):
                        pass                            # it was just replaced
        finally:
            watching.close()

    def send(self, path):
        done, out, grey = threading.Event(), None, b"\x30" * (WIDTH * HEIGHT) + b"\x80" * (FRAME - WIDTH * HEIGHT)
        setting, wish, since = look.read(), None, 0
        matrix = "bt709"
        self.lost = ""
        with tempfile.TemporaryDirectory() as folder:
            self.process = self.convert(setting, matrix, folder)
            threading.Thread(target=self.feed, args=(done,), daemon=True).start()
            part, last, shown, checked = bytearray(), None, time.monotonic(), 0
            try:
                while True:
                    now = time.monotonic()
                    if now - checked > .25:
                        checked = now
                        if not call.read()["on"] or find() != path:
                            return
                        new = look.read()
                        if new != wish:
                            wish, since = new, now
                        if wish != setting and now - since > .4 or self.process.poll() is not None:         # not at every step of a slider
                            setting = wish
                            self.stop()
                            part = bytearray()
                            self.process = self.convert(setting, matrix, folder)
                        self.tell(driver=True, picture=bool(out) and now - shown < 2, problem=self.lost)
                    p = self.process
                    if select.select([p.stdout], [], [], .1)[0]:
                        piece = p.stdout.read(FRAME - len(part))
                        part += piece or b""
                        if len(part) == FRAME:
                            if out is None:                     # the first picture: now the camera appears in the apps
                                out = open(path, "wb", buffering=0)
                                real = prepare(out)
                                if real != matrix:
                                    matrix, setting = real, None
                            last, shown, part = bytes(part), now, bytearray()
                            out.write(last)
                        elif not piece:
                            time.sleep(.02)
                    elif out:                                   # keep the app's camera alive
                        out.write(last if now - shown < 5 else grey)
            finally:
                done.set()
                self.stop()
                if out:
                    out.close()

    def stop(self):
        p, self.process = self.process, None
        if p:
            p.kill()
            p.wait()
            p.stdin.close()
            p.stdout.close()
