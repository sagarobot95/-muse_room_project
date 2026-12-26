"""The key light (Zhiyun Molus G60) and the background lights, through the user's light hub: a phone on the home network that talks Bluetooth to them.

The hub's address is in MUSE_LIGHT_HUB in the file .env, which stays on this laptop. Without it the page shows no light.
The background lights are lamps of the home. Only the groups named in MUSE_BG_LIGHTS are ever read or changed: leave all others alone.
"""
import json
import os
import re
import statistics
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

WARMEST, COLDEST = 2700, 6500           # kelvin, limits of the light


class LightError(Exception):
    """The text is shown to the user."""


def whole(v, low, high, name):
    try:
        v = float(v)
        return max(low, min(high, round(v)))
    except (TypeError, ValueError, OverflowError):
        raise LightError(f"{name} must be a number.")


def clean(new):
    """A wish from the page or Hambe, as {on, brightness, kelvin}, checked and within the limits. Brightness 0 means off."""
    out = {}
    if new.get("brightness") is not None:
        out["brightness"] = whole(new["brightness"], 0, 100, "Brightness")
    if new.get("kelvin") is not None:
        out["kelvin"] = round(whole(new["kelvin"], WARMEST, COLDEST, "Colour") / 100) * 100       # the light has steps of 100 K
    if new.get("on") is not None:
        if not isinstance(new["on"], bool):
            raise LightError("On must be true or false.")
        out["on"] = new["on"]
    if out.get("brightness") == 0:
        out["on"] = False
    if out.get("on") is False:
        out.pop("brightness", None)
    if not out:
        raise LightError("Say what to change: on, brightness or kelvin.")
    return out


def differences(a, b, name="Key light"):
    """The changes between two states in plain words."""
    out = []
    if a["on"] != b["on"]:
        out.append(f"{name} on at {b['brightness']}%" if b["on"] else f"{name} off")
    elif b["on"] and a["brightness"] != b["brightness"]:
        out.append(f"{name} {a['brightness']}% → {b['brightness']}%")
    if a["kelvin"] != b["kelvin"]:
        out.append(f"{name} {a['kelvin']} K → {b['kelvin']} K")
    return out


def background(hub=None, names=None):
    """{name of the group: Group} for the lamps the user named as background lights."""
    names = os.environ.get("MUSE_BG_LIGHTS", "") if names is None else names
    return {n: Group(n, hub) for n in dict.fromkeys(re.findall(r"[A-Za-z0-9_-]+", names))}


class Light:
    path, start = "/g60", {"connected": False, "on": False, "brightness": 50, "kelvin": 5600}

    def __init__(self, hub=None):
        self.hub = (os.environ.get("MUSE_LIGHT_HUB", "") if hub is None else hub).strip().rstrip("/")
        self.lock, self.changes, self.now = threading.Lock(), 0, None

    def watch(self):
        """Follows changes made elsewhere: the hub's own page, Apple Home, the light's knobs."""
        while self.hub:
            count = self.changes
            try:
                got = self.request(self.path + "/state", timeout=4)
            except LightError:
                got = None
            with self.lock:
                if count == self.changes:           # else a change was made meanwhile, and this answer may be older than it
                    self.now = got
            time.sleep(2)

    def request(self, path, body=None, timeout=5):
        try:
            data = None if body is None else json.dumps(body).encode()
            with urllib.request.urlopen(urllib.request.Request(self.hub + path, data, {"Content-Type": "application/json"}), timeout=timeout) as r:
                return self.understand(json.load(r))
        except urllib.error.HTTPError as e:
            raise LightError(f"The light hub refused this (error {e.code}).")
        except (OSError, ValueError, KeyError, TypeError):
            raise LightError("The light hub is not answering. Is its phone on and in the same Wi-Fi?")

    def understand(self, s):
        on = bool(s["power"])
        # while it is off, brightness is the value that On brings back
        return {"connected": bool(s["connected"]), "on": on, "brightness": int(s["brightness"] if on else s.get("last_nonzero_brightness") or 50), "kelvin": int(s["cct_kelvin"])}

    def state(self):
        """None without a hub. connected is False when the hub or the light cannot be reached."""
        if not self.hub:
            return None
        return dict(self.now or self.start)

    def send(self, patch, wait):
        with self.lock:
            self.changes += 1
            mine = self.changes
        try:
            got = self.request(self.path + "/set" + ("?wait=1" if wait else ""), patch, 18 if wait else 5)
        except LightError:
            with self.lock:
                self.now = None
            raise
        with self.lock:
            self.changes += 1
            if self.changes == mine + 1:            # a newer change knows better
                self.now = got
        if wait and not got["connected"]:
            raise LightError("The hub cannot reach this light. Is it switched on at its power switch?")

    def set(self, new, wait=False):
        """wait: come back when the light has got it, otherwise at once (for sliders)."""
        if not self.hub:
            raise LightError("No light hub is set up.")
        new, patch = clean(new), {}
        if "kelvin" in new:
            patch["cct_kelvin"] = new["kelvin"]
        if new.get("on") is False:
            if patch:                               # the hub ignores a colour that comes together with off
                self.send(patch, True)
            return self.send({"power": False}, wait)
        if "brightness" in new:
            patch["brightness"] = new["brightness"]
        if "on" in new or "brightness" in new:      # always say on: the hub joins quick changes, and an earlier off would win
            patch["power"] = True
        self.send(patch, wait)


class Group(Light):
    """Lamps of the home that light the background, changed together."""

    def __init__(self, name, hub=None):
        super().__init__(hub)
        self.id, self.path = name, "/groups/" + name
        self.start = {"id": name, "name": name.replace("_", " ").capitalize(), "connected": False, "on": False, "brightness": 50, "kelvin": 4000, "mixed": False, "lamps": []}

    def understand(self, s):
        # Some lamps report a colour far outside their range. That says nothing about the light, so it does not count.
        lamps = [{"id": int(n), "on": bool(m["power"]), "brightness": max(1, min(100, int(m["brightness"]))),
                  "kelvin": int(m["cct_kelvin"]) if WARMEST <= m["cct_kelvin"] <= COLDEST else None}
                 for n, m in ((k.rsplit("_", 1)[-1], m) for k, m in s["member_states"].items())]
        lit = [m for m in lamps if m["on"]] or lamps
        colours = [m["kelvin"] for m in lit if m["kelvin"]]
        return {"id": self.id, "name": str(s.get("name") or self.start["name"])[:40], "connected": int(s["connected_count"]) > 0, "on": bool(s["power"]),
                "brightness": round(statistics.mean(m["brightness"] for m in lit)), "kelvin": round(statistics.median(colours) / 100) * 100 if colours else 4000,
                "mixed": len({(m["on"], m["brightness"], m["kelvin"]) for m in lamps}) > 1, "lamps": lamps}

    def differences(self, was):
        now = self.state()
        plain = lambda lamps: [(m["on"], m["brightness"], m["kelvin"]) for m in lamps or []]
        return differences(was, now, now["name"]) or ([now["name"] + ": its lamps now match"] if plain(was.get("lamps")) != plain(now["lamps"]) else [])

    def restore(self, was):
        """Back to an earlier state, each lamp to its own. A colour that a lamp did not report properly cannot be brought back."""
        def one(m):
            patch = {"power": True, "brightness": m["brightness"], **({"cct_kelvin": m["kelvin"]} if m["kelvin"] else {})} if m["on"] else {"power": False}
            try:
                urllib.request.urlopen(urllib.request.Request(f"{self.hub}/bulbs/{int(m['id'])}/set?wait=1", json.dumps(patch).encode(), {"Content-Type": "application/json"}), timeout=18).read()
            except OSError:
                raise LightError("The light hub did not bring back every lamp.")
        mine = {m["id"] for m in self.state()["lamps"]}
        lamps = [m for m in was.get("lamps") or [] if m["id"] in mine]          # never a lamp of another group
        if not lamps:
            return self.set({k: was[k] for k in ("on", "brightness", "kelvin")}, True)
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(one, lamps))
        got = self.request(self.path + "/state")
        with self.lock:
            self.changes += 1
            self.now = got
