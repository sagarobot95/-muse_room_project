"""Checks the arithmetic of tune mode with made-up singers, in a temporary folder: nothing real is read but the settings, nothing is changed.

docker compose exec -T ui python3 /work/scripts/test_tune.py
"""
import json
import os
import sys
import tempfile

import numpy as np

import mics
import tune
import tunes
import vocal_chain
from measure import RATE
from recorder import write_wav

results = []


def check(name, ok, more=""):
    print("ok   " if ok else "WRONG", name, more)
    results.append(bool(ok))


rng = np.random.default_rng(4)


def singer(note, seconds, level=0.12):
    """Sung notes with pauses: harmonics with formants, a little breath."""
    n, t = seconds * RATE, np.arange(seconds * RATE) / RATE
    steps = np.repeat(note * 2 ** (rng.choice([0, 2, 4, 7, 9], seconds * 2) / 12), RATE // 2)
    phase, x = 2 * np.pi * np.cumsum(steps * (1 + .005 * np.sin(2 * np.pi * 5.5 * t))) / RATE, np.zeros(n)
    for k in range(1, 40):
        f = k * note * 1.25
        x += np.sin(k * phase) * k ** -1.1 * sum(np.exp(-.5 * (np.log2(f / c) / .9) ** 2) * g for c, g in ((500, 1), (1500, .7), (3000, .5), (7000, .3)))
    x += rng.normal(0, .01, n) * np.abs(x).max()
    return x / np.sqrt((x ** 2).mean()) * level * np.repeat(rng.random(seconds * 2) < .85, RATE // 2)


def shape(x, f0, width, db):
    f = np.maximum(np.fft.rfftfreq(len(x), 1 / RATE), 1)
    return np.fft.irfft(np.fft.rfft(x) * 10 ** (db * np.exp(-.5 * (np.log2(f / f0) / width) ** 2) / 20), len(x))


def recording(x, noise=1e-5):
    out = np.concatenate([np.zeros(5 * RATE), x[:20 * RATE], x[20 * RATE:30 * RATE] * 1.7])
    return (out + rng.normal(0, noise, len(out))).astype("f4")


approved = open("/work/config/vocal.json").read()
with tempfile.TemporaryDirectory() as folder:
    tunes.FOLDER, tune.TAKES, mics.PATH, work = folder + "/tunes", folder + "/takes", folder + "/mics.json", folder + "/work"
    os.makedirs(work)
    os.makedirs(folder + "/takes/2026-01-01_000000_own")
    me = singer(130, 30)
    c = {**json.loads(approved), "mics": mics.read()}
    first, notes = tune.tune_voice(recording(me), "sm7db", work)
    check("without a take of the user it says so", any("no take with your own voice" in n for n in notes))
    write_wav(folder + "/takes/2026-01-01_000000_own/dry_vocal.wav", len(me), 1, 32, [me])
    own = tune.example("voice", c, work)
    curve = lambda p: tune.flat_curve(tunes.tuned_eq(p))
    out = lambda x, p: tune.voice(tune.sung(tune.part(x, "normal"), tunes.on_voice(c, p), work))[0]

    same, _ = tune.tune_voice(recording(me), "sm7db", work)
    check("the user's own voice stays as it is", np.abs(curve(same) - tune.flat_curve(c["eq"])).max() < 2.5 and abs(same["trim"] - c["trim"]) < 1.5, f"{np.abs(curve(same) - tune.flat_curve(c['eq'])).max():.1f} dB")
    quiet = recording(shape(me, 180, .8, 12) * .2)
    a, notes = tune.tune_voice(quiet, "sm7db", work)
    b, _ = tune.tune_voice(quiet, "sm7db", work)
    check("the same recording gives the same settings", a == b)
    lows = (curve(a) - tune.flat_curve(c["eq"]))[:3].mean()
    check("a boomy, quiet singer gets less low end", lows < -2 and any("Less low end" in n for n in notes), f"{lows:.1f} dB")
    check("and is as loud as the user", abs(out(quiet, a) - own["out"]) < .7, f"{out(quiet, a) - own['out']:+.1f} dB")
    high = recording(singer(260, 30))
    h, _ = tune.tune_voice(high, "sm7db", work)
    check("a higher voice is not made deeper", (curve(h) - tune.flat_curve(c["eq"]))[:4].max() < 2.5 and h["eq"]["highpass"] > same["eq"]["highpass"], f"low cut {h['eq']['highpass']} Hz")
    check("as loud as the user too", abs(out(high, h) - own["out"]) < .7)
    loud, _ = tune.tune_voice(recording(me, .004), "sm7db", work)
    check("a noisy room moves the gate up", loud["gate"]["threshold"] > same["gate"]["threshold"], f"{same['gate']['threshold']} to {loud['gate']['threshold']} dB")
    for name, x in (("silence", np.zeros(35 * RATE, "f4")), ("two seconds of singing", recording(np.concatenate([me[:2 * RATE], np.zeros(28 * RATE)])))):
        try:
            tune.tune_voice(x, "sm7db", work)
            check(name + " is refused", False)
        except tune.Unusable:
            check(name + " is refused", True)

    # ---- keeping and using ----
    write_wav(work + "/sample.wav", len(high), 1, 32, [high])
    ident = tunes.save("voice", {"name": "Ásha K.", "made": "2026-01-01", "mic": "sm7db", "sliders": {"warmth": 0, "clarity": 2, "reverb": -3, "level": 1}, **h}, work + "/sample.wav")
    m = mics.read()
    m["presets"]["voice2"] = ident
    mics.write(m)
    plain, tuned = vocal_chain.load(voice="voice"), vocal_chain.load(voice="voice2")
    check("only the chosen voice is tuned", {k: v for k, v in plain.items() if k != "mics"} == json.loads(approved) and tuned["eq"] != plain["eq"])
    check("the reverb stays the user's, moved by the slider only", tuned["reverb"] == {**plain["reverb"], "level": plain["reverb"]["level"] - 3} and tuned["reverb_duck"] == plain["reverb_duck"])
    vocal_chain.parameters(tuned, "voice2")
    check("it is in the list, with its recording", tunes.listing()["voice"] == [{"id": "asha-k", "name": "Ásha K.", "made": "2026-01-01", "mic": "sm7db", "again": True}])
    check("other scripts get an id as well", tunes.identity("आशा").startswith("x") and tunes.path("voice", tunes.identity("आशा")))
    tunes.delete("voice", ident)
    check("a deleted tuning falls back to the user's sound", vocal_chain.load(voice="voice2")["eq"] == plain["eq"] and tunes.listing()["voice"] == [])
    try:
        tunes.path("voice", "../../vocal")
        check("no way out of the folder", False)
    except ValueError:
        check("no way out of the folder", True)
check("the approved settings file is untouched", open("/work/config/vocal.json").read() == approved)
print("ALL OK" if all(results) else f"{results.count(False)} WRONG")
sys.exit(not all(results))
