"""Hambe and the team: the other side of the chat on the control page. Runs in its own container.

Hambe, the language model on this laptop (colibri, 127.0.0.1:8000), reads each message and gives the job to one or more experts (AGENTS): sound engineer, lighting assistant,
videographer. The experts run on Claude and agy for now, through experts.py, with the local model as the last resort (config/team.json). Each has its own guide (config/agents/), its own
tools and its own memory of earlier jobs. Lighting works before the videographer, who can ask it for a change.
The tools use the same page requests as the buttons, and the page decides what is allowed. Claude and agy get text only: requests, settings, take names, measurements. Sound and
pictures never leave the laptop.
memory/ (private, not in git) holds what each expert learned about the user (sound.md, light.md, video.md) and journal.jsonl: every job with its whole exchange and what the user did
with it, so that a local model can be trained on it later.

hambe.py            answer the chat
hambe.py --check    exits 0 when the page has heard from Hambe lately
"""
import base64
import json
import os
import re
import struct
import socket
import sys
import time
import urllib.error
import urllib.request
import uuid

import look

PAGE = "http://127.0.0.1:8770/api/"
MODEL = "http://127.0.0.1:8000/v1/"
CAMERA = "http://127.0.0.1:8771/live"
GUIDES = "/work/config/agents/"
TEAM, MEMORY, EXPERTS = "/work/config/team.json", "/work/memory/", "/run/experts/experts.sock"
PARTS = ("voice", "voice2", "acoustic", "marshall", "drums")        # voice2: a second singer, only on some takes
ROUNDS = 8
CLAIM = re.compile(r"\b(?:I|we)(?:'ve| have)?(?: just| also| now)? (?:turned|raised|lowered|increased|decreased|reduced|boosted|added|made|cut|removed|trimmed|put|moved|placed|muted|unmuted|"
                   r"switched|set|brought|lifted|undid|undone|restored|reverted|reset|saved|opened|proposed|changed|adjusted|applied)\b|→|\bnow [+\d.]+ ?dB (?:louder|quieter)|\b(?:is|are|'s) now (?:\w+ )?(?:louder|quieter|brighter|dimmer|warmer|cooler)\b", re.I)


class Problem(Exception):
    pass


def call(url, body=None, timeout=60):
    data = None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, {"Content-Type": "application/json"}), timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            error = json.load(e)["error"]
            raise Problem(error if isinstance(error, str) else error.get("message", "refused"))
        except (ValueError, KeyError, AttributeError):
            raise Problem(f"error {e.code}")


def page(what, **body):
    return call(PAGE + what, None if what in ("state", "measure") or what.startswith("chat/") else body)


def frame(settle=1.5):
    """A picture from the camera, after the light had time to change."""
    try:
        with urllib.request.urlopen(CAMERA, timeout=8) as r:
            end, data = time.monotonic() + settle, b""
            while time.monotonic() < end or data[:2] != b"\xff\xd8":
                data = r.read(struct.unpack("<I", r.read(4))[0])
                if data[:1] == b"{" and time.monotonic() > end:
                    raise Problem(json.loads(data)["problem"])
            return data
    except (OSError, struct.error):
        raise Problem("The camera view is not running.")


def tool(name, text, required=(), /, **properties):
    return {"type": "function", "function": {"name": name, "description": text,
                                             "parameters": {"type": "object", "properties": properties, "required": list(required)}}}


num = lambda text: {"type": "number", "description": text}
pick = lambda *v: {"type": "string", "enum": list(v)}
TOOLS = [
    tool("change_mix", "Change volume or tone of instruments in the open remix, in steps from the current value.", ["changes"],
         changes={"type": "array", "items": {"type": "object", "required": ["part", "what", "by"], "properties": {
             "part": pick(*PARTS), "what": pick("volume", "low", "mid", "high"), "by": num("dB: positive is more, negative is less")}}}),
    tool("switch", "Turn something in the open remix on or off. voice_now is the voice sound the user chose lately, 3d is the headphone version.",
         ["name", "on"], name=pick(*PARTS, "voice_now", "3d"), on={"type": "boolean"}),
    tool("set_lift", "How many dB the guitar rises while the voice is silent, 0 to 10.", ["db"], db=num("new value, not a step")),
    tool("place", "Move an instrument around the listener. Only heard when 3d is on.", ["part"], part=pick(*PARTS),
         azimuth=num("0 front, 90 left, -90 right, 180 behind"), width=num("0 one point, 180 very wide"), height=num("-40 to 90")),
    tool("trim", "Remove a stretch of the song, set fades, or put everything back. Times are seconds in the original take.", ["action"],
         action=pick("remove", "fades", "put_back"), start=num("remove: from"), end=num("remove: to; leave out for the end of the song"), fade_in=num("seconds"), fade_out=num("seconds")),
    tool("open_take", "Open a take for remixing. Closes the one that is open.", ["name"], name={"type": "string", "description": "name from the list of takes"}),
    tool("reset", "Put all remix settings back to where this remix started."),
    tool("play", "Play the open remix in the laptop headphones.", at=num("seconds; leave out to continue")),
    tool("save", "Save the open remix as a new take. Only when the user asks."),
    tool("set_light", "Change the key light, the lamp that lights the user. Give only what should change. Works without an open remix.",
         on={"type": "boolean"}, brightness=num("new value in percent, 1 to 100, not a step"), kelvin=num("new colour, 2700 warm to 6500 cold, not a step")),
    tool("set_background", "Change the background lights, lamps of the room behind and around the user. Give only what should change.",
         lamps={"type": "string", "description": "name of one group from the state, or all"}, on={"type": "boolean"}, brightness=num("new value in percent, 1 to 100, not a step"), kelvin=num("new colour, 2700 warm to 6500 cold, not a step")),
    tool("look_at_picture", "See the camera's picture as it is now, with the look and picture settings, and get its measurements. Works without an open remix."),
    tool("set_picture", "Change the look of the camera picture: LUT and picture controls. All numbers are new values, not steps; 0 is unchanged. Give only what should change.",
         look={"type": "string", "description": "name of a look from the list, or none"}, strength=num("of the look, 0 to 100"), exposure=num("-2 to 2 stops"), contrast=num("-100 to 100"),
         highlights=num("bright areas, -100 to 100"), shadows=num("dark areas, -100 darker to 100 lighter"), fade=num("faded, matte blacks, 0 to 100"),
         saturation=num("-100 to 100"), warmth=num("-100 cooler to 100 warmer")),
    tool("check_inputs", "Listen to the microphone and instrument inputs for 4 seconds and get their peak levels. The user should sing or play meanwhile."),
    tool("adjust_tune", "Change the tuning of a singer or guitar that is being made in tune mode. Only when the state says that a tuning is open.", ["what", "by"],
         what=pick("warmth", "clarity", "reverb", "level"), by=num("step in dB: positive is more, negative is less")),
    tool("remember", "Keep one lasting preference of the user for all later jobs: something they say they always or never want, or like in general. Not the change of today.", ["preference"],
         preference={"type": "string", "description": "one short sentence with exact values if there are any"}),
    tool("forget", "Drop a remembered preference that the user takes back or that is no longer true.", ["number"], number={"type": "integer", "description": "its number in the list"}),
    tool("ask_lighting", "Ask the lighting assistant to change the key light (never the room lamps: suggest those to the user), when the picture needs more, less, warmer or cooler light. Once per job.", ["request"],
         request={"type": "string", "description": "what you need, in one sentence"}),
    tool("propose_live", "Propose a new level for future recordings and monitoring. The user must press a button to accept.", ["part", "by"],
         part=pick("acoustic", "marshall", "drums"), by=num("step in dB")),
]

# In the order in which they work.
AGENTS = {
    "sound": {"title": "Sound engineer", "guides": ("sound",), "tools": ("change_mix", "switch", "set_lift", "place", "trim", "open_take", "reset", "play", "save", "check_inputs", "propose_live", "adjust_tune", "remember", "forget")},
    "light": {"title": "Lighting assistant", "guides": ("light", "style"), "tools": ("set_light", "set_background", "look_at_picture", "remember", "forget")},
    "video": {"title": "Videographer", "guides": ("video", "style"), "tools": ("set_picture", "look_at_picture", "ask_lighting", "remember", "forget")},
}
READ = ("look_at_picture", "check_inputs", "open_take", "ask_lighting")       # their results have to be read before the job is finished
LEAD = [
    tool("assign", "Give the message to one or more experts.", ["jobs"], jobs={"type": "array", "items": {"type": "object", "required": ["expert", "job"], "properties": {
        "expert": pick(*AGENTS), "job": {"type": "string", "description": "what this expert should do, in one sentence"}}}}),
    tool("undo", "Take back the last change of the team."),
]


def number(v, name="number"):
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Problem(f"{name} must be a number")
    if v != v or abs(v) > 1e6:
        raise Problem(f"{name} must be a number")
    return v


def true(v):
    return v if isinstance(v, bool) else str(v).lower() in ("true", "on", "1", "yes")


def short(take):
    return re.sub(r"^\d{4}-\d\d-\d\d_\d{6}_", "", take)


class Turn:
    """One message of the user and everything done to answer it."""

    past = {}           # text of an earlier answer: [(expert, its job, its report, tools really used)], the memory of the experts
    history = []        # (work folder, settings, light, look, background) before each earlier change, for "undo". What was not changed is None

    def __init__(self):
        self.state = page("state")
        self.before, self.work, self.live, self.notes, self.light, self.look, self.picture = None, None, {}, [], None, None, None
        self.background = {}        # {group: its state before this turn}
        self.model, self.work_done, self.helped, self.asked, self.undone, self.agent, self.id, self.down, self.engine, self.closed = None, [], [], False, False, None, uuid.uuid4().hex, set(), {}, None      # work_done: as in past; helped: jobs for another expert

    def remix(self):
        r = (self.state.get("player") or {}).get("remix")
        if not r:
            raise Problem("No remix is open. Use open_take first.")
        if not r["ready"]:
            raise Problem("The remix is not ready.")
        return r

    def set(self, **settings):
        r = self.remix()
        if self.before is None or self.work != r["work"]:
            self.before, self.work = r["settings"], r["work"]
        self.state = page("remix_set", settings={"hear_original": False, **settings})
        return "Done. Now: " + self.settings() + "".join("\n" + x for x in self.measured())

    def measured(self):
        try:
            m = page("measure")
        except Problem:
            return []
        return [text + ": " + ", ".join(f"{k} {v:+.0f} dB" for k, v in m[key].items()) for key, text in (
            ("while_singing_vs_voice", "Measured while singing, against the voice"),
            ("between_singing_vs_sung_voice", "Measured between sung lines, against the sung voice"), ("vs_loudest", "Measured against the loudest")) if m.get(key)]

    def settings(self):
        s = self.remix()["settings"]
        tone = s.get("tone") or {}
        out = [f"{p} {'on' if s[p]['on'] else 'OFF'} {s[p]['db']:+g} dB" + (" (tone " + ", ".join(f"{k} {v:+g}" for k, v in tone[p].items() if v) + ")" if any(tone.get(p, {}).values()) else "")
               for p in PARTS if p in s]
        out.append(f"guitar lift {s.get('lift', 0):g} dB")
        if "voice_now" in s:
            out.append(f"voice_now {'on' if s['voice_now'] else 'available, off'}")
        if "space" in s:
            z = s["space"]
            out.append("3d on: " + ", ".join(f"{p} azimuth {z[p]['az']:g} width {z[p]['width']:g} height {z[p]['el']:g}" for p in PARTS if p in z) if z["on"] else "3d off")
        e = s.get("edit") or {}
        if e.get("cuts"):
            out.append("removed " + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in e["cuts"]))
        if e.get("fade_in") or e.get("fade_out"):
            out.append(f"fade in {e['fade_in']:g} s, fade out {e['fade_out']:g} s")
        return "; ".join(out)

    def describe(self, agent):
        """The current state, as far as this expert needs it."""
        self.state = page("state")
        s = self.state
        lamp = ["Key light: " + (self.lamp() if s.get("light") else "no light hub is set up"), "Background lights: " + self.rooms()]
        seen = ["Picture: " + self.shown()] if s.get("look") else []
        if agent == "light":
            return "\n".join(lamp + seen)
        if agent == "video":
            return "\n".join(seen + ["Looks you can use: " + ", ".join(look.looks())] + lamp)
        lines, p = [], s.get("player")
        if p and p.get("remix") and p["remix"]["ready"]:
            lines.append(f"Open remix of: {short(p['name'])}, {p['length']:.0f} s long, {'playing' if p['playing'] else 'paused'} at {p['position']:.0f} s")
            lines.append("Settings: " + self.settings())
            lines += self.measured()
        else:
            lines.append("No remix is open.")
        m = s["mix"]
        lines.append("Live sound for new recordings: " + ", ".join(f"{k} {'on' if m[k] else 'off'} at {m[k + '_level']:g} dB" for k in ("acoustic", "marshall", "drums")))
        t = s.get("tune") or {}
        if t.get("stage") == "ready":
            lines.append(f"A TUNING IS OPEN for the {t['slot']}{' of ' + t['name'] if t['name'] else ''}, so the user talks about this: "
                         + ", ".join(f"{k} {v:+g} dB" for k, v in t["sliders"].items()) + ". Found: " + " ".join(t["notes"]))
        v = s.get("mics") or {}
        if v.get("voice", "sm7db") != "sm7db" or v.get("voice2", "off") != "off":
            lines.append(f"Microphones: voice {v['voice']}, second voice {v['voice2']}" + (" (a second singer)" if v["voice2"] != "off" else ""))
        if quiet := [w for k, w in (("voice", "voice"), ("voice2", "second voice")) if (v.get("muted") or {}).get(k)]:
            lines.append("Muted by the user in the live mix: " + " and ".join(quiet))
        if v.get("talk"):
            lines.append("Talk mode is on: the user switched the reverb of the voices off. Only the user can switch it back, with TALK MODE in the record window.")
        lines.append("Takes, newest first: " + ", ".join(short(t["name"]) + (f" ({t['length']})" if t["length"] else "") for t in s["takes"][:12] if t["remixable"]))
        return "\n".join(lines)

    # ---- the tools
    def change_mix(self, changes=()):
        s, new = self.remix()["settings"], {}
        if isinstance(changes, str):
            changes = json.loads(changes)
        if isinstance(changes, dict):
            changes = [changes]
        if not changes:
            raise Problem("changes is empty")
        for c in changes:
            p, what, by = c.get("part"), c.get("what"), max(-8, min(8, number(c.get("by"), "by")))
            if p not in PARTS or p not in s:
                raise Problem(f"This take has no {p}. It has: " + ", ".join(q for q in PARTS if q in s))
            if what == "volume":
                if not s[p]["on"]:
                    raise Problem(f"{p} is off in this remix. Switch it on first if the user wants it.")
                v = new.setdefault(p, {"db": s[p]["db"]})
                v["db"] = max(-20, min(12, v["db"] + by))
            elif what in ("low", "mid", "high"):
                v = new.setdefault("tone", {}).setdefault(p, dict(s["tone"][p]))
                v[what] = max(-9, min(9, v[what] + by))
            else:
                raise Problem("what must be volume, low, mid or high")
        return self.set(**new)

    def switch(self, name=None, on=None):
        s, on = self.remix()["settings"], true(on)
        key = {"3d": "space"}.get(name, name)
        if key not in s or key not in (*PARTS, "voice_now", "space"):
            raise Problem(f"{name} is not available in this take")
        return self.set(**{key: on if key == "voice_now" else {"on": on}})

    def set_lift(self, db=None):
        if not self.remix()["can_lift"]:
            raise Problem("This take has no singing to lift the guitar around.")
        return self.set(lift=number(db, "db"))

    def place(self, part=None, azimuth=None, width=None, height=None):
        z = self.remix()["settings"].get("space")
        if not z or part not in z:
            raise Problem(f"{part} cannot be placed in this take")
        new = {k: number(v, k) for k, v in (("az", azimuth), ("width", width), ("el", height)) if v is not None}
        if not new:
            raise Problem("Give azimuth, width or height.")
        return self.set(space={part: new}) + ("" if z["on"] else " 3d is off, so this is not heard yet.")

    def trim(self, action=None, start=None, end=None, fade_in=None, fade_out=None):
        e = self.remix()["settings"]["edit"]
        if action == "put_back":
            return self.set(edit={"cuts": []})
        if action == "remove":
            a, b = number(start or 0, "start"), number(self.state["player"]["length"] if end is None else end, "end")
            if start is None and end is None:
                raise Problem("Give start, end or both.")
            if not 0 <= a < b:
                raise Problem("start must be before end")
            return self.set(edit={"cuts": [*e["cuts"], [a, b]]})
        new = {k: number(v, k) for k, v in (("fade_in", fade_in), ("fade_out", fade_out)) if v is not None}
        if action != "fades" or not new:
            raise Problem("Use remove with start and end, fades with fade_in or fade_out, or put_back.")
        return self.set(edit=new)

    def open_take(self, name=None):
        names = [t["name"] for t in self.state["takes"] if t["remixable"]]
        want = str(name).strip()
        found = [n for n in names if want in (n, short(n))]
        if not found:
            raise Problem("There is no such take. Takes: " + ", ".join(short(n) for n in names[:12]))
        self.state = page("remix", name=found[0])
        for _ in range(180):
            r = (self.state.get("player") or {}).get("remix")
            if not r or r["failed"]:
                raise Problem("This take could not be prepared.")
            if r["ready"]:
                self.before = None
                self.notes.append(f"Opened {short(found[0])}")
                return "Open. " + self.describe("sound")
            time.sleep(0.5)
            self.state = page("state")
        raise Problem("This take is still being prepared.")

    def lamp(self):
        z = self.state["light"]
        return ("on" if z["on"] else "off") + f", brightness {z['brightness']}%, {z['kelvin']} K" + ("" if z["connected"] else ", NOT REACHABLE")

    def rooms(self):
        return "; ".join(f"{g['name']} " + ("on" if g["on"] else "off") + f", {g['brightness']}%, {g['kelvin']} K" + (", its lamps differ" if g["mixed"] else "") + ("" if g["connected"] else ", NOT REACHABLE")
                         for g in self.state.get("background") or []) or "none are set up"

    def set_background(self, lamps="all", on=None, brightness=None, kelvin=None):
        groups = self.state.get("background") or []
        if not groups:
            raise Problem("No background lights are set up, so there are none to control.")
        if self.asked:                          # the videographer asked, not the user: other people use these lamps
            raise Problem("Only the user can ask for a change of the background lights. Leave them, and suggest it in your answer.")
        wish = [w for w in re.findall(r"[a-z]+", str(lamps).lower()) if w not in ("light", "lights", "lamp", "lamps", "the", "group", "living", "room", "background")]
        chosen = groups if not wish or "all" in wish else [g for g in groups if set(wish) & set(re.findall(r"[a-z]+", (g["name"] + " " + g["id"]).lower()))]
        if not chosen:
            raise Problem("There is no such background light. There are: " + ", ".join(g["name"] for g in groups))
        new = {k: number(v, k) for k, v in (("brightness", brightness), ("kelvin", kelvin)) if v is not None}
        if on is not None:
            new["on"] = true(on)
        if not new:
            raise Problem("Give on, brightness or kelvin.")
        for g in chosen:
            self.state = page("light_bg", id=g["id"], wait=True, **new)
            self.background.setdefault(g["id"], g)
        return "Done. The background lights are now: " + self.rooms()

    def set_light(self, on=None, brightness=None, kelvin=None):
        old = self.state.get("light")
        if not old:
            raise Problem("No light hub is set up, so there is no light to control.")
        new = {k: number(v, k) for k, v in (("brightness", brightness), ("kelvin", kelvin)) if v is not None}
        if on is not None:
            new["on"] = true(on)
        if not new:
            raise Problem("Give on, brightness or kelvin.")
        self.state = page("light", wait=True, **new)
        if self.light is None:
            self.light = {k: old[k] for k in ("on", "brightness", "kelvin")}
        return "Done. The key light is now " + self.lamp()

    def shown(self):
        z = self.state["look"]
        return ", ".join([f"look {look.plain(z['lut'])} at {z['strength']}%" if z["lut"] else "no look", *(f"{k} {z[k]:+g}" for k in look.RANGE if k != "strength")])

    def set_picture(self, **new):
        old = self.state.get("look")
        if not old:
            raise Problem("The picture cannot be changed: the camera view is not set up.")
        try:
            wish = {k: number(v, k) for k, v in new.items() if k in look.RANGE and v is not None}
            if set(new) - set(look.RANGE) - {"look", "lut"}:
                raise Problem("Unknown: " + ", ".join(sorted(set(new) - set(look.RANGE) - {"look", "lut"})))
            name = new.get("look", new.get("lut"))
            if name is not None:
                wish["lut"] = look.find(str(name), old["lut"])
        except look.LookError as e:
            raise Problem(str(e))
        self.state = page("look", **wish)
        if self.look is None:
            self.look = dict(old)
        return "Done. The picture is now: " + self.shown()

    def look_at_picture(self):
        try:
            jpeg, m = look.see(frame(), self.state.get("look") or look.START)
        except look.LookError as e:
            raise Problem(str(e))
        self.picture = jpeg
        return (f"Measured: average brightness {m['average']}, darkest {m['darkest']}, brightest {m['brightest']}, colourfulness {m['saturation']}, warmth {m['warm']:+d}, "
                f"the {m['side']} side is {m['ratio']} times brighter than the other. The picture follows.")

    def ask_lighting(self, request=None):
        if self.asked:
            raise Problem("You already asked once. Finish with your own controls.")
        if not self.state.get("light"):
            raise Problem("No light hub is set up. Tell the user what the light needs.")
        self.asked = True
        report, used = work(self, "light", f"The videographer asks: {request}", [])
        self.helped.append(("light", request, report, used))
        self.busy("video")
        return "The lighting assistant answers: " + report

    def check_inputs(self):
        peak, end = {}, time.monotonic() + 4
        while time.monotonic() < end:
            s = page("state")
            if not s.get("x8") and not (s.get("mics") or {}).get("dji"):
                raise Problem("The X8 is not connected, so there is nothing to measure.")
            for k, v in s["levels"].items():
                peak[k] = max(peak.get(k, -200), v)
            time.sleep(.1)
        names = {"voice": ("voice",), **({"voice2": ("voice2",)} if (s.get("mics") or {}).get("voice2", "off") != "off" else {}), "Marshall": ("marshall",), "acoustic": ("acousticL", "acousticR"), "drums": ("drumsL", "drumsR")}
        found = {n: max(peak.get(k, -200) for k in ks) for n, ks in names.items()}
        return "Peaks in 4 seconds: " + ", ".join(f"{n} " + ("off or not connected" if v < -160 else "silent" if v < -70 else f"{v:.0f} dB") for n, v in found.items())

    def remember(self, preference=None):
        text, known = " ".join(str(preference or "").split())[:300], learned(self.agent)
        if not text:
            raise Problem("Say what to remember.")
        if len(known) >= 40:
            raise Problem("The list is full (40). Forget one first.")
        if text.lower() not in (k.lower() for k in known):
            save_learned(self.agent, known + [text])
            self.notes.append("Remembered: " + text)
        return "Remembered."

    def forget(self, number=None):
        known = learned(self.agent)
        if not isinstance(number, int) or not 1 <= number <= len(known):
            raise Problem("There is no preference with this number.")
        self.notes.append("Forgotten: " + known.pop(number - 1))
        save_learned(self.agent, known)
        return "Forgotten."

    def busy(self, agent):
        """Shows on the page who is working."""
        try:
            page("chat_busy", who=AGENTS[agent]["title"] if agent else "")
        except Problem:
            pass

    def undo(self):
        r = (self.state.get("player") or {}).get("remix")
        while Turn.history:
            work, old, lit, seen, dim = Turn.history.pop()
            z, done = self.state.get("light"), []
            for g in self.state.get("background") or []:
                if g["id"] in dim and any(g[k] != dim[g["id"]][k] for k in ("on", "brightness", "kelvin", "lamps")):
                    self.state = page("light_bg", id=g["id"], restore=dim[g["id"]])
                    self.background.setdefault(g["id"], g)
                    done.append("Done. The background lights are now: " + self.rooms())
            if lit and z and any(z[k] != lit[k] for k in (("on", "brightness", "kelvin") if lit["on"] else ("on", "kelvin"))):
                done.append(self.set_light(**lit))
            if r and r["ready"] and old and work == r["work"] and old != r["settings"]:
                done.append(self.set(**old))
            if seen and self.state.get("look") and seen != self.state["look"]:
                done.append(self.set_picture(**seen))
            if done:
                return "\n".join(done)
        raise Problem("There is no earlier change of yours to undo.")

    def reset(self):
        r = self.remix()
        if self.before is None:
            self.before, self.work = r["settings"], r["work"]
        self.state = page("remix_set", reset=True)
        return "Done. Now: " + self.settings()

    def play(self, at=None):
        self.remix()
        self.state = page("play", **({} if at is None else {"at": number(at, "at")}))
        return "Playing."

    def save(self):
        self.remix()
        self.state = page("remix_save")
        name = short(self.state["player"]["remix"]["saved"])
        self.notes.append(f"Saved as {name}")
        return f"Saved as {name}."

    def adjust_tune(self, what=None, by=None):
        t = self.state.get("tune") or {}
        if t.get("stage") != "ready":
            raise Problem("No tuning is open.")
        if what not in t["sliders"]:
            raise Problem("Choose one of: " + ", ".join(t["sliders"]))
        before = t["sliders"][what]
        self.state = page("tune_adjust", **{what: before + max(-6, min(6, number(by, "by")))})
        now = self.state["tune"]["sliders"][what]
        self.notes.append(f"Tuning: {what} {before:+g} → {now:+g} dB")
        return f"Done. {what} is {now:+g} dB now. The user hears it with the button After, and has to save the tuning on the page."

    def propose_live(self, part=None, by=None):
        if part not in ("acoustic", "marshall", "drums"):
            raise Problem("part must be acoustic, marshall or drums")
        self.live[part] = {"level": self.state["mix"][part + "_level"] + max(-8, min(8, number(by, "by")))}
        return "Proposed, NOT changed yet. The user must press the button Apply to live sound."

    def run(self, name, arguments, allowed):
        if name not in allowed:
            return f"Error: you have no tool {name}"
        try:
            a = json.loads(arguments or "{}") if isinstance(arguments, str) else arguments
            return getattr(self, name)(**a)
        except Problem as e:
            return f"Error, nothing changed: {e}"
        except (TypeError, ValueError, AttributeError, KeyError) as e:
            return f"Error, nothing changed: wrong input ({e})"


def model_id():
    return call(MODEL + "models", timeout=3)["data"][0]["id"]


def think(model, messages, tools, most=1500):
    r = call(MODEL + "chat/completions", {"model": model, "messages": messages, "tools": tools, "max_tokens": most, "temperature": 0.2, "enable_thinking": False}, timeout=200)
    return r["choices"][0]["message"]


def learned(agent):
    try:
        with open(f"{MEMORY}{agent}.md") as f:
            return [line[2:].strip() for line in f if line.startswith("- ")]
    except OSError:
        return []


def save_learned(agent, lines):
    path = f"{MEMORY}{agent}.md"
    with open(path + ".new", "w") as f:
        f.write(f"# What the {AGENTS[agent]['title'].lower()} learned about you. You can edit this list.\n" + "".join(f"- {x}\n" for x in lines))
    os.replace(path + ".new", path)


def journal(kind, **entry):
    """One line per event. A full disk or a missing folder must not stop the work."""
    try:
        with open(MEMORY + "journal.jsonl", "a") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": kind, **entry}, ensure_ascii=False) + "\n")
    except OSError as e:
        print("journal:", e)


ANSWER = {"type": "object", "required": ["say", "actions"], "properties": {
    "say": {"type": "string", "description": "what the user reads"},
    "actions": {"type": "array", "items": {"type": "object", "required": ["tool", "arguments"], "properties": {
        "tool": {"type": "string"}, "arguments": {"type": "string", "description": "the arguments as a JSON object, written as a string"}}}}}}
HOW = """

HOW TO ANSWER
Answer with one JSON object: actions, the tools to use now in this order (empty when nothing has to be done), and say, your words to the user.
The studio carries out the actions after your answer. Write say as if they worked, as finished ("I set the lamp to 3800 K."), without remarks about checking or confirming: when one fails you get
the error and another turn, and your say is not shown. """ + ", ".join(READ) + """ also give you another turn with their result, so use one of them last when you need to know something before you finish.
You get measurements but no pictures: camera pictures stay on the studio's laptop. Judge by the numbers, and say "measured", not "I see".
Your tools:
"""


def bridge(question, wait):
    """Asks experts.py on the laptop."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(wait)
        s.connect(EXPERTS)
        s.sendall(json.dumps(question).encode() + b"\n")
        with s.makefile() as f:
            return json.loads(f.readline() or "{}")


def cloud(provider, model, messages, tools):
    """One answer from Claude or agy, in the form in which the local model answers."""
    lines = []
    for m in messages[1:]:
        lines += [f"[You used {c['function']['name']}] {c['function']['arguments']}" for c in m.get("tool_calls") or []]
        who = {"user": "[Message]", "assistant": "[You said]", "tool": "[Result]"}[m["role"]]
        if m["content"]:
            lines.append(f"{who} {m['content']}")
    system = messages[0]["content"] + HOW + "\n".join(json.dumps(t["function"], ensure_ascii=False) for t in tools)
    r = bridge({"provider": provider, "model": model, "system": system, "prompt": "\n\n".join(lines), "schema": ANSWER}, 100)
    if not r.get("ok"):
        raise Problem(r.get("error") or "no answer")
    a = json.loads(r["text"])
    return {"content": str(a["say"]), "tool_calls": [{"id": uuid.uuid4().hex[:12], "type": "function", "function": {"name": x["tool"], "arguments": x["arguments"]}} for x in a["actions"]]}


def ask(turn, agent, messages, tools):
    """The next step of this expert, from the first model in config/team.json that answers. Returns (message, where)."""
    with open(TEAM) as f:
        choices = json.load(f)[agent]
    for provider, *model in choices:
        if (provider, *model) in turn.down:
            continue
        try:
            m = think(turn.model, messages, tools) if provider == "local" else cloud(provider, model[0], messages, tools)
            turn.engine[agent] = {"claude": "Claude", "local": "this laptop"}.get(provider, provider)
            return m, provider
        except (Problem, OSError, ValueError, KeyError, TypeError) as e:
            print("not available:", provider, *model, "-", str(e)[:300])
            turn.down.add((provider, *model))
    raise Problem("None of the models answered")


def guide(*names):
    text = []
    for n in names:
        with open(f"{GUIDES}{n}.md") as f:
            text.append(f.read())
    return "\n".join(text)


def words(message):
    return re.sub(r"<think>.*?</think>", "", message.get("content") or "", flags=re.S).strip()


def entry(name, arguments, ident):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": ident, "type": "function", "function": {
        "name": name, "arguments": arguments if isinstance(arguments, str) and arguments else json.dumps(arguments or {})}}]}


# Words that belong to one expert only, and words that need Hambe: whole looks, two wishes, undo, memory, follow-ups.
MINE = {"sound": r"\b(voice|vocals?|singing|guitars?|acoustic|marshall|drums?|song|remix|mix|takes?|mic|reverb|singer|tuning)\b", "light": r"\b(lamp|light|lights|g60)\b",
        "video": r"\b(video|picture|camera|contrast|luts?|colou?rs?|saturat\w*|fuji\w*|kodak|film|provia|velvia|chrome|portra|vision)\b"}
ASK_HAMBE = re.compile(r"\b(joseph|solomon|style|professional|and|also|both|undo|back|before|again|forget|remember|from now on|always|never|who|team|hambe|ask|tell)\b", re.I)


def quick(text):
    """The expert for a message that is clear by itself: Laya, the small decision model (half a second), is sure, and the words agree. Otherwise None, and Hambe decides (three seconds)."""
    named = [a for a, words_ in MINE.items() if re.search(words_, text, re.I)]
    if len(named) != 1 or ASK_HAMBE.search(text):
        return None
    try:
        r = bridge({"who": text}, 8)
        return named[0] if r["ok"] and r["choice"] == named[0] and r["confidence"] >= .6 else None
    except (OSError, ValueError, KeyError):
        return None


def lead(model, conversation, turn):
    """Hambe decides. Returns (his own answer, None) or (None, {expert: job})."""
    sure = quick(conversation[-1]["text"])
    if sure:
        return None, {sure: conversation[-1]["text"]}
    lines = []
    for m in conversation[:-1][-10:]:
        by = " and ".join(AGENTS[a]["title"] for a in m.get("by") or [] if a in AGENTS)
        lines.append(("User: " if m["who"] == "you" else f"{by or 'Hambe'}: ") + m["text"][:300] + (f" [changed: {'; '.join(m['did'])}]" if m.get("did") else ""))
    r = (turn.state.get("player") or {}).get("remix")
    state = f"A remix is {'open' if r else 'not open'}. " + ("The key light is " + turn.lamp() + "." if turn.state.get("light") else "")
    messages = [{"role": "system", "content": guide("hambe")},
                {"role": "user", "content": ("[Conversation so far]\n" + "\n".join(lines) + "\n\n" if lines else "") + f"[State]\n{state}\n\n[New message of the user]\n{conversation[-1]['text']}"}]
    for attempt in range(3):
        m = think(model, messages, LEAD, 500)
        calls, text, jobs = m.get("tool_calls") or [], words(m), {}
        for c in calls:
            if c["function"]["name"] == "undo":
                turn.undone = True
                try:
                    turn.undo()
                    return "I took back the last change.", None
                except Problem as e:
                    return str(e), None
            try:
                a = c["function"].get("arguments") or "{}"
                found = (json.loads(a) if isinstance(a, str) else a).get("jobs", [])
                for j in [found] if isinstance(found, dict) else found:
                    if j.get("expert") in AGENTS:
                        jobs[j["expert"]] = " ".join(filter(None, [jobs.get(j["expert"]), str(j.get("job") or "")]))
            except (ValueError, AttributeError, TypeError):
                pass
        if jobs:
            return None, {a: jobs[a] for a in AGENTS if a in jobs}
        if text and not calls and not CLAIM.search(text):
            return text, None
        messages += [{"role": "assistant", "content": text or "(nothing)"}, {"role": "user", "content": "[Automatic check, not written by the user] Nothing has been changed and nobody has a job. "
                     "If the message is about sound, light or picture, use the tool assign now. If not, answer the user without saying that something was changed."}]
    raise Problem("Hambe could not decide who should do this")


def work(turn, agent, job, conversation):
    """One expert does one job. Returns (report, tools used)."""
    outer, turn.agent = turn.agent, agent
    try:
        return _work(turn, agent, job, conversation)
    finally:
        turn.agent = outer


def _work(turn, agent, job, conversation):
    me, used = AGENTS[agent], []
    turn.busy(agent)
    tools = [t for t in TOOLS if t["function"]["name"] in me["tools"]]
    known = learned(agent)
    system = guide(*me["guides"]) + ("\nWHAT YOU LEARNED ABOUT THIS USER (their words of today come first)\n" + "\n".join(f"{i}. {k}" for i, k in enumerate(known, 1)) + "\n" if known else "") \
        + "\nWhen the user tells you a lasting preference (always, never, from now on, I like), also use remember. When they take one back, use forget. What you change or propose with another tool is kept by the studio already: do not remember it as well.\n"
    messages = [{"role": "system", "content": system}]
    earlier, told = conversation[:-1], ""
    if any(m.get("did") and m["text"] not in Turn.past for m in earlier):       # restarted since: tell it as a story, or the model copies its words without acting
        told = "\nEarlier in this conversation: " + " ".join(f"The user said: {m['text']!r}." if m["who"] == "you" else
                                                             f"The team then changed: {'; '.join(m['did'])}." if m.get("did") else f"The team answered: {m['text'][:200]!r}." for m in earlier)
        told += "\nThat is finished and already part of the settings above. If the user now asks for more, less or another change, call the tool again: words alone change nothing."
        earlier = []
    did, asked = None, ""
    for m in earlier:                       # only the jobs this expert did: its own memory
        if m["who"] == "you":
            asked = m["text"]
            continue
        for who, _, report, tools_used in Turn.past.get(m["text"], []):
            if who != agent:
                continue
            messages.append({"role": "user", "content": asked})
            for i, (name, arguments, result) in enumerate(tools_used):
                ident = f"past_{m.get('id', 0)}_{i}"
                messages += [entry(name, arguments, ident), {"role": "tool", "tool_call_id": ident, "content": result.split("\n")[0][:200]}]
            messages.append({"role": "assistant", "content": report})
            did = m.get("did") or did
    request = conversation[-1]["text"] if conversation else ""
    before = "".join(f"\nThe {AGENTS[a]['title'].lower()} worked before you on this message and reports: {report}" for a, _, report, _ in turn.work_done)
    messages.append({"role": "user", "content": (f"{request}\n\n[Your part, from Hambe]\n{job}" if request else job) + before + "\n\n[Current state, not written by the user]\n" + turn.describe(agent) + told
                     + (f"\nThe last change you had a part in: {'; '.join(did)}" if did else "")})
    start = len(messages) - 1

    def finish(report):
        plain = [m if isinstance(m["content"], str) else {**m, "content": "[a camera picture, not kept]"} for m in messages[start:]]
        if plain[-1].get("role") != "assistant" or plain[-1].get("tool_calls"):
            plain.append({"role": "assistant", "content": report})
        journal("job", turn=turn.id, expert=agent, model=turn.engine.get(agent), request=request, job=job, system=system, tools=list(me["tools"]), messages=plain, report=report)
        return report, used
    warned, acted = False, lambda: any(not u[2].startswith("Error") for u in used)
    for _ in range(ROUNDS):
        m, where = ask(turn, agent, messages, tools)
        calls = m.get("tool_calls") or []
        if not calls:
            text = words(m)
            if CLAIM.search(text) and not acted():          # says it did something, but did not
                if warned:
                    return finish(text + "\n\n(Nothing was changed. Please say it once more in other words.)")
                warned = True
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": "[Automatic check, not written by the user] You used no tool in this turn, so nothing "
                             "has changed. If the user asked for a change, use the tool now. If not, answer again without saying that you changed something."}]
                continue
            return finish(text or "Done.")
        messages.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        for c in calls[:6]:
            f = c["function"]
            result = turn.run(f["name"], f.get("arguments"), me["tools"])
            used.append((f["name"], f.get("arguments"), result))
            messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": result})
        if where != "local":
            turn.picture = None             # stays here: Claude and agy only get the measurements
            if not any(f in READ or r.startswith("Error") for f, _, r in used[-len(calls[:6]):]):
                return finish(words(m) or "Done.")
        if turn.picture:
            for old in messages:            # the model takes one picture at a time: the newest. The measurements of earlier ones stay
                if isinstance(old["content"], list):
                    old["content"] = "[The picture before your last changes. Its measurements are above]"
            messages.append({"role": "user", "content": [{"type": "text", "text": "[The camera's picture, not written by the user]"},
                                                         {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(turn.picture).decode()}}]})
            turn.picture = None
    return finish("I stopped after several steps. Check the changes below, and undo them if they are not what you meant.")


def answer(model, conversation, turn=None):
    """Work on the last message of the conversation. Returns (text, turn). turn.work_done tells who did what."""
    turn = turn or Turn()
    turn.model = model
    text, jobs = lead(model, conversation, turn)
    if jobs is None:
        return text, turn
    for agent, job in jobs.items():
        try:
            report, used = work(turn, agent, job, conversation)
        except (Problem, OSError, ValueError, KeyError) as e:       # what the others did still counts, and can be undone
            print("failed:", agent, repr(e))
            report, used = "I could not finish this. Try again in a moment.", []
        turn.work_done.append((agent, job, report, used))
    if len(turn.work_done) == 1:
        return turn.work_done[0][2], turn
    return "\n\n".join(f"{AGENTS[a]['title']}: {report}" for a, _, report, _ in turn.work_done), turn


def main():
    print("Hambe's chat is running")
    while True:
        try:
            try:
                model = model_id()
            except (Problem, OSError, ValueError, KeyError, IndexError):
                model = None
            got = page("chat/ready" if model else "chat/starting")
            for v in got.get("verdicts", []):
                journal("verdict", **v)
            got = got["messages"]
            if not got:
                if not model:
                    time.sleep(3)
                continue
            turn, text = None, ""
            try:
                turn = Turn()
                text, turn = answer(model, got, turn)
                Turn.past[text] = turn.work_done + turn.helped
                journal("turn", turn=turn.id, request=got[-1]["text"], assigned={a: j for a, j, *_ in turn.work_done}, undid=turn.undone, answer=text)
                while len(Turn.past) > 20:
                    del Turn.past[next(iter(Turn.past))]
                for agent, job, _, used in turn.work_done + turn.helped:
                    print("job", agent, "-", job[:200])
                    for u in used:
                        print("  tool", u[0], u[1], "->", u[2][:200])
            except (Problem, OSError, ValueError, KeyError) as e:
                print("failed:", repr(e))
                text = "Something went wrong while I worked on this. Try again in a moment."
            body = {"text": text}
            if turn:
                if turn.before is not None or turn.light or turn.look or turn.background:
                    Turn.history.append((turn.work, turn.before, turn.light, turn.look, turn.background))
                    del Turn.history[:-20]
                body.update(before=turn.before, work=turn.work, light=turn.light, look=turn.look, background=turn.background, live=turn.live, notes=turn.notes, by=list(dict.fromkeys(a for a, *_ in turn.work_done + turn.helped)), parts=[[a, t, turn.engine.get(a)] for a, _, t, _ in turn.work_done], turn=turn.id)
            page("chat_say", **body)
        except (Problem, OSError, ValueError) as e:       # the page is starting or stopping
            print("page:", e)
            time.sleep(3)


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(page("state")["chat"]["status"] == "off")
    main()
