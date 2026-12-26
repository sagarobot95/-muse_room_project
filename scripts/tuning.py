"""Tune mode for the control page: runs tune.py step by step, plays before and after, and keeps the saved tunings. See tunes.py and tune.py."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import mics
import tune
import tunes

RATE = 48000
SECONDS = tune.LENGTH - tune.PHASES[0][1]           # length of before.wav and after.wav


class Tuner:
    def __init__(self, app):
        self.app, self.lock, self.job, self.sound = app, threading.RLock(), None, None

    def refuse(self, text):
        raise self.app.Refused(text)

    # ---- The steps: listening, working, ready ----
    def begin(self, slot):
        """Checks that nothing else is going on, and gives a new job."""
        a = self.app
        if a.takes.running():
            self.refuse("Stop the recording first.")
        if a.matching.process:
            self.refuse("Wait until the microphone is matched.")
        if self.job and self.job["stage"] in ("listening", "working"):
            self.refuse("A tuning is running already.")
        if slot not in tunes.SLOTS:
            self.refuse("Choose a voice or a guitar.")
        a.takes.pause()
        self.discard()
        self.job = {"slot": slot, "kind": tunes.SLOTS[slot], "stage": "listening", "work": tempfile.mkdtemp(prefix="tune_"), "name": "", "error": "", "process": None, "busy": False, "again": False}
        return self.job

    def start(self, slot):
        with self.lock:
            m, i = mics.read(), self.app.meters.info
            mic = m.get(slot) if slot in mics.VOICES else slot
            if mic == "off":
                self.refuse("Choose a microphone for the second voice first.")
            if i.get("testing"):
                self.refuse("A test is running.")
            if mics.wireless(mic) and (i.get("dji") or 0) < int(mic[-1]):
                self.refuse(f"{mics.NAMES[mic]} is not connected.")
            if slot in mics.VOICES and mics.mixed(m) and self.app.meters.mono:
                self.refuse("The DJI receiver mixes both microphones into one track. For a separate track for each singer, set the receiver to S.")
            if not mics.wireless(mic) and not i.get("x8"):
                self.refuse("The X8 is not connected.")
            job = self.begin(slot)
            job["mic"] = mic
            threading.Thread(target=self.go, args=(job, ("listen", mic)), daemon=True).start()

    def again(self, slot, ident):
        """Works a saved tuning out again from its recording, without the singer."""
        with self.lock:
            kind = tunes.SLOTS.get(slot)
            p = tunes.read(kind, ident) if kind else None
            if not p or not os.path.exists(tunes.path(kind, ident) + "/sample.wav"):
                self.refuse("There is no recording of this tuning.")
            job = self.begin(slot)
            shutil.copy(tunes.path(kind, ident) + "/sample.wav", job["work"] + "/sample.wav")
            tune.save_json(job["work"] + "/keep.json", {"sliders": p.get("sliders")})
            job.update(name=p["name"], again=True, stage="working", mic="dji1" if p.get("mic") == "dji" else "sm7db")
            threading.Thread(target=self.go, args=(job, None), daemon=True).start()

    def run(self, job, *command):
        with self.lock:
            if job is not self.job:
                return False
            job["process"] = subprocess.Popen([sys.executable, tune.__file__, *command, job["work"]], stderr=subprocess.PIPE, text=True, start_new_session=True)
        said = job["process"].communicate()[1]
        if job["process"].returncode and job is self.job:
            try:
                job["error"] = tune.load_json(job["work"] + "/error.json")
            except (OSError, ValueError):
                print("tune:", said[-1500:])
                job["error"] = "That did not work. Please try again."
        return job is self.job and not job["error"]

    def go(self, job, listen):
        ok = not listen or self.run(job, *listen)
        if ok:
            job["stage"] = "working"
            ok = self.run(job, "work", job["kind"], job["mic"])
        if job is self.job:
            if ok:
                job["draft"] = tune.load_json(job["work"] + "/draft.json")
            job["stage"] = "ready" if ok else "failed"

    def discard(self):
        with self.lock:
            self.halt()
            job, self.job = self.job, None
            if job:
                if job["process"] and job["process"].poll() is None:
                    os.killpg(job["process"].pid, signal.SIGTERM)
                    job["process"].wait()
                shutil.rmtree(job["work"], ignore_errors=True)

    def ready(self):
        if not self.job or self.job["stage"] != "ready":
            self.refuse("There is no finished tuning to change.")
        return self.job

    # ---- Hearing and adjusting ----
    def where(self):
        """(before | after, seconds) while it plays, otherwise None."""
        s = self.sound
        if not s or s["process"].poll() is not None:
            return None
        return s["which"], min(SECONDS, s["at"] + max(0, time.monotonic() - s["since"] - .4))

    def halt(self):
        with self.lock:
            if self.where():
                os.killpg(self.sound["process"].pid, signal.SIGTERM)
                self.sound["process"].wait()
            self.sound = None

    def hear(self, which):
        """before, after or off. Changing between the two goes on at the same place."""
        with self.lock:
            if which not in ("before", "after"):
                return self.halt()
            job, now = self.ready(), self.where()
            if self.app.takes.running():
                self.refuse("Stop the recording first.")
            if not self.app.meters.info.get("headphones"):
                self.refuse("Plug headphones into the laptop first.")
            self.app.takes.pause()
            self.halt()
            at = now[1] if now and now[1] < SECONDS - .5 else 0
            self.sound = {"which": which, "at": at, "since": time.monotonic(),
                          "process": subprocess.Popen([sys.executable, "/work/scripts/play.py", f"{job['work']}/{which}.wav", str(at)], start_new_session=True)}

    def adjust(self, changes):
        with self.lock:
            job = self.ready()
            for k, v in changes.items():
                if k in job["draft"]["sliders"]:
                    low, high = tunes.SLIDERS[k]
                    v = float(v)
                    if v != v:
                        self.refuse("That is not a number.")
                    job["draft"]["sliders"][k] = round(max(low, min(high, v)), 1)
            tune.save_json(job["work"] + "/draft.json", job["draft"])
            job["dirty"] = True
            if not job["busy"]:
                job["busy"] = True
                threading.Thread(target=self.follow, args=(job,), daemon=True).start()

    def follow(self, job):
        """Makes after.wav again until it is up to date, then goes on playing with it."""
        while True:
            with self.lock:
                if job is not self.job or not job["dirty"]:
                    job["busy"] = False
                    break
                job["dirty"] = False
            if not self.run(job, "render", job["kind"], job["mic"]):
                job["error"], job["busy"] = "", False
                return
        with self.lock:
            now = self.where()
            if job is self.job and now and now[0] == "after":
                self.hear("after")

    # ---- Saved tunings ----
    def save(self, name, replace):
        with self.lock:
            job, name = self.ready(), " ".join(str(name).split())[:40]
            if not name:
                self.refuse("Give it a name first, for example the name of the singer.")
            ident = tunes.identity(name)
            if tunes.read(job["kind"], ident) and not replace:
                self.refuse(f"There is a tuning called {name} already. Choose another name, or replace it.")
            if self.app.takes.running():
                self.refuse("Stop the recording first.")
            p = {k: v for k, v in job["draft"].items() if k != "notes"}
            tunes.save(job["kind"], {"name": name, "made": time.strftime("%Y-%m-%d"), "notes": job["draft"]["notes"], **p}, job["work"] + "/sample.wav")
            slot = job["slot"]
            self.discard()
            self.use(slot, ident)

    def use(self, slot, ident):
        """Choose a tuning for a voice or guitar, or "" for the user's own settings."""
        if self.app.takes.running():
            self.refuse("Stop the recording first.")
        if slot not in tunes.SLOTS or ident and not tunes.read(tunes.SLOTS[slot], ident):
            self.refuse("There is no such tuning.")
        with self.app.config_lock:
            m = mics.read()
            m["presets"][slot] = ident
            mics.write(m)                   # the chains read their settings again whenever this file is written

    def delete(self, slot, ident):
        kind = tunes.SLOTS.get(slot)
        if not kind or not tunes.read(kind, ident):
            self.refuse("There is no such tuning.")
        if self.app.takes.running():
            self.refuse("Stop the recording first.")
        with self.app.config_lock:
            m = mics.read()
            m["presets"] = {s: "" if tunes.SLOTS[s] == kind and i == ident else i for s, i in m["presets"].items()}
            mics.write(m)
        tunes.delete(kind, ident)

    def act(self, what, body):
        slot, ident = str(body.get("slot") or ""), str(body.get("id") or "")
        todo = {"start": lambda: self.start(slot), "again": lambda: self.again(slot, ident), "cancel": self.discard, "hear": lambda: self.hear(body.get("which")),
         "adjust": lambda: self.adjust({k: v for k, v in body.items() if k in tunes.SLIDERS}), "save": lambda: self.save(body.get("name") or "", body.get("replace") is True),
         "use": lambda: self.use(slot, ident), "delete": lambda: self.delete(slot, ident)}.get(what)
        if not todo:
            self.refuse("Unknown request.")
        todo()

    def state(self):
        out = {"stage": "idle", "saved": tunes.listing(), "used": mics.read()["presets"]}
        job = self.job
        if not job:
            return out
        out |= {k: job[k] for k in ("slot", "kind", "stage", "name", "error", "busy", "again")}
        if job["stage"] == "listening":
            out |= {"phase": "wait", "left": tune.LENGTH}
            try:
                gone = time.time() - os.path.getmtime(job["work"] + "/listening")
                out["left"] = max(0, round(tune.LENGTH - gone))
                for name, seconds in tune.PHASES:
                    if gone < seconds:
                        out |= {"phase": name, "phase_left": max(1, round(seconds - gone))}
                        break
                    gone -= seconds
            except OSError:
                pass
        if job["stage"] == "ready":
            now = self.where()
            out |= {"notes": job["draft"]["notes"], "sliders": job["draft"]["sliders"], "playing": now[0] if now else None}
        return out
