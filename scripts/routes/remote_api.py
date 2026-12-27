"""The Bluetooth remote (Ulanzi AS006): what its five buttons do. remote.py receives them and sends them here.

REC      starts a take, stops it. Not in the first 1.5 s of a take, so that a double press cannot end it.
SHUTTER  marks this moment of the take
AF       plays or pauses the open take, or the last one when none is open
T, W     key light up, down: 10 % for a press, on and on while held. W goes down to 1 % and then switches it off, T switches it on. Never another lamp.
"""
import re
import threading
import time

BUTTONS = ("rec", "shutter", "af", "t", "w")
GUARD, STEP, HOLD_AFTER, HOLD_STEP, HOLD_EVERY, LONGEST = 1.5, 10, 0.6, 5, 0.35, 8
lock = threading.Lock()
now = {"seen": -99.0, "connected": False, "battery": None, "pairing": False, "paired": False, "trouble": ""}
held = {}                   # button: number of the press, as long as it is held
said = {"id": 0, "text": "", "ok": True}
wish = {"pair_until": 0.0, "name": ""}
goal = {"value": None, "until": 0.0}
count, busy = 0, threading.Lock()


def running():
    return time.monotonic() - now["seen"] < 7


def state(app):
    up = running()
    return {"running": up, "connected": up and now["connected"], "paired": up and now["paired"], "battery": now["battery"] if up and now["connected"] else None,
            "pairing": up and now["pairing"], "trouble": now["trouble"] if up else "", "name": wish["name"], "said": dict(said)}


def say(text, ok=True):
    with lock:
        said.update(id=said["id"] + 1, text=text, ok=ok)


def rec(app):
    if not busy.acquire(blocking=False):            # the last press is still at work: starting takes a few seconds
        return
    try:
        take = app.takes.current()
        if take["state"] == "recording":
            if time.monotonic() - (app.takes.begun or 0) < GUARD:
                return
            app.act("stop", {})
            say("Remote: saving the take")
        elif take["state"] == "idle":
            app.act("record", {"name": wish["name"]})
            say("Remote: recording")
        else:
            say("Remote: one moment, the last take is still being saved", False)
    finally:
        busy.release()


def shutter(app):
    app.takes.mark()
    say("Remote: mark")


def af(app):
    if app.takes.running():
        raise app.Refused("Stop the recording first.")
    player = app.takes.player_state()
    if player and player["playing"]:
        app.act("pause", {})
        return say("Remote: pause")
    if player:
        app.act("play", {})
        return say("Remote: play")
    last = next((t["name"] for t in app.takes.list() if t["playable"] and not re.search(r"-mix\d+$", t["name"])), None)
    if not last:
        raise app.Refused("There is no take to play yet.")
    app.act("play", {"name": last})
    say("Remote: playing the last take")


def dim(app, way, step):
    """Counts from the last wish, because the lamp reports late. True as long as there is somewhere to go."""
    key = app.lamp.state()
    if not key or not key["connected"]:
        raise app.Refused("The key light is not connected.")
    with lock:
        fresh = goal["value"] if time.monotonic() < goal["until"] else None
        if fresh is None and not key["on"]:
            if way < 0:
                return False
            value = max(STEP, key["brightness"])        # up: it comes back as it was, but not as the last glimmer before W switched it off
        else:
            at = key["brightness"] if fresh is None else fresh
            value = 0 if way < 0 and at <= 1 else max(1, min(100, at + way * step))        # 0 is off
            if value == at:
                return False
        goal.update(value=value, until=time.monotonic() + 4)
    app.set_light({"brightness": value, "on": True} if value else {"on": False})
    say(f"Remote: key light {value}%" if value else "Remote: key light off")
    return value > 0


def hold(app, button, press):
    way, began = (1 if button == "t" else -1), time.monotonic()
    more = dim(app, way, STEP)
    time.sleep(HOLD_AFTER)
    while more and held.get(button) == press and time.monotonic() - began < LONGEST:         # LONGEST: a release that got lost
        more = dim(app, way, HOLD_STEP)
        time.sleep(HOLD_EVERY)


def act(app, button, press):
    try:
        hold(app, button, press) if button in "tw" else {"rec": rec, "shutter": shutter, "af": af}[button](app)
    except app.Refused as e:
        say("Remote: " + str(e), False)


def get(app, what):
    return state(app) if what == "state" else None


def post(app, what, body):
    global count
    if what == "button":                            # from remote.py
        button, down = body.get("button"), body.get("down")
        if button not in BUTTONS or not isinstance(down, bool):
            raise ValueError("no such button")
        if not down:
            held.pop(button, None)
        elif button not in held:
            count += 1
            held[button] = count
            threading.Thread(target=act, args=(app, button, count), daemon=True).start()
    elif what == "status":                          # from remote.py, every 2 s. The answer tells it what to do and what the remote's lamp should show
        b = body.get("battery")
        now.update(seen=time.monotonic(), connected=body.get("connected") is True, paired=body.get("paired") is True, pairing=body.get("pairing") is True,
                   battery=max(0, min(100, int(b))) if b is not None else None, trouble=str(body.get("trouble") or "")[:200])
        if not now["connected"]:
            held.clear()
        if body.get("done") is True:
            wish["pair_until"] = 0.0
        return {"pair": time.monotonic() < wish["pair_until"], "recording": app.takes.current()["state"] == "recording"}
    elif what == "pair":
        if body.get("on") is True and not running():
            raise app.Refused("The remote's service is not running. ./muse_room.sh ui starts it.")
        wish["pair_until"] = time.monotonic() + 120 if body.get("on") is True else 0.0
    elif what == "name":                            # the page keeps the name of the next take
        wish["name"] = str(body.get("name") or "")[:40]
    else:
        return None
    return state(app)
