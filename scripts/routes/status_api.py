"""One short summary of the studio for the desktop widget: what is ready, in words that fit on a small tile. The rest only reads;
the one thing kept here is whether the page, the app window and the widget are light or dark."""
import json
import os

import camera
import mics
from routes import remote_api

# lamp of a tile: on = ready, idle = there, but not in use now, off = not there


PAGE = "/work/config/look/page.json"


def theme():
    try:
        with open(PAGE) as f:
            return {"dark": json.load(f)["dark"] is True}
    except (OSError, ValueError, KeyError, TypeError):
        return {"dark": False}


def set_theme(dark):
    if not isinstance(dark, bool):
        raise ValueError("dark must be true or false")
    with open(PAGE + ".new", "w") as f:
        json.dump({"dark": dark}, f)
    os.replace(PAGE + ".new", PAGE)
    return theme()


def tile(ident, name, text, lamp, art=None):
    return {"id": ident, "name": name, "text": text, "lamp": lamp, "art": art or ident}


def voices(app, x8):
    m = app.mic_state()
    used = [(v, m[v]) for v in ("voice", "voice2") if m[v] != "off"]
    here = [x8 if not mics.wireless(mic) else m["dji"] >= int(mic[-1]) for _, mic in used]
    names = " + ".join("SM7DB" if not mics.wireless(mic) else "DJI " + mic[-1] for _, mic in used)
    art = "wireless" if mics.wireless(used[0][1]) else "voice"
    if not all(here):
        return tile("voice", "VOICE", "NO " + " + ".join(n for n, h in zip(names.split(" + "), here) if not h), "off", art)
    if all(m["muted"][v] for v, _ in used):
        return tile("voice", "VOICE", "MUTED", "idle", art)
    return tile("voice", "VOICE", names, "on", art)


def tiles(app):
    i, mix = app.meters.info, app.mix()
    x8, ep = bool(i.get("x8")), bool(i.get("ep133"))
    line = lambda ident, name, there, missing, on: tile(ident, name, missing if not there else "IN THE MIX" if on else "MUTED", "off" if not there else "on" if on else "idle")
    r, key, back = remote_api.state(app), app.lamp.state(), [g.state() for g in app.back.values()]
    out = [voices(app, x8), line("electric", "ELECTRIC", x8, "NO X8", mix["marshall"]), line("acoustic", "ACOUSTIC", x8, "NO X8", mix["acoustic"]), line("beats", "BEATS", ep, "NO EP-133", mix["drums"]),
           tile("mixer", "MIXER X8", "READY" if x8 else "NOT CONNECTED", "on" if x8 else "off")]
    seen = camera.find_device() is not None
    out.append(tile("camera", "CAMERA", "READY" if seen else "NOT CONNECTED", "on" if seen else "off"))
    out.append(tile("remote", "REMOTE", *(("CONNECTED" if r["battery"] is None else f"BATTERY {r['battery']}%", "on") if r["connected"] else ("PAIRING…", "idle") if r["pairing"]
                                         else ("ASLEEP", "idle") if r["paired"] else ("NOT PAIRED", "off") if r["running"] else ("NOT RUNNING", "off"))))
    glow = " + BG" if any(g["connected"] and g["on"] for g in back) else ""
    if not key or not key["connected"]:
        out.append(tile("light", "LIGHT", "NO HUB" if not key else "NOT REACHABLE", "off"))
    else:
        out.append(tile("light", "LIGHT", (f"{key['brightness']}%" if key["on"] else "KEY OFF") + glow, "on" if key["on"] or glow else "idle"))
    return out


def state(app):
    take, i = app.takes.current(), app.meters.info
    running = take["state"] != "idle"
    player = app.takes.player_state()
    if running:
        look, text = "recording" if take["state"] == "recording" else "saving", {"recording": "RECORDING", "saving": "SAVING THE TAKE"}.get(take["state"], "GETTING READY")
    elif player and player["playing"]:
        look, text = "on", "PLAYING A TAKE"
    elif i.get("x8") or i.get("dji"):
        look, text = "on", "TALK MODE" if app.mic_state()["talk"] else "STANDBY"
    else:
        look, text = "page", "LISTENING ONLY"
    if app.call.read()["on"] and not running:
        text = "CALL MODE"
    if not running and not app.monitoring():
        text = "MONITOR MUTED"
    with os.scandir(app.TAKES) as found:
        count = sum(d.is_dir() for d in found) - running
    lut = app.look.read()["lut"]
    return {"look": look, "text": text, "seconds": take.get("seconds"), "marks": take.get("marks", 0), "tiles": tiles(app), **theme(),
            "foot": f"{count} TAKE{'' if count == 1 else 'S'} // LOOK: {(lut or 'none').upper()}"}


def get(app, what):
    return state(app) if what == "state" else theme() if what == "theme" else None


def post(app, what, body):
    return set_theme(body.get("dark")) if what == "theme" else None
