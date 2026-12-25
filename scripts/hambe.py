"""Hambe's side of the chat on the control page. Runs in its own container.

It collects the user's messages from the page, asks the language model that runs on this laptop (colibri, 127.0.0.1:8000), and carries out the
tools the model chooses through the same page requests that the buttons use. Nothing leaves the laptop. The page decides what is allowed.
What Hambe knows about mixing is in config/hambe_mixing.md.

hambe.py            answer the chat
hambe.py --check    exits 0 when the page has heard from Hambe lately
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request

PAGE = "http://127.0.0.1:8770/api/"
MODEL = "http://127.0.0.1:8000/v1/"
GUIDE = "/work/config/hambe_mixing.md"
PARTS = ("voice", "acoustic", "marshall", "drums")
ROUNDS = 6
CLAIM = re.compile(r"\bI(?:'ve| have)?(?: just| also| now)? (?:turned|raised|lowered|increased|decreased|reduced|boosted|added|made|cut|removed|trimmed|put|moved|placed|muted|unmuted|"
                   r"switched|set|brought|lifted|undid|undone|restored|reverted|reset|saved|opened|proposed|changed|adjusted|applied)\b", re.I)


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
    tool("undo", "Put the mix back to before your last change."),
    tool("reset", "Put all remix settings back to where this remix started."),
    tool("play", "Play the open remix in the laptop headphones.", at=num("seconds; leave out to continue")),
    tool("save", "Save the open remix as a new take. Only when the user asks."),
    tool("propose_live", "Propose a new level for future recordings and monitoring. The user must press a button to accept.", ["part", "by"],
         part=pick("acoustic", "marshall", "drums"), by=num("step in dB")),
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

    past = {}           # text of an earlier answer: the tools really used for it, so that the model sees its own actions
    history = []        # (work folder, settings) before each earlier change, for "undo"

    def __init__(self):
        self.state = page("state")
        self.before, self.work, self.live, self.notes = None, None, {}, []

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

    def describe(self):
        self.state = page("state")
        s, lines = self.state, []
        p = s.get("player")
        if p and p.get("remix") and p["remix"]["ready"]:
            lines.append(f"Open remix of: {short(p['name'])}, {p['length']:.0f} s long, {'playing' if p['playing'] else 'paused'} at {p['position']:.0f} s")
            lines.append("Settings: " + self.settings())
            lines += self.measured()
        else:
            lines.append("No remix is open.")
        m = s["mix"]
        lines.append("Live sound for new recordings: " + ", ".join(f"{k} {'on' if m[k] else 'off'} at {m[k + '_level']:g} dB" for k in ("acoustic", "marshall", "drums")))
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
                return "Open. " + self.describe()
            time.sleep(0.5)
            self.state = page("state")
        raise Problem("This take is still being prepared.")

    def undo(self):
        r = self.remix()
        while Turn.history:
            work, old = Turn.history.pop()
            if work == r["work"] and old != r["settings"]:
                return self.set(**old)
        raise Problem("There is no earlier change of yours to undo in this remix.")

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

    def propose_live(self, part=None, by=None):
        if part not in ("acoustic", "marshall", "drums"):
            raise Problem("part must be acoustic, marshall or drums")
        self.live[part] = {"level": self.state["mix"][part + "_level"] + max(-8, min(8, number(by, "by")))}
        return "Proposed, NOT changed yet. The user must press the button Apply to live sound."

    def run(self, name, arguments):
        if name not in {t["function"]["name"] for t in TOOLS}:
            return f"Error: there is no tool {name}"
        try:
            a = json.loads(arguments or "{}") if isinstance(arguments, str) else arguments
            return getattr(self, name)(**a)
        except Problem as e:
            return f"Error, nothing changed: {e}"
        except (TypeError, ValueError, AttributeError, KeyError) as e:
            return f"Error, nothing changed: wrong input ({e})"


def model_id():
    return call(MODEL + "models", timeout=3)["data"][0]["id"]


def think(model, messages):
    r = call(MODEL + "chat/completions", {"model": model, "messages": messages, "tools": TOOLS, "max_tokens": 1500, "temperature": 0.2, "enable_thinking": False}, timeout=200)
    return r["choices"][0]["message"]


def answer(model, conversation, turn=None):
    """Work on the last message of the conversation. Returns (text, turn, tools used)."""
    turn, used = turn or Turn(), []
    with open(GUIDE) as f:
        messages = [{"role": "system", "content": f.read()}]
    earlier, told = conversation[:-1], ""
    if any(m.get("did") and m["text"] not in Turn.past for m in earlier):       # restarted since: tell it as a story, or the model copies its words without acting
        told = "\nEarlier in this conversation: " + " ".join(f"The user said: {m['text']!r}." if m["who"] == "you" else
                                                             f"You then changed: {'; '.join(m['did'])}." if m.get("did") else f"You answered: {m['text'][:200]!r}." for m in earlier)
        earlier = []
    for m in earlier:
        for i, (name, arguments, result) in enumerate(Turn.past.get(m["text"], []) if m["who"] == "hambe" else []):
            ident = f"past_{m.get('id', 0)}_{i}"
            messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": ident, "type": "function", "function": {"name": name, "arguments": arguments if isinstance(arguments, str) and arguments else json.dumps(arguments or {})}}]})
            messages.append({"role": "tool", "tool_call_id": ident, "content": result.split("\n")[0][:200]})
        messages.append({"role": "user" if m["who"] == "you" else "assistant", "content": m["text"]})
    did = next((m["did"] for m in reversed(conversation[:-1]) if m.get("did")), None)
    last = f"\nYour last change: {'; '.join(did)}" if did else ""
    messages.append({"role": "user", "content": conversation[-1]["text"] + "\n\n[Current state, not written by the user]\n" + turn.describe() + told + last})
    warned = False
    for _ in range(ROUNDS):
        m = think(model, messages)
        calls = m.get("tool_calls") or []
        if not calls:
            text = re.sub(r"<think>.*?</think>", "", m.get("content") or "", flags=re.S).strip()
            if CLAIM.search(text) and not any(not u[2].startswith("Error") for u in used):       # says it did something, but did not
                if warned:
                    return text + "\n\n(Nothing was changed. Please say it once more in other words.)", turn, used
                warned = True
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": "[Automatic check, not written by the user] You used no tool in this turn, so nothing "
                             "has changed. If the user asked for a change, use the tool now. If not, answer again without saying that you changed something."}]
                continue
            return text or "Done.", turn, used
        messages.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        for c in calls[:6]:
            f = c["function"]
            result = turn.run(f["name"], f.get("arguments"))
            used.append((f["name"], f.get("arguments"), result))
            messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": result})
    return "I stopped after several steps. Check the changes below, and undo them if they are not what you meant.", turn, used


def main():
    print("Hambe's chat is running")
    while True:
        try:
            try:
                model = model_id()
            except (Problem, OSError, ValueError, KeyError, IndexError):
                model = None
            got = page("chat/ready" if model else "chat/starting")["messages"]
            if not got:
                if not model:
                    time.sleep(3)
                continue
            turn, text = None, ""
            try:
                turn = Turn()
                text, turn, used = answer(model, got, turn)
                Turn.past[text] = used
                while len(Turn.past) > 20:
                    del Turn.past[next(iter(Turn.past))]
                for u in used:
                    print("tool", u[0], u[1], "->", u[2][:200])
            except (Problem, OSError, ValueError, KeyError) as e:
                print("failed:", repr(e))
                text = "Something went wrong while I worked on this. Try again in a moment."
            body = {"text": text}
            if turn:
                if turn.before is not None:
                    Turn.history.append((turn.work, turn.before))
                    del Turn.history[:-20]
                body.update(before=turn.before, work=turn.work, live=turn.live, notes=turn.notes)
            page("chat_say", **body)
        except (Problem, OSError, ValueError) as e:       # the page is starting or stopping
            print("page:", e)
            time.sleep(3)


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(page("state")["chat"]["status"] == "off")
    main()
