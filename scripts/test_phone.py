"""Checks phone.py and the way of its pictures into camera.py with a pretend iPhone. Needs no phone."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

import numpy as np

folder = tempfile.mkdtemp()
os.environ["MUSE_PHONE"] = folder
import camera
import phone

PORT, INSIDE, W, H, good = 9799, 9798, 1920, 1080, True


def check(name, ok, more=""):
    global good
    good &= bool(ok)
    print("ok  " if ok else "FAIL", name, more, flush=True)


class Pretend:
    """Streams grey pictures that jump between dark and bright every half second, and remembers when."""

    def __init__(self, codec="libx264", size=(W, H)):
        w, h = size
        more = ["-preset", "ultrafast", "-tune", "zerolatency"] + (["-x265-params", "log-level=none:pools=2"] if codec == "libx265" else ["-threads", "4"])
        self.p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-fflags", "nobuffer", "-probesize", "32", "-analyzeduration", "0", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{w}x{h}", "-r", "30", "-i", "-",
                                   "-c:v", codec, *more, "-g", "30", "-b:v", "20M", "-flush_packets", "1", "-f", "mpegts", "-latency", "60000", f"srt://127.0.0.1:{PORT}?mode=caller"],
                                  stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.jumps, self.on = [], True
        self.frames = [bytes([level]) * (w * h) + b"\x80" * (w * h // 2) for level in (60, 190)]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        begin = time.monotonic()
        for i in range(100000):
            time.sleep(max(0, begin + i / 30 - time.monotonic()))
            if not self.on:
                break
            if i % 15 == 0:
                self.jumps.append((time.monotonic(), i // 15 % 2))
            try:
                rest = memoryview(self.frames[i // 15 % 2])
                while rest:
                    rest = rest[self.p.stdin.write(rest):]
            except OSError:
                break

    def end(self, pulled=False):
        """Stops in the app, or the cable is pulled."""
        self.on = False
        time.sleep(.1)
        if pulled:
            self.p.kill()
        self.p.stdin.close()
        try:
            self.p.wait(3)
        except subprocess.TimeoutExpired:
            self.p.kill()


def grey(jpeg):
    x = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "mjpeg", "-i", "-", "-vf", "scale=16:9:flags=area", "-f", "rawvideo", "-pix_fmt", "gray", "-"], input=jpeg, capture_output=True).stdout
    return np.frombuffer(x, np.uint8).reshape(9, 16)


def take(seconds, wait=8):
    """What camera.py gets."""
    got, begin = [], time.monotonic()
    while time.monotonic() - begin < wait:
        if camera.find_device() == camera.STREAM:
            end = time.monotonic() + seconds
            try:
                got += camera.frames(camera.STREAM, lambda: time.monotonic() > end)
            except OSError:
                pass
            return got
        time.sleep(.1)
    return got


camera.STREAM, camera.VIDEOS = folder + "/pictures", folder + "/none"         # the real cameras of this computer do not count here
tree = ET.fromstring(phone.settings([("Cable", "172.20.10.14"), ("Wi-Fi & more", "10.0.0.2")]).split("?>", 1)[1])
check("the settings file is complete", [u.text for u in tree.iter("url")] == ["srt://172.20.10.14:9710", "srt://10.0.0.2:9710"])
check("without a stream the iPhone is no camera", camera.source()["source"] != "iphone")


def serve(door):
    while True:
        phone.receive(door, INSIDE)
        time.sleep(.5)


threading.Thread(target=serve, args=(phone.Door(),), daemon=True).start()
gate = phone.Gate(PORT, INSIDE, "172.20.10.1")
time.sleep(1)

wrong = Pretend()
check("somebody else in the network gets no picture in", not take(1, 4) and gate.refused == {"127.0.0.1"})
wrong.end()
gate.friend = "127.0.0.1"

for name, more in (("H.264", {}), ("H.265", {"codec": "libx265"}), ("upright", {"size": (1080, 1920)})):
    p = Pretend(**more)
    got = take(4)
    rate = (len(got) - 1) / (got[-1][1] - got[0][1]) if len(got) > 1 else 0
    if name == "upright":
        g = grey(got[-1][0]) if got else np.full((9, 16), 99)
        check("an upright picture is put in the middle, not stretched", g[:, :4].max() < 10 and g[:, 12:].max() < 10 and g[:, 8].min() > 30, g[4].tolist())
    else:
        levels = [int(grey(j)[4, 8]) for j, _, _ in got]
        seen = [(t, int(b > 128)) for a, b, (_, t, _) in zip(levels, levels[1:], got[1:]) if (a > 128) != (b > 128)]
        late = [min(t - s for s, k in p.jumps if k == up and s <= t) * 1000 for t, up in seen]
        gaps = np.diff([t for _, t, _ in got]) * 1000 if len(got) > 1 else [999]
        check(f"{name}: every picture arrives", len(seen) >= 4 and rate > 29 and camera.source() == {"connected": True, "source": "iphone", "lines": 1080} and set(levels) and min(levels) in range(48, 56) and max(levels) in range(199, 207),
              f"{rate:.1f} a second, longest gap {max(gaps):.0f} ms, {np.median(late) if late else -1:.0f} ms late (worst {max(late) if late else -1:.0f}), levels {min(levels, default=0)} and {max(levels, default=0)}")
    p.end(name == "upright")
    time.sleep(3.5)
time.sleep(1)
check("when the phone stops, it is no camera any more", camera.source()["source"] is None)
p = Pretend()
check("the stream comes back", len(take(1)) > 20)
p.end()
print("all passed" if good else "FAILED", flush=True)
os._exit(not good)
