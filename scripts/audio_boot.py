"""Runs in the audio container. Keeps the Tascam X8 on its 8-channel "pro-audio" profile.

--check exits 0 only when PipeWire is reachable and the X8 shows an 8-channel source.
"""
import json
import signal
import subprocess
import sys
import time

X8 = "Portacapture_X8"


def dump():
    out = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=8, check=True)
    return json.loads(out.stdout)


def props(obj):
    return (obj.get("info") or {}).get("props") or {}


def x8_card(objs):
    for o in objs:
        if o["type"].endswith(":Device") and X8 in props(o).get("device.name", ""):
            return o
    return None


def x8_source_channels(objs):
    for o in objs:
        p = props(o)
        if p.get("media.class") == "Audio/Source" and X8 in p.get("node.name", ""):
            return int(p.get("audio.channels") or 0)
    return 0


def use_all_channels(card):
    """Switch to pro-audio if needed. Returns True when a switch was requested."""
    params = card["info"].get("params", {})
    current = (params.get("Profile") or [{}])[0].get("name")
    if current == "pro-audio":
        return False
    for prof in params.get("EnumProfile", []):
        if prof.get("name") == "pro-audio":
            subprocess.run(["wpctl", "set-profile", str(card["id"]), str(prof["index"])], check=True, timeout=8)
            return True
    raise RuntimeError("X8 has no pro-audio profile")


def main():
    if "--check" in sys.argv:
        try:
            sys.exit(0 if x8_source_channels(dump()) == 8 else 1)
        except Exception as e:
            print(e)
            sys.exit(1)

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    last = None
    while True:
        try:
            objs = dump()
            card = x8_card(objs)
            if card is None:
                state = "waiting for the X8 (is it on and connected to the dock?)"
            elif use_all_channels(card):
                state = "switching the X8 to 8 channels"
            else:
                state = f"X8 ready: {x8_source_channels(objs)} input channels"
        except Exception as e:
            state = f"problem: {e}"
        if state != last:
            print(state)
            last = state
        time.sleep(3)


main()
