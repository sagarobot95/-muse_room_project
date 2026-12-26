"""Which microphone is the voice, and which one the second voice. Settings: /work/config/mics.json.

The SM7dB is on the X8. A DJI wireless receiver comes in over USB: in its stereo mode transmitter 1 is the left channel and 2 the right.
A DJI microphone first goes through a matching EQ and level ("dji" in the settings, made by mic_match.py), so that the voice chain gets
what it would get from the SM7dB. After that both microphones take exactly the same way. The SM7dB skips the matching.
"""
import json
import os

PATH = "/work/config/mics.json"
NAMES = {"sm7db": "SM7dB", "dji1": "DJI 1", "dji2": "DJI 2"}
VOICES = ("voice", "voice2")
LEVEL = (-20, 12)               # dB, limits of the second voice in the mix
FLAT = {"on": True, "highpass": 40, "bands": []}
# 6 dB up is a guess for a receiver at 0 dB gain, until the microphone has been matched.
START = {"voice": "sm7db", "voice2": "off", "voice2_level": 0, "dji": {"level": 6, "eq": FLAT, "matched": "", "note": ""},
         "muted": {"voice": False, "voice2": False},     # out of the headphones and the live mix; still recorded, with its reverb
         "talk": False,                                  # talk mode: no reverb on any voice, everything else as it is
         "presets": {"voice": "", "voice2": "", "acoustic": "", "marshall": ""}}          # saved tunings in use, see tunes.py


class MicError(Exception):
    pass


def read(path=None):
    """The settings. Without a file, as in takes from before the wireless microphones: only the SM7dB."""
    try:
        with open(path or PATH) as f:
            c = json.load(f)
    except FileNotFoundError:
        return json.loads(json.dumps(START))
    c = {**START, **c, "dji": {**START["dji"], **c.get("dji", {})}, "presets": {**START["presets"], **c.get("presets", {})},
         "muted": {**START["muted"], **c.get("muted", {})}}
    if c["voice"] not in NAMES or c["voice2"] not in (*NAMES, "off") or c["voice"] == c["voice2"]:
        raise ValueError(f"mics.json: {c['voice']!r} and {c['voice2']!r} is not a possible choice")
    return c


def write(c, path=None):
    path = path or PATH
    with open(path + ".tmp", "w") as f:
        json.dump(c, f, indent=2)
    os.replace(path + ".tmp", path)


def choose(c, new):
    """The settings with a new choice: {voice?, voice2?, voice2_level?}. A microphone the other voice has is swapped."""
    c = json.loads(json.dumps(c))
    for k, other in (("voice", "voice2"), ("voice2", "voice")):
        mic = new.get(k)
        if mic is None:
            continue
        if mic not in NAMES and not (k == "voice2" and mic == "off"):
            raise MicError("Choose sm7db, dji1 or dji2" + (", or off." if k == "voice2" else "."))
        if mic == c[other]:
            if other == "voice" and c["voice2"] == "off":
                raise MicError(f"The {NAMES[mic]} is the main voice already. Choose another microphone for the second voice.")
            c[other] = c[k]
        if c[k] != mic:
            c["muted"] = dict(START["muted"])       # a mute from yesterday must not swallow a singer with a new microphone
        c[k] = mic
    if new.get("voice2_level") is not None:
        v = float(new["voice2_level"])
        if v != v:
            raise MicError("That is not a level.")
        c["voice2_level"] = round(max(LEVEL[0], min(LEVEL[1], v)), 1)
    return c


def mixed(c):
    """Whether both transmitters are used for two singers but arrive as one sound when the receiver is in mono."""
    return {c["voice"], c["voice2"]} == {"dji1", "dji2"}


def wireless(mic):
    return mic in ("dji1", "dji2")
