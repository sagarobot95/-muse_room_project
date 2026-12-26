"""Runs the experts' questions on Claude and agy. Runs on the laptop itself, not in a container, because the logins are there.

It reuses the runner of Hambe (~/hambe/delegate): subscription logins only, never an API key, no tools, no memory at the provider, and a scan for secrets before anything is sent.
hambe.py (container) asks over a socket in the user's own runtime folder, one JSON object per connection: {provider, model, system, prompt, schema} -> {ok, text, error, seconds}.
It also passes a message to Laya, the small decision model on this laptop: {who: message} -> {choice, confidence}, who should do it.
Only the models in config/team.json can be asked. Only text goes out: requests, settings, take names and measurements, never sound or pictures.

usage: experts.py <socket>
"""
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

HAMBE = os.environ.get("HAMBE_DIR") or os.path.expanduser("~/hambe")
sys.path.insert(0, os.path.join(HAMBE, "delegate"))
import laya             # noqa: E402  (Hambe's)
import runners          # noqa: E402
import scanner          # noqa: E402

TEAM = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "config", "team.json")
MOST, TIMEOUT = 200_000, 75
resting = {}            # provider: until when it is left alone, after its limit was reached
slots = threading.Semaphore(4)
checked = [0.0, ""]


def allowed():
    with open(TEAM) as f:
        return {tuple(m) for k, v in json.load(f).items() if not k.startswith("_") for m in v if len(m) == 2}


def paused(provider):
    with open(TEAM) as f:
        until = json.load(f).get("_pause", {}).get(provider, "")
    return time.strftime("%Y-%m-%dT%H:%M") < until


def pause_for(error):
    """Seconds until a limit is over: "Resets in 4h34m23s", otherwise a quarter of an hour."""
    m = re.search(r"in (?:(\d+)d)? ?(?:(\d+)h)? ?(?:(\d+)m)?", error)
    d, h, minutes = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return (d * 24 + h) * 3600 + minutes * 60 + 60 if d or h or minutes else 900


WHO = {"who": {"type": "choice", "instructions": "Who in a home studio should do what the user asks?", "criteria": {
    "sound": "sound engineer: voice, guitar, drums, mix, remix, takes, volume, recording", "light": "lighting assistant: the lamp, brighter, dimmer, warmer or cooler light",
    "video": "videographer: camera picture, LUT, film look, contrast, colours", "light_and_video": "a whole visual style for the video, needs lamp and picture",
    "undo": "take back the last change", "talk": "thanks, greeting or question about the team"}}}


def billing():
    """Hambe's doctor: nothing may run on a paid API. Checked again every ten minutes."""
    if time.monotonic() - checked[0] > 600 or not checked[0] or checked[1]:
        p = subprocess.run([sys.executable, os.path.join(HAMBE, "bin", "hambe-doctor")], capture_output=True, text=True, timeout=30)
        checked[:] = time.monotonic(), "Hambe's billing check failed" if p.returncode == 1 else ""      # 2: only the local model is off
    return checked[1]


def ask(q):
    if "who" in q:
        a = (laya.decide("User message: " + str(q["who"])[:1000], WHO, timeout=5) or {}).get("who") or {}
        return {"ok": bool(a), "error": "Laya is not available", "choice": a.get("choice"), "confidence": a.get("confidence", 0)}
    who = (q["provider"], q["model"])
    if who not in allowed():
        return {"ok": False, "error": "this model is not in config/team.json"}
    if paused(who[0]):
        return {"ok": False, "error": "paused in config/team.json"}
    if resting.get(who, 0) > time.monotonic():
        return {"ok": False, "error": "its limit was reached a short while ago"}
    system, prompt, schema = str(q["system"]), str(q["prompt"]), q["schema"]
    if len(system) + len(prompt) > MOST:
        return {"ok": False, "error": "too long"}
    found = scanner.scan(system + "\n" + prompt)
    if found:
        return {"ok": False, "error": "not sent, it may hold something private: " + ", ".join(sorted({f["type"] for f in found}))}
    if billing():
        return {"ok": False, "error": billing()}
    with slots, tempfile.TemporaryDirectory(prefix="muse-expert-") as empty:
        if who[0] == "claude":
            r = runners.run_claude(prompt, who[1], empty, system, schema, timeout=TIMEOUT)
        else:
            r = runners.run_agy(system + "\n\n" + prompt, who[1], empty, json_schema=schema, timeout=TIMEOUT)
    if r["quota_hit"]:
        resting[who] = time.monotonic() + pause_for(r["error"])
    return {"ok": r["ok"], "text": r["text"], "error": r["error"][:300], "seconds": round(r["latency_s"], 1)}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            r = ask(json.loads(self.rfile.readline(2 * MOST)))
        except Exception as e:  # noqa: BLE001  (every failure is an answer: the worker then takes the next model)
            r = {"ok": False, "error": repr(e)[:300]}
        print(time.strftime("%H:%M:%S"), "ok" if r["ok"] else "failed: " + r["error"], r.get("seconds", ""), flush=True)
        self.wfile.write(json.dumps(r).encode() + b"\n")


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    path = sys.argv[1]
    if os.path.exists(path):
        os.unlink(path)
    old = os.umask(0o177)           # only this user may connect
    server = Server(path, Handler)
    os.umask(old)
    print("experts ready", flush=True)
    server.serve_forever()
