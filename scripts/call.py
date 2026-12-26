"""Call mode: a microphone called "Muse Room" that any call or streaming app on this laptop can choose. The camera of the same name is webcam.py.

talk     only the voices, clean: gate, EQ and compressor, but no reverb and no echo, no instruments
perform  what the headphones play: voices with their reverb, guitars and drums
Whatever is muted on the page is not heard in the call either.

The picture reaches an app later than the sound, so the sound is held back: "delay" in milliseconds, one for the studio camera and one for the laptop's own webcam, which
is used when the studio camera gives no picture. Settings: /work/config/look/call.json, written by the page.
The microphone exists as long as this program runs. An app that lost it would quietly take the laptop's own microphone. While call mode is off it is silent.
--check exits 0 only when the microphone is there.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

FILE, PICTURE = "/work/config/look/call.json", "/work/config/look/call_picture.json"
START = {"on": False, "sound": "talk", "delay": {"camera": 150, "webcam": 50}}         # the delays are guesses until the user has clapped once
LONGEST = 800
MIC, INPUT = "muse_call", "muse_call_in"

CONF = """
context.properties = { log.level = 1 }
context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert  support.* = support/libspa-support }
context.modules = [
  { name = libpipewire-module-rt args = { nice.level = -11 } flags = [ ifexists nofail ] }
  { name = libpipewire-module-protocol-native }
  { name = libpipewire-module-client-node }
  { name = libpipewire-module-adapter }
  { name = libpipewire-module-filter-chain args = {
      node.description = "Muse Room"
      media.name = "Muse Room"
      filter.graph = {
        nodes = [ { type = builtin name = left label = delay config = { "max-delay" = 1.0 } control = { "Delay (s)" = %(s)f } }
                  { type = builtin name = right label = delay config = { "max-delay" = 1.0 } control = { "Delay (s)" = %(s)f } } ]
        inputs = [ "left:In" "right:In" ]
        outputs = [ "left:Out" "right:Out" ]
      }
      audio.rate = 48000 audio.channels = 2 audio.position = [ FL FR ]
      capture.props = { node.name = muse_call_in node.autoconnect = false node.dont-reconnect = true }
      playback.props = { node.name = muse_call media.class = Audio/Source priority.session = 1 }
  } }
]
"""


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def read():
    c = load(FILE)
    return {**START, **{k: v for k, v in c.items() if k in START}, "delay": {**START["delay"], **c.get("delay", {})}}


def picture():
    """What webcam.py says about the studio camera in a call, or {} when it says nothing any more."""
    try:
        return load(PICTURE) if time.time() - os.path.getmtime(PICTURE) < 6 else {}
    except OSError:
        return {}


def source():
    """Which delay counts now."""
    return "camera" if picture().get("picture") else "webcam"


def change(new):
    c = read()
    if new.get("on") is not None:
        c["on"] = bool(new["on"])
    if new.get("sound") is not None:
        if new["sound"] not in ("talk", "perform"):
            raise ValueError("choose talk or perform")
        c["sound"] = new["sound"]
    if new.get("delay") is not None:
        ms = float(new["delay"])
        c["delay"][source()] = max(0, min(LONGEST, round(ms)))
    with open(FILE + ".tmp", "w") as f:
        json.dump(c, f, indent=1)
    os.replace(FILE + ".tmp", FILE)


def wanted(objs, c, m):
    """The links into the microphone: {(source port, target port)}."""
    import carla_host as ch
    import vocal_chain
    if not c["on"]:
        return set()
    voices = [v for v in ("voice", "voice2") if m[v] != "off" and not m["muted"][v]]
    if c["sound"] == "talk":
        pairs = [(vocal_chain.named(v)("comp"), 0, s) for v in voices for s in (0, 1)]
    else:
        pairs = [(bus, s, s) for bus in [vocal_chain.BUSES[v] for v in voices] + ["muse_guitar_bus"] for s in (0, 1)]
    rows = {(ch.port(objs, node, "out", i), ch.port(objs, INPUT, "in", j)) for node, i, j in pairs}
    return {r for r in rows if None not in r}


def main():
    import mics
    import pw
    if "--check" in sys.argv:
        sys.exit(0 if pw.node_id(pw.dump(), MIC) is not None else 1)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    process, now, told = None, None, None
    try:
        while True:
            try:
                c = read()
                delay = c["delay"][source()] / 1000
                if process is None or process.poll() is not None:
                    with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as f:
                        f.write(CONF % {"s": delay})
                    process, now = subprocess.Popen(["pipewire", "-c", f.name]), delay
                    time.sleep(1)
                    os.remove(f.name)
                objs = pw.dump()
                node = pw.node_id(objs, INPUT)
                if node is not None and delay != now:
                    subprocess.run(["pw-cli", "set-param", str(node), "Props", f'{{ params = [ "left:Delay (s)" {delay:f} "right:Delay (s)" {delay:f} ] }}'],
                                   check=True, timeout=5, stdout=subprocess.DEVNULL)
                    now = delay
                want, ins = wanted(objs, c, mics.read()), set(pw.ports(objs, INPUT, "in"))
                have = {(a, b) for a, b in pw.links(objs) if b in ins}
                for a, b in have - want:
                    subprocess.run(["pw-link", "-d", str(a), str(b)], check=False, timeout=5, stderr=subprocess.DEVNULL)
                for a, b in want - have:
                    subprocess.run(["pw-link", str(a), str(b)], check=False, timeout=5, stderr=subprocess.DEVNULL)
                state = f"call mode on: {c['sound']}, {len(want)} links, sound {delay * 1000:.0f} ms later" if c["on"] else "call mode off, the microphone is silent"
            except Exception as e:  # noqa: BLE001  (PipeWire may restart: try again)
                state = f"problem: {e!r}"
            if state != told:
                print(state, flush=True)
                told = state
            time.sleep(.3)
    finally:
        if process:
            process.terminate()


if __name__ == "__main__":
    main()
