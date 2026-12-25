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
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

import edit
import pw
import spatial
from recorder import RATE

PARTS = ("voice", "acoustic", "marshall", "drums")          # as in remix.py
VERSIONS = {"mix": "", "mix_speakers": "-speakers"}         # files of a take that can be shared, and the ending of their MP3
FORMATS = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "m4a": "audio/mp4", "aiff": "audio/aiff"}
TONE = {"low": 0, "mid": 0, "high": 0}                  # as in remix.py
LIFT = 5                        # dB the guitar rises while the voice is silent, chosen by the user; the start of every new remix

PORT = 8770
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
TAKES = "/work/recordings"
CONFIG = "/work/config/guitar.json"
PAGE = "/work/scripts/ui.html"
METERS = ["voice", "marshall", "acousticL", "acousticR", "drumsL", "drumsR", "vocalL", "vocalR", "bandL", "bandR"]


meters = takes = chat = None           # set at the start


class Refused(Exception):
    """A request that cannot be done now. The text is shown to the user."""


class Chat:
    """The conversation with Hambe. hambe.py, in its own container, collects the messages here and answers through this same page.

    Hambe can change the open remix, which can be undone. Changes to the live sound are only proposed: they need a click on the page.
    """

    def __init__(self):
        self.new, self.messages, self.count = threading.Condition(), [], 0
        self.waiting, self.taken, self.seen, self.model = [], 0, 0, "starting"

    def add(self, who, text, **more):
        self.count += 1
        self.messages = [*self.messages[-59:], {"id": self.count, "who": who, "text": text, **more}]
        return self.count

    def status(self):
        now = time.monotonic()
        if self.taken and now - self.taken < 300:
            return "thinking"
        if now - self.seen > 15:
            return "off"
        return self.model

    def state(self):
        with self.new:
            hide = lambda m: {k: v for k, v in m.items() if k not in ("before", "live", "work")}
            return {"status": self.status(), "messages": [hide(m) for m in self.messages]}

    def ask(self, text):
        text = text.strip()[:1000]
        if not text:
            raise Refused("Type a message first.")
        if takes.running():
            raise Refused("Hambe waits while a take is recorded, so that nothing disturbs the sound.")
        with self.new:
            if self.waiting or self.status() == "thinking":
                raise Refused("Hambe is still working on your last message.")
            self.waiting.append(self.add("you", text))
            self.new.notify_all()

    def collect(self, model):
        """For hambe.py: the next message, or nothing after a few seconds."""
        with self.new:
            self.seen, self.model, self.taken = time.monotonic(), model, 0
            if model == "ready" and not takes.running():
                self.new.wait_for(lambda: self.waiting, 5)
                if self.waiting and not takes.running():
                    self.waiting.clear()
                    self.taken = time.monotonic()
                    return {"messages": [{k: m.get(k) for k in ("id", "who", "text", "did")} for m in self.messages[-16:]]}
            self.seen = time.monotonic()
        return {"messages": []}

    def say(self, body):
        """Hambe's answer. What changed is worked out here from the settings, not taken from what the model says."""
        before, live, did = body.get("before"), body.get("live"), []
        r = takes.remix
        if before and r and r["settings"] and body.get("work") == r["work"]:
            did = differences(before, r["settings"])
        with self.new:
            self.add("hambe", str(body.get("text", ""))[:3000], did=did + [str(x)[:200] for x in body.get("notes", [])][:10], undo=bool(did), before=before, work=body.get("work"),
                     live=clean_live(live) if live else None, proposal=describe_live(clean_live(live)) if live else None)
            self.taken, self.seen = 0, time.monotonic()

    def find(self, number):
        for m in self.messages:
            if m["id"] == number:
                return m
        raise Refused("That message is no longer there.")

    def undo(self, number):
        m = self.find(number)
        if not m.get("undo") or not takes.remix or takes.remix["work"] != m["work"]:
            raise Refused("That remix is no longer open.")
        takes.set_remix({"settings": m["before"]})
        m["undo"] = False
        self.add("you", "(I pressed Undo: the mix is back to how it was before your change.)")

    def apply(self, number):
        m = self.find(number)
        if not m.get("live"):
            raise Refused("There is nothing to apply.")
        if takes.running():
            raise Refused("Stop the recording first.")
        for part, v in m["live"].items():
            for key, value in v.items():
                change(part, key, value)
        m["live"] = None
        m["proposal"] = m["proposal"] + " (done)"


def clean_live(live):
    out = {}
    for p, low, high in (("acoustic", -30, 12), ("marshall", -30, 12), ("drums", -40, 0)):
        v = live.get(p) or {}
        new = {}
        if "on" in v:
            new["on"] = bool(v["on"])
        if "level" in v and float(v["level"]) == float(v["level"]):
            new["level"] = round(max(low, min(high, float(v["level"]))), 1)
        if new:
            out[p] = new
    if not out:
        raise Refused("Nothing to propose.")
    return out


def describe_live(live):
    return "Live sound: " + ", ".join(p + "".join([" " + ("on" if v["on"] else "off")] if "on" in v else []) + (f" at {v['level']:g} dB" if "level" in v else "") for p, v in live.items())


def differences(a, b):
    """The changes between two remix settings in plain words."""
    out, sign = [], lambda v: f"{v:+g} dB"
    clock = lambda s: f"{int(s) // 60}:{s % 60:04.1f}"
    for p in PARTS:
        if p in a and p in b:
            if a[p]["on"] != b[p]["on"]:
                out.append(f"{p.capitalize()} {'on' if b[p]['on'] else 'off'}")
            if a[p]["db"] != b[p]["db"]:
                out.append(f"{p.capitalize()} {sign(a[p]['db'])} → {sign(b[p]['db'])}")
        x, y = (a.get("tone") or {}).get(p), (b.get("tone") or {}).get(p)
        for k, word in (("low", "low end"), ("mid", "middle"), ("high", "clarity")):
            if x and y and x[k] != y[k]:
                out.append(f"{p.capitalize()} {word} {sign(x[k])} → {sign(y[k])}")
        x, y = (a.get("space") or {}).get(p), (b.get("space") or {}).get(p)
        if x and y and x != y:
            out.append(f"{p.capitalize()} placed at {abs(y['az']):g}°{' left' if y['az'] > 0 else ' right' if y['az'] < 0 else ''}, width {y['width']:g}°, height {y['el']:g}°")
    if a.get("lift") != b.get("lift"):
        out.append(f"Guitar lift {a.get('lift', 0):g} → {b.get('lift', 0):g} dB")
    if a.get("voice_now") != b.get("voice_now"):
        out.append("Voice: today's sound" if b.get("voice_now") else "Voice: as recorded")
    if (a.get("space") or {}).get("on") != (b.get("space") or {}).get("on"):
        out.append("3D on" if b["space"]["on"] else "3D off")
    x, y = a.get("edit") or {}, b.get("edit") or {}
    if x.get("cuts") != y.get("cuts"):
        out.append("Removed: " + ", ".join(f"{clock(c)} to {clock(d)}" for c, d in y["cuts"]) if y.get("cuts") else "All cuts put back")
    for k, word in (("fade_in", "Fade in"), ("fade_out", "Fade out")):
        if x.get(k) != y.get(k):
            out.append(f"{word} {y.get(k, 0):g} s")
    return out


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
        self.remix = None
        self.share_lock = threading.Lock()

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
                        "playable": os.path.exists(f"{TAKES}/{d}/mix.wav") and s == "saved", "remixable": bool(s == "saved" and self.source(d)),
                        "in_3d": os.path.exists(f"{TAKES}/{d}/mix_speakers.wav")})
        return out

    # The player: self.player is None or {name, length, at, process, since}. "at" is the position where playing started or paused.
    def play(self, name=None, at=None):
        with self.play_lock:
            if self.running():
                raise Refused("Stop the recording first.")
            if name and (self.remix or not (self.player and self.player["name"] == name)):
                path = f"{TAKES}/{name}/mix.wav"
                if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or not os.path.exists(path) or self.status(f"{TAKES}/{name}") != "saved":
                    raise Refused("There is no finished take with that name.")
                self.stop_playing()
                self.player = {"name": name, "length": (os.path.getsize(path) - 44) / 6 / RATE, "at": 0.0, "process": None, "since": 0}
            if not self.player:
                raise Refused("Choose a take first.")
            if not meters.info.get("headphones"):
                raise Refused("Plug headphones into the laptop first.")
            self.halt()
            if at is not None:
                self.player["at"] = self.clamp(at)
            if self.at_end():
                self.player["at"] = 0.0
            self.player["at"] = self.after_cut(self.player["at"])
            command = ["play.py", f"{TAKES}/{self.player['name']}/mix.wav"]
            if self.remix:
                if not self.remix_ready():
                    raise Refused("The remix is still being prepared.")
                command = ["remix.py", "play", self.remix["work"]]
            self.player["process"] = subprocess.Popen([sys.executable, "/work/scripts/" + command[0], *command[1:], str(self.player["at"])],
                                                      start_new_session=True)
            self.player["since"] = time.monotonic()

    def clamp(self, at):
        at = float(at)
        if at != at:
            raise ValueError("not a position")
        return max(0.0, min(self.player["length"], at))

    def position(self):
        p = self.player
        # Starting the sound takes about 0.4 s.
        if not p["process"]:
            return p["at"]
        gone = max(0, time.monotonic() - p["since"] - 0.4)
        t = self.timeline()
        return self.clamp(t.source(t.result(p["at"] * RATE) + gone * RATE) / RATE if t else p["at"] + gone)

    def timeline(self):
        """The cuts of the open remix, or None. Positions on the page are always those of the original take."""
        r = self.remix
        return edit.Timeline(r["info"]["frames"], r["settings"].get("edit")) if r and r["settings"] else None

    def after_cut(self, at):
        t = self.timeline()
        return t.source(t.result(at * RATE)) / RATE if t else at

    def at_end(self):
        t, at = self.timeline(), self.player["at"]
        return t.result(at * RATE) >= t.length - 0.1 * RATE if t else at >= self.player["length"] - 0.1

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
            going = going and not self.at_end()       # dragged to the end: stay there
        if going:
            self.play()

    def stop_playing(self):
        with self.play_lock:
            self.halt()
            self.player = None
            if self.remix:
                if self.remix["process"].poll() is None:
                    os.killpg(self.remix["process"].pid, signal.SIGTERM)
                    self.remix["process"].wait()
                shutil.rmtree(self.remix["work"], ignore_errors=True)       # only the rebuilt tracks; the take is elsewhere
                self.remix = None

    # The remix: rebuilt tracks in a work folder, and settings.json there, which the player follows while it plays.
    def source(self, name):
        """(take with the separate tracks, saved settings or None) for a take or a saved remix of one. None if it cannot be remixed."""
        saved = None
        try:
            with open(f"{TAKES}/{name}/remix.json") as f:
                r = json.load(f)
            name, saved = str(r["source"]), r["settings"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        ok = re.fullmatch(r"[A-Za-z0-9_-]+", name) and all(os.path.exists(f"{TAKES}/{name}/{f}") for f in
                                                          ("mix.wav", "settings_vocal.json", "settings_guitar.json"))
        return (name, saved) if ok and any(os.path.exists(f"{TAKES}/{name}/dry_{d}.wav") for d in ("vocal", *PARTS[1:])) else None

    def open_remix(self, name):
        with self.play_lock:
            if self.running():
                raise Refused("Stop the recording first.")
            found = self.source(name) if re.fullmatch(r"[A-Za-z0-9_-]+", name) else None
            if not found or self.status(f"{TAKES}/{name}") != "saved":
                raise Refused("This take has no separate tracks to remix.")
            self.stop_playing()
            source, saved = found
            work = tempfile.mkdtemp(prefix="remix_")
            log = open(f"{work}/log", "w")
            p = subprocess.Popen(["nice", "-n", "19", sys.executable, "/work/scripts/remix.py", "prepare", f"{TAKES}/{source}", work],
                                 start_new_session=True, stdout=log, stderr=log)
            log.close()
            try:
                with open(f"{TAKES}/{source}/timeline.json") as f:
                    started = json.load(f).get("started_unix")
            except (OSError, ValueError):
                started = None          # recorded before start times were kept
            self.remix = {"source": source, "started": started, "start": saved, "work": work, "process": p, "settings": None, "info": None, "saved": None, "failed": False}
            self.player = {"name": source, "length": (os.path.getsize(f"{TAKES}/{source}/mix.wav") - 44) / 6 / RATE, "at": 0.0, "process": None, "since": 0}

    def remix_ready(self):
        r = self.remix
        if r["info"] is None and not r["failed"] and r["process"].poll() is not None:
            try:
                if r["process"].returncode:
                    raise ValueError(f"exit code {r['process'].returncode}")
                with open(f"{r['work']}/info.json") as f:
                    info = json.load(f)
                start = {**info["original"], "lift": LIFT if info["can_lift"] else 0, "edit": edit.EMPTY,
                         "tone": {p: dict(TONE) for p in PARTS if p in info["original"]}}
                if info["can_voice_now"]:
                    start["voice_now"] = False
                if info["can_3d"]:
                    start["space"] = {"on": False, **{p: spatial.SCENE[p] for p in PARTS if p in start}}
                for k, v in (r["start"] or {}).items():
                    if k in start:
                        start[k] = v
                r["first"] = start
                r["info"] = info
                self.write_remix({**start, "hear_original": False})
            except (OSError, ValueError, KeyError) as e:
                r["failed"] = True
                with open(f"{r['work']}/log") as f:
                    print("remix:", e, f.read()[-1500:])
        return r["info"] is not None

    def write_remix(self, s):
        path = f"{self.remix['work']}/settings.json"
        with open(path + ".tmp", "w") as f:
            json.dump({**s, "source": self.remix["source"], "started": self.remix["started"]}, f)
        os.replace(path + ".tmp", path)
        self.remix["settings"] = s

    def set_remix(self, body):
        with self.play_lock:
            if not self.remix or not self.remix_ready():
                raise Refused("The remix is not ready yet.")
            if body.get("reset"):
                return self.replay({**self.remix["first"], "hear_original": False})
            s, new = json.loads(json.dumps(self.remix["settings"])), body.get("settings")
            number = lambda v, low, high: max(low, min(high, float(v))) if float(v) == float(v) else 0.0
            for k, v in new.items():
                if k == "hear_original" or k == "voice_now" and k in s:
                    s[k] = bool(v)
                elif k == "lift" and self.remix["info"]["can_lift"]:
                    s[k] = number(v, 0, 10)
                elif k == "space" and "space" in s:
                    for p, place in v.items():
                        if p == "on":
                            s[k]["on"] = bool(place)
                        elif p in PARTS and p in s[k]:
                            s[k][p] = {a: number(place.get(a, s[k][p][a]), *spatial.LIMITS[a]) for a in spatial.LIMITS}
                elif k in PARTS and k in s:
                    s[k] = {"on": bool(v.get("on", s[k]["on"])), "db": number(v.get("db", s[k]["db"]), -20, 12)}
                elif k == "tone":
                    for p, t in v.items():
                        if p in PARTS and p in s[k]:
                            s[k][p] = {b: number(t.get(b, s[k][p][b]), -9, 9) for b in TONE}
                elif k == "edit":
                    seconds = self.remix["info"]["frames"] / RATE
                    if len(v.get("cuts", [])) > 100:
                        raise Refused("That is too many cuts.")
                    try:
                        cuts = edit.clean(v.get("cuts", s[k]["cuts"]), seconds)
                    except ValueError as e:
                        raise Refused(str(e))
                    s[k] = {"cuts": cuts, **{f: number(v.get(f, s[k][f]), 0, 10) for f in ("fade_in", "fade_out")}}
            self.replay(s)

    def replay(self, s):
        """Apply settings. The player follows all of them by itself, except cuts and fades: for those it starts again where it was."""
        going = self.playing() and s["edit"] != self.remix["settings"]["edit"]
        if going:
            self.halt()
        self.write_remix(s)
        if going and not self.at_end():
            self.play()

    def save_remix(self):
        with self.play_lock:
            if self.running():
                raise Refused("Stop the recording first.")
            if not self.remix or not self.remix_ready():
                raise Refused("The remix is not ready yet.")
            if shutil.disk_usage(TAKES).free < 2e9:
                raise Refused("The disk is nearly full.")
            n = 1
            while os.path.exists(f"{TAKES}/{self.remix['source']}-mix{n}"):
                n += 1
            new = f"{self.remix['source']}-mix{n}"
            r = subprocess.run(["nice", "-n", "10", sys.executable, "/work/scripts/remix.py", "save", self.remix["work"], f"{TAKES}/{new}"],
                               capture_output=True, text=True)
            if r.returncode:
                print("remix save:", r.stderr[-1500:])
                raise Refused("The remix could not be saved: " + (r.stderr.strip().split("\n") or [""])[-1][:200])
            self.remix["saved"] = new

    def measure(self):
        r = self.remix
        if not r or not self.remix_ready():
            raise Refused("Open a take for remixing first.")
        out = f"{r['work']}/measured.json"
        done = subprocess.run(["nice", "-n", "19", sys.executable, "/work/scripts/remix.py", "measure", r["work"], out], capture_output=True, text=True)
        try:
            with open(out) as f:
                return json.load(f)
        except (OSError, ValueError):
            print("measure:", done.stderr[-800:])
            raise Refused("The mix could not be measured.")

    def remix_state(self):
        if not self.remix:
            return None
        ready = self.remix_ready()
        return {"ready": ready, "work": self.remix["work"], "failed": self.remix["failed"], "settings": self.remix["settings"], "saved": self.remix["saved"],
                "can_lift": ready and self.remix["info"]["can_lift"], "same": not ready or self.remix["info"]["same"]}

    def playing(self):
        return bool(self.player and self.player["process"] and self.player["process"].poll() is None)

    def player_state(self):
        with self.play_lock:
            if not self.player:
                return None
            if not self.playing():
                self.halt()
            return {"name": self.player["name"], "length": round(self.player["length"], 1), "position": round(self.position(), 1), "playing": self.playing(),
                    "remix": self.remix_state()}

    def delete(self, name):
        """Removes a take for good. The page asks twice before calling this."""
        with self.lock, self.play_lock:
            folder = f"{TAKES}/{name}"
            if not re.fullmatch(r"\d{4}-\d\d-\d\d_\d{6}_[A-Za-z0-9_-]+", name) or os.path.islink(folder) or not os.path.isdir(folder):
                raise Refused("There is no take with that name.")
            if self.running() and self.folder == folder:
                raise Refused("This take is still being recorded or saved.")
            if self.player and self.player["name"] == name:
                self.stop_playing()
            shutil.rmtree(folder)
            self.waves.pop(name, None)

    def share(self, name, version, kind):
        """(path, file name) of a take in one format, made when it does not exist yet."""
        folder = f"{TAKES}/{name}"
        if (version not in VERSIONS or kind not in FORMATS or not re.fullmatch(r"[A-Za-z0-9_-]+", name) or not os.path.exists(f"{folder}/{version}.wav")
                or self.status(folder) != "saved"):
            raise Refused("There is no finished take with that name.")
        song = re.sub(r"^\d{4}-\d\d-\d\d_\d{6}_", "", name)
        title = f"{song}{VERSIONS[version]}.{kind}"
        path = f"{folder}/{title}" if kind != "wav" else f"{folder}/{version}.wav"          # the mix itself is a 24-bit WAV
        with self.share_lock:
            if self.running():
                raise Refused("Stop the recording first.")
            if not os.path.exists(path):
                r = subprocess.run(["nice", "-n", "10", sys.executable, "/work/scripts/share.py", f"{folder}/{version}.wav", path],
                                   capture_output=True, text=True)
                if r.returncode:
                    print("share:", r.stderr[-1500:])
                    raise Refused("The file could not be made.")
        return path, title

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
    return {"marshall": c["marshall"]["on"], "acoustic": c["acoustic"]["on"], "drums": c["drums"]["on"], "drums_level": c["drums"]["level"],
            "acoustic_level": c["acoustic"]["level"], "marshall_level": c["marshall"]["level"]}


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
    elif what == "remix":
        takes.open_remix(str(body.get("name") or ""))
    elif what == "remix_set":
        takes.set_remix(body)
    elif what == "remix_save":
        takes.save_remix()
    elif what == "chat":
        chat.ask(str(body.get("text") or ""))
    elif what == "chat_say":
        chat.say(body)
    elif what == "chat_undo":
        chat.undo(body.get("id"))
    elif what == "chat_apply":
        chat.apply(body.get("id"))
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
    return {"take": takes.current(), "takes": takes.list(), "player": takes.player_state(), "levels": meters.state(), "mix": mix(), "chat": chat.state(), **meters.info}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, body, kind="application/json", more={}):
        """body: bytes, something for JSON, or the size of data that the caller sends itself."""
        data = b"" if isinstance(body, int) else body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(body if isinstance(body, int) else len(data))), ("Cache-Control", "no-store"),
                     ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff"), *more.items()):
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
            elif m := re.fullmatch(r"/api/(prepare|file)/([A-Za-z0-9_-]+)/([a-z_]+)/([a-z0-9]+)", self.path):
                path, title = takes.share(*m.groups()[1:])
                size = os.path.getsize(path)
                if m[1] == "prepare":
                    return self.reply(200, {"file": title, "size": size})
                self.reply(200, size, FORMATS[m[4]], {"Content-Disposition": f'attachment; filename="{title}"'})
                with open(path, "rb") as f:         # in pieces: a long WAV is hundreds of MB
                    shutil.copyfileobj(f, self.wfile, 1 << 20)
            elif self.path in ("/api/chat/ready", "/api/chat/starting", "/api/chat/off"):
                self.reply(200, chat.collect(self.path.rsplit("/", 1)[1]))
            elif self.path == "/api/measure":
                self.reply(200, takes.measure())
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
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 100000)) or b"{}")
            act(self.path.removeprefix("/api/"), body)
            self.reply(200, state())
        except Refused as e:
            self.reply(409, {"error": str(e)})
        except (ValueError, TypeError, AttributeError) as e:
            self.reply(400, {"error": f"bad request: {e}"})


if __name__ == "__main__":
    takes, chat, done = Takes(), Chat(), threading.Event()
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
