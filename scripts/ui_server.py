"""Control page of the studio: http://127.0.0.1:8770. Also runs the takes. ./muse_room.sh record, play, guitar and drums use it too.

Only this laptop can reach it: Docker publishes the port on 127.0.0.1, and requests from other websites are refused.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

import pw
from recorder import RATE

PORT = 8770
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
TAKES = "/work/recordings"
CONFIG = "/work/config/guitar.json"
PAGE = "/work/scripts/ui.html"
METERS = ["voice", "marshall", "acousticL", "acousticR", "drumsL", "drumsR", "vocalL", "vocalR", "bandL", "bandR"]


meters = takes = None           # set at the start


class Refused(Exception):
    """A request that cannot be done now. The text is shown to the user."""


class Meters:
    """Peak level of every source, about ten times a second, and what is connected."""

    def __init__(self):
        self.levels, self.seen, self.info = {}, 0, {}
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.connect, daemon=True).start()

    def listen(self):
        n = len(METERS)
        size = 4800 * n * 4
        while True:
            p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "quiet", "-f", "jack", "-channels", str(n), "-i",
                                  "muse_meter", "-f", "f32le", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
            while True:
                raw = p.stdout.read(size)
                if len(raw) < size:
                    break
                a = np.frombuffer(raw, "<f4").reshape(-1, n)
                peak = np.abs(a).max(0)
                mix = np.abs(a[:, 6:8] + a[:, 8:10]).max()
                self.levels = {**{m: float(v) for m, v in zip(METERS, peak)}, "mix": float(mix)}
                self.seen = time.monotonic()
            p.kill()
            p.wait()
            time.sleep(2)

    def connect(self):
        while True:
            try:
                o = pw.dump()
                have = pw.links(o)
                x8, ep = pw.ports(o, pw.x8_node(o), "out"), pw.ports(o, pw.ep133_node(o), "out")
                voc, band = pw.ports(o, "muse_vocal_bus", "out"), pw.ports(o, "muse_guitar_bus", "out")
                src = (x8[4:8] if len(x8) == 8 else [None] * 4) + (ep if len(ep) == 2 else [None] * 2)
                src += (voc if len(voc) == 2 else [None] * 2) + (band if len(band) == 2 else [None] * 2)
                for a, b in zip(src, pw.ports(o, "muse_meter", "in")):
                    if a is not None and (a, b) not in have:
                        subprocess.run(["pw-link", str(a), str(b)], check=False, timeout=5, stderr=subprocess.DEVNULL)
                self.info = {"x8": len(x8) == 8, "ep133": len(ep) == 2, "vocal_chain": len(voc) == 2,
                             "band_chain": len(band) == 2, "headphones": bool(pw.laptop_headphones(o)), "testing": pw.testing(o)}
                if takes and takes.playing() and not self.info["headphones"]:
                    takes.pause()           # pulled out: the laptop would switch to its speakers
            except Exception as e:
                print("connect:", e)
            time.sleep(1)

    def state(self):
        fresh = time.monotonic() - self.seen < 2
        return {k: round(20 * float(np.log10(max(v, 1e-9))), 1) for k, v in self.levels.items()} if fresh else {}


class Takes:
    def __init__(self):
        self.lock, self.process, self.folder, self.begun = threading.Lock(), None, None, None
        self.play_lock, self.player, self.waves = threading.RLock(), None, {}

    def status(self, folder):
        try:
            with open(f"{folder}/status") as f:
                return f.read()
        except OSError:
            return ""

    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self, name):
        with self.lock:
            if self.running():
                raise Refused("A take is already being recorded or saved.")
            i = meters.info
            if i.get("testing"):
                raise Refused("A test is running. Try again in half a minute.")
            for key, text in (("x8", "The X8 is not connected."), ("vocal_chain", "The vocal chain is not ready."), ("band_chain", "The guitar mix is not ready.")):
                if not i.get(key):
                    raise Refused(text)
            self.stop_playing()
            name = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")[:40] or "take"
            self.folder, self.begun = f"{TAKES}/{time.strftime('%Y-%m-%d_%H%M%S')}_{name}", None
            self.process = subprocess.Popen([sys.executable, "/work/scripts/recorder.py", self.folder], start_new_session=True)
            for _ in range(100):
                s = self.status(self.folder)
                if s.startswith("recording"):
                    self.begun = time.monotonic() - 1.5         # it checks the inputs for 1.5 s before it says so
                    return
                if s.startswith("failed") or not self.running():
                    break
                time.sleep(0.2)
            if self.running():
                self.process.terminate()
            raise Refused("NOT recording: " + (self.status(self.folder) or "no answer"))

    def stop(self):
        if not self.running():
            raise Refused("Nothing is being recorded.")
        self.process.terminate()

    def current(self):
        if not self.running():
            return {"state": "idle"}
        s = self.status(self.folder)
        if s.startswith("recording"):
            return {"state": "recording", "seconds": int(time.monotonic() - (self.begun or time.monotonic())),
                    "notes": s.split("\n")[1:], "take": os.path.basename(self.folder)}
        return {"state": "saving" if s == "saving" else "starting", "take": os.path.basename(self.folder)}

    def list(self):
        out = []
        for d in sorted((x for x in os.listdir(TAKES) if os.path.isdir(f"{TAKES}/{x}")), reverse=True)[:30]:
            if self.running() and d == os.path.basename(self.folder):
                continue
            s = self.status(f"{TAKES}/{d}")
            try:
                with open(f"{TAKES}/{d}/summary.txt") as f:
                    lines = f.read().split("\n")
            except OSError:
                lines = []
            problems = [x[8:] for x in lines if x.startswith("PROBLEM")] + [x for x in lines if "TOO LOUD" in x]
            if s != "saved":
                problems.append(s if s.startswith("failed") else "interrupted before it was saved")
            out.append({"name": d, "length": lines[0][7:] if lines else "", "problems": problems,
                        "playable": os.path.exists(f"{TAKES}/{d}/mix.wav") and s == "saved"})
        return out

    # The player: self.player is None or {name, length, at, process, since}. "at" is the position where playing started or paused.
    def play(self, name=None, at=None):
        with self.play_lock:
            if self.running():
                raise Refused("Stop the recording first.")
            if name and not (self.player and self.player["name"] == name):
                path = f"{TAKES}/{name}/mix.wav"
                if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or not os.path.exists(path) or self.status(f"{TAKES}/{name}") != "saved":
                    raise Refused("There is no finished take with that name.")
                self.halt()
                self.player = {"name": name, "length": (os.path.getsize(path) - 44) / 6 / RATE, "at": 0.0, "process": None, "since": 0}
            if not self.player:
                raise Refused("Choose a take first.")
            if not meters.info.get("headphones"):
                raise Refused("Plug headphones into the laptop first.")
            self.halt()
            if at is not None:
                self.player["at"] = self.clamp(at)
            if self.player["at"] >= self.player["length"] - 0.1:
                self.player["at"] = 0.0
            self.player["process"] = subprocess.Popen([sys.executable, "/work/scripts/play.py", f"{TAKES}/{self.player['name']}/mix.wav",
                                                       str(self.player["at"])], start_new_session=True)
            self.player["since"] = time.monotonic()

    def clamp(self, at):
        at = float(at)
        if at != at:
            raise ValueError("not a position")
        return max(0.0, min(self.player["length"], at))

    def position(self):
        p = self.player
        # Starting the sound takes about 0.4 s.
        return self.clamp(p["at"] + max(0, time.monotonic() - p["since"] - 0.4)) if p["process"] else p["at"]

    def halt(self):
        """Stop the sound, keep the position."""
        p = self.player
        if p and p["process"]:
            ended = p["process"].poll() is not None
            p["at"] = 0.0 if ended else self.position()
            if not ended:
                os.killpg(p["process"].pid, signal.SIGTERM)
                p["process"].wait()
            p["process"] = None

    def pause(self):
        with self.play_lock:
            self.halt()

    def seek(self, at):
        with self.play_lock:
            if not self.player:
                raise Refused("Choose a take first.")
            going = self.playing()
            self.clamp(at)
            self.halt()
            self.player["at"] = self.clamp(at)
            going = going and self.player["at"] < self.player["length"] - 0.1       # dragged to the end: stay there
        if going:
            self.play()

    def stop_playing(self):
        with self.play_lock:
            self.halt()
            self.player = None

    def playing(self):
        return bool(self.player and self.player["process"] and self.player["process"].poll() is None)

    def player_state(self):
        with self.play_lock:
            if not self.player:
                return None
            if not self.playing():
                self.halt()
            return {"name": self.player["name"], "length": round(self.player["length"], 1), "position": round(self.position(), 1), "playing": self.playing()}

    def delete(self, name):
        """Removes a take for good. The page asks twice before calling this."""
        with self.lock, self.play_lock:
            folder = f"{TAKES}/{name}"
            if not re.fullmatch(r"\d{4}-\d\d-\d\d_\d{6}_[A-Za-z0-9_-]+", name) or os.path.islink(folder) or not os.path.isdir(folder):
                raise Refused("There is no take with that name.")
            if self.running() and self.folder == folder:
                raise Refused("This take is still being recorded or saved.")
            if self.player and self.player["name"] == name:
                self.halt()
                self.player = None
            shutil.rmtree(folder)
            self.waves.pop(name, None)

    def wave(self, name):
        """600 peak values between 0 and 1 for drawing the take."""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or not os.path.exists(f"{TAKES}/{name}/mix.wav"):
            raise Refused("There is no finished take with that name.")
        if name not in self.waves:
            raw = np.memmap(f"{TAKES}/{name}/mix.wav", "u1", "r", 44)
            top = raw[2::3].view("i1")              # the highest byte of each 24-bit sample is enough for a picture
            edges = np.linspace(0, len(top), 601).astype(int)
            self.waves[name] = [round(float(np.abs(top[a:b].astype("i2")).max()) / 128, 3) if b > a else 0 for a, b in zip(edges, edges[1:])]
        return self.waves[name]


# ---- mix settings: changed in place, so the layout of the file stays as it is
config_lock = threading.Lock()


def mix():
    with open(CONFIG) as f:
        c = json.load(f)
    return {"marshall": c["marshall"]["on"], "acoustic": c["acoustic"]["on"], "drums": c["drums"]["on"], "drums_level": c["drums"]["level"]}


def change(section, key, value):
    with config_lock:
        with open(CONFIG) as f:
            text = f.read()
        new, n = re.subn(r'("%s":\s*\{[^{}]*?"%s":\s*)(true|false|-?[\d.]+)' % (section, key), lambda m: m[1] + json.dumps(value), text, count=1)
        if n != 1:
            raise Refused(f"Could not find {section} {key} in guitar.json.")
        json.loads(new)
        with open(CONFIG + ".tmp", "w") as f:
            f.write(new)
        os.replace(CONFIG + ".tmp", CONFIG)


def act(what, body):
    if what == "record":
        takes.start(str(body.get("name", "")))
    elif what == "stop":
        takes.stop()
    elif what == "play":
        takes.play(str(body.get("name") or ""), body.get("at"))
    elif what == "delete":
        takes.delete(str(body.get("name") or ""))
    elif what == "pause":
        takes.pause()
    elif what == "seek":
        takes.seek(body.get("at"))
    elif what == "stop_play":
        takes.stop_playing()
    elif what == "guitar":
        on = {"acoustic": (False, True), "marshall": (True, False), "both": (True, True)}.get(body.get("value"))
        if not on:
            raise Refused("Choose acoustic, marshall or both.")
        change("marshall", "on", on[0])
        change("acoustic", "on", on[1])
    elif what == "drums":
        v = body.get("value")
        if v in ("on", "off"):
            change("drums", "on", v == "on")
        elif v in ("up", "down"):
            change("drums", "level", max(-40, min(0, mix()["drums_level"] + (2 if v == "up" else -2))))
        else:
            raise Refused("Choose on, off, up or down.")
    else:
        raise Refused("Unknown request.")


def state():
    return {"take": takes.current(), "takes": takes.list(), "player": takes.player_state(), "levels": meters.state(), "mix": mix(), **meters.info}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                     ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in HOSTS and (origin is None or origin.removeprefix("http://") in HOSTS)

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "refused"})
        try:
            if self.path == "/":
                with open(PAGE, "rb") as f:
                    self.reply(200, f.read(), "text/html; charset=utf-8")
            elif self.path.startswith("/api/wave/"):
                self.reply(200, takes.wave(self.path.removeprefix("/api/wave/")))
            elif self.path == "/api/state":
                self.reply(200, state())
            else:
                self.reply(404, {"error": "not found"})
        except Refused as e:
            self.reply(404, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        if not self.trusted() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "refused"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 10000)) or b"{}")
            act(self.path.removeprefix("/api/"), body)
            self.reply(200, state())
        except Refused as e:
            self.reply(409, {"error": str(e)})
        except (ValueError, TypeError, AttributeError) as e:
            self.reply(400, {"error": f"bad request: {e}"})


if __name__ == "__main__":
    takes, done = Takes(), threading.Event()
    meters = Meters()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("control page ready")
    done.wait()
    if takes.running():             # the studio is stopping: save the take first
        takes.process.terminate()
        takes.process.wait()
    takes.stop_playing()
