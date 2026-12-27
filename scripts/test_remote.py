"""Checks what the buttons of the remote do, with a pretend studio. No Bluetooth, no lamp, no recording."""
import os
import struct
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remote
from routes import remote_api as api

results = []


def check(name, ok, more=""):
    print("ok   " if ok else "WRONG", name, more if not ok else "")
    results.append(bool(ok))


class Refused(Exception):
    pass


class Studio:
    """Remembers what it was asked to do."""
    def __init__(self):
        self.did, self.lit, self.take, self.player, self.Refused = [], [], "idle", None, Refused
        self.key = {"connected": True, "on": True, "brightness": 50, "kelvin": 5600}
        self.takes = SimpleNamespace(begun=None, current=lambda: {"state": self.take}, running=lambda: self.take != "idle", mark=self.mark, player_state=lambda: self.player,
                                     list=lambda: [{"name": "2026-01-03_1_x", "playable": False}, {"name": "2026-01-02_1_x-mix1", "playable": True}, {"name": "2026-01-02_1_x", "playable": True}])
        self.lamp = SimpleNamespace(state=lambda: dict(self.key))

    def act(self, what, body):
        self.did.append((what, body))
        if what == "record":
            time.sleep(.2)
            self.take, self.takes.begun = "recording", time.monotonic()
        if what == "stop":
            self.take = "saving"

    def mark(self):
        if self.take != "recording":
            raise Refused("Marks can be set while a take is recorded.")
        self.did.append(("mark", {}))

    def set_light(self, new):
        self.lit.append(new)


def press(app, button, held=.02):
    api.post(app, "button", {"button": button, "down": True})
    time.sleep(held)
    api.post(app, "button", {"button": button, "down": False})
    time.sleep(.03)


a = Studio()
check("the codes of the real remote", [remote.understand(bytes.fromhex(c)) for c in ("010f", "010e", "0107", "0106", "0115", "0114", "024520", "024400", "024720", "024600")]
      == [("rec", True), ("rec", False), ("shutter", True), ("shutter", False), ("af", True), ("af", False), ("t", True), ("t", False), ("w", True), ("w", False)])
check("unknown codes", remote.understand(b"\x01\x99") is None and remote.understand(b"") is None and remote.understand(b"\x01") is None)
check("the announcement fits and says whether pairing is open", remote.announcement(True).hex() == "03006400453122ef00210000" and remote.announcement(False)[7] == 0xAF)
listed = struct.pack("HH", 0, 2) + struct.pack("H6sBBHI", 1, bytes.fromhex("665544332211"), 0x80, 0, 1, 1) + struct.pack("H6sBBHI", 2, bytes.fromhex("0605040302AA"), 0x80, 1, 1, 6)
check("who started a connection", [remote.started_here(listed, "/org/bluez/hci0/dev_" + x) for x in ("11_22_33_44_55_66", "AA_02_03_04_05_06", "AA_02_03_04_05_07")] == [True, False, None])
check("not running until the service reports", not api.state(a)["running"])
beat = lambda **k: api.post(a, "status", {"connected": True, "paired": True, "battery": 90, **k})
r = beat()
check("status", r == {"pair": False, "recording": False} and {k: api.state(a)[k] for k in ("running", "connected", "paired", "battery")} == {"running": True, "connected": True, "paired": True, "battery": 90})

api.post(a, "name", {"name": "my song"})
press(a, "rec")
press(a, "rec")                 # while it is still starting
time.sleep(.3)
check("REC starts one take, with the name from the page", a.did == [("record", {"name": "my song"})] and a.take == "recording", a.did)
press(a, "rec")
check("a double press cannot end a take", a.take == "recording")
press(a, "shutter")
check("SHUTTER marks", a.did[-1] == ("mark", {}) and api.said["ok"])
press(a, "af")
check("AF does not play into a recording", a.did[-1] == ("mark", {}) and not api.said["ok"], a.did)
check("the remote hears that a take runs", beat()["recording"] is True)
a.takes.begun -= 5
press(a, "rec")
check("REC stops it later", a.did[-1][0] == "stop" and a.take == "saving")
n = len(a.did)
press(a, "rec")
check("REC waits while the take is saved", len(a.did) == n and "still being saved" in api.said["text"])
a.take = "idle"
press(a, "shutter")
check("no mark without a take, and it says why", len(a.did) == n and not api.said["ok"] and "Marks" in api.said["text"])
press(a, "af")
check("AF plays the last finished take, not a mix of it", a.did[-1] == ("play", {"name": "2026-01-02_1_x"}), a.did[-1])
a.player = {"playing": True}
press(a, "af")
a.player = {"playing": False}
press(a, "af")
check("AF pauses and goes on", a.did[-2:] == [("pause", {}), ("play", {})])

press(a, "t")
press(a, "t")
check("T twice: 60, 70, although the lamp still says 50", a.lit == [{"brightness": 60, "on": True}, {"brightness": 70, "on": True}], a.lit)
time.sleep(api.HOLD_AFTER)
check("a short press is one step", len(a.lit) == 2)
api.goal["until"] = 0
a.lit.clear()
press(a, "w", held=1.5)
steps = [x["brightness"] for x in a.lit]
time.sleep(.5)
check("W held goes on in small steps and stops when released", steps[:3] == [40, 35, 30] and len(a.lit) == len(steps), steps)
api.goal["until"], a.key["brightness"] = 0, 8
a.lit.clear()
for _ in range(3):
    press(a, "w")
check("W: down to 1 %, then off, then nothing more", a.lit == [{"brightness": 1, "on": True}, {"on": False}] and api.said["text"] == "Remote: key light off", a.lit)
press(a, "t")
check("T right after that: on again", a.lit[-1] == {"brightness": 10, "on": True}, a.lit[-1])
api.goal["until"], a.key["brightness"] = 0, 12
a.lit.clear()
press(a, "w", held=2.2)
check("W held ends with the light off", [x.get("brightness", 0) for x in a.lit] == [2, 1, 0], a.lit)
api.goal["until"] = 0
a.key.update(on=False, brightness=1)
press(a, "t")
check("T later: on again at 10 %, not at the last glimmer", a.lit[-1] == {"brightness": 10, "on": True}, a.lit[-1])
api.goal["until"] = 0
a.key.update(on=False, brightness=35)
a.lit.clear()
press(a, "w")
press(a, "t")
check("a light that is off: W leaves it, T brings it back as it was", a.lit == [{"brightness": 35, "on": True}], a.lit)
a.key["connected"] = False
press(a, "t")
check("no lamp: it says so", len(a.lit) == 1 and "not connected" in api.said["text"])
a.key.update(connected=True, on=True, brightness=20)
api.goal["until"] = 0
a.lit.clear()
api.post(a, "button", {"button": "t", "down": True})
time.sleep(.8)
beat(connected=False)           # the connection is lost while T is held
time.sleep(.4)
n = len(a.lit)
time.sleep(.8)
check("a lost connection releases the buttons", len(a.lit) == n and not api.held, a.lit)

api.post(a, "pair", {"on": True})
check("pairing: asked for by the page, ended by the service", beat()["pair"] is True and beat(done=True)["pair"] is False)
bad = 0
for body in ({"button": "x", "down": True}, {"button": "rec"}, {"button": "rec", "down": 1}):
    try:
        api.post(a, "button", body)
    except ValueError:
        bad += 1
check("nonsense is refused", bad == 3 and api.post(a, "x", {}) is None)
api.now["seen"] = -99
try:
    api.post(a, "pair", {"on": True})
    check("no pairing without the service", False)
except Refused:
    check("no pairing without the service", api.state(a)["connected"] is False)
print(f"{sum(results)} of {len(results)} right")
sys.exit(sum(results) < len(results))
