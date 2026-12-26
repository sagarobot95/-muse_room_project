"""Makes a DJI microphone sound like the SM7dB: listens to 20 s of singing and works out an EQ and a level for config/mics.json.

mic_match.py <dji1|dji2> <result.json>

What to match: the SM7dB itself, when it hears the same singing at the same moment (sing into it with the DJI microphone on).
Otherwise the voice on the newest take that was sung into the SM7dB. Only the average tone and loudness can be matched. How much of the
room a microphone picks up, and how close it sounds, stay different.
"""
import json
import os
import subprocess
import sys
import time

import numpy as np

import mics
import pw
from measure import RATE, eq_curve

SECONDS = 20
TAKES = "/work/recordings"
STEP = RATE // 100
BANDS = 100 * 2 ** (np.arange(22) / 3)                              # third octaves from 100 Hz to 12.8 kHz
EQ = [(130, "lowshelf", 0.7), (260, "bell", 1), (520, "bell", 1), (1040, "bell", 1), (2100, "bell", 1), (4200, "bell", 1), (8500, "highshelf", 0.7)]
MOST = 9                        # dB, the strongest correction in one band


class Unusable(Exception):
    pass


def listen(jack):
    """SECONDS of a wireless microphone, and of the SM7dB when the X8 is there."""
    objs = pw.dump()
    if not pw.dji_node(objs):
        raise Unusable("The DJI receiver is not connected.")
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "jack", "-channels", "3", "-i", "muse_match", "-t", str(SECONDS + 1),
                          "-f", "f32le", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    try:
        for _ in range(100):
            objs = pw.dump()
            into = pw.ports(objs, "muse_match", "in")
            if len(into) == 3:
                break
            time.sleep(.05)
        else:
            raise Unusable("The sound system did not answer.")
        dji, x8 = pw.ports(objs, pw.dji_node(objs), "out"), pw.ports(objs, pw.x8_node(objs), "out")
        for a, b in zip(dji[:2] + [x8[pw.X8_CHANNEL["in3"]]] * (len(x8) == 8), into):
            subprocess.run(["pw-link", str(a), str(b)], check=True, timeout=5)
        raw = p.communicate(timeout=SECONDS + 15)[0]
    finally:
        p.kill()
    x = np.frombuffer(raw, "<f4").reshape(-1, 3)[RATE // 2:]
    if len(dji) < 2 or same(x[:, 0], x[:, 1]):
        if jack == "dji2":
            raise Unusable("Both channels carry the same sound: set the receiver to stereo.")
    return x[:, int(jack == "dji2")], x[:, 2]


def same(a, b):
    """Whether two channels carry one sound, also when one is quieter (mono, or mono with a safety track)."""
    power = float(np.dot(a, a) * np.dot(b, b))
    return power > 1e-12 and float(np.dot(a, b)) ** 2 > 0.9999 * power


def voice(x):
    """(loudness in dB while singing, tone in dB per third octave, seconds of singing)"""
    n = len(x) // STEP
    level = 10 * np.log10(np.maximum((x[:n * STEP].reshape(n, STEP).astype("f8") ** 2).mean(1), 1e-12))
    loud = np.percentile(level, 95)
    if loud < -70:
        return -200, None, 0
    on = np.convolve(level > loud - 18, np.ones(9), "same") > 4
    seconds = on.sum() / 100
    size = 8192
    f, win = np.fft.rfftfreq(size, 1 / RATE), np.hanning(size)
    power = np.zeros(len(f))
    for s in range(0, len(x) - size, size // 2):
        if on[s // STEP:(s + size) // STEP].mean() > 0.6:
            power += np.abs(np.fft.rfft(x[s:s + size] * win)) ** 2
    tone = np.array([power[(f >= b / 2 ** (1 / 4)) & (f < b * 2 ** (1 / 4))].mean() for b in BANDS])
    return 10 * np.log10(np.mean(10 ** (level[on] / 10))), 10 * np.log10(np.maximum(tone, 1e-12)), seconds


def sung_take():
    """(name, sound) of the newest take with at least 15 s of singing into the SM7dB."""
    for name in sorted(os.listdir(TAKES), reverse=True):
        path = f"{TAKES}/{name}/dry_vocal.wav"
        if os.path.exists(path) and (m := mics.read(f"{TAKES}/{name}/settings_mics.json"))["voice"] == "sm7db" and not m["presets"]["voice"]:
            x = pw.read_wav(path, 1)[:300 * RATE, 0]
            loud, _, seconds = voice(x)
            if seconds >= 15 and loud > -50:
                return name, x
    return None, None


def fit(want, shape=EQ, most=MOST, highpass=40):
    """A few EQ bands that come close to a wanted curve (dB at BANDS)."""
    make = lambda gains: {"on": True, "highpass": highpass, "bands": [{"name": f"match {f} Hz", "type": t, "freq": f, "gain": round(float(g), 1), "q": q} for (f, t, q), g in zip(shape, gains)]}
    curve = lambda gains: np.array([eq_curve({**make(gains), "highpass": min(highpass, 40)}, b) for b in BANDS])       # the low cut is not part of the tone
    flat, gains = curve(np.zeros(len(shape))), np.zeros(len(shape))
    shapes = np.stack([(curve(3 * np.eye(len(shape))[i]) - flat) / 3 for i in range(len(shape))], 1)
    shapes = np.concatenate([shapes, 0.3 * np.eye(len(shape))])        # prefers small corrections
    for _ in range(4):                                              # overlapping bands do not add up exactly
        left = np.concatenate([want - curve(gains), -0.3 * gains])
        gains = np.clip(gains + np.linalg.lstsq(shapes, left, rcond=None)[0], -most, most)
    return make(gains), curve(gains)


def match(sound, sm7db, take):
    """(settings for "dji", text). take: (name, sound) of a take with the SM7dB, or None."""
    loud, tone, seconds = voice(sound)
    if tone is None or loud < -60:
        raise Unusable("The DJI microphone is silent. Is the transmitter on, and not muted?")
    if seconds < 6:
        raise Unusable("That was too little singing. Sing for most of the 20 seconds.")
    if np.abs(sound).max() > 0.995:
        raise Unusable("The DJI microphone is too loud and cuts off. Turn its gain down on the receiver, then match again.")
    live = voice(sm7db)
    name, reference = take if take and take[0] else (None, None)
    known = voice(reference) if reference is not None else None
    # The SM7dB must be sung into, not only hear the singer from somewhere in the room.
    if live[1] is not None and live[2] >= 6 and live[0] > (known[0] - 12 if known else -35):
        target, source = live, "the SM7dB, sung at the same time"
    elif known:
        target, source = known, f"the SM7dB on the take {name}"
    else:
        raise Unusable("There is nothing to compare with. Sing into the SM7dB and the DJI microphone at the same time.")
    difference = target[1] - tone
    centre = (BANDS > 200) & (BANDS < 5000)
    eq, curve = fit(difference - difference[centre].mean())
    # The level after the EQ: compare the power in all bands.
    weight = 10 ** (tone / 10) * BANDS
    gained = 10 * np.log10((weight * 10 ** (curve / 10)).sum() / weight.sum())
    level = round(float(np.clip(target[0] - loud - gained, -20, 30)), 1)
    off = lambda d: float(np.sqrt(np.mean((d - d[centre].mean())[1:-1] ** 2)))
    note = f"Matched to {source}. Tone differed by {off(difference):.1f} dB on average, now {off(difference - curve):.1f} dB. Level {level:+.1f} dB."
    if level > 24:
        note += " The microphone is very quiet: turn its gain up on the receiver and match again for less noise."
    return {"level": level, "eq": eq, "matched": time.strftime("%Y-%m-%d %H:%M"), "note": note}


if __name__ == "__main__":
    try:
        out = match(*listen(sys.argv[1]), sung_take())
    except Unusable as e:
        out = {"error": str(e)}
    with open(sys.argv[2] + ".tmp", "w") as f:
        json.dump(out, f)
    os.replace(sys.argv[2] + ".tmp", sys.argv[2])
