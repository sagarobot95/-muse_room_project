"""Checks the choice of microphones and the matching with made-up sounds: no device is needed and nothing is changed.

docker compose exec -T ui python3 /work/scripts/test_mics.py
"""
import json
import sys

import numpy as np

import mic_match
import mics
import pw
import recorder
import vocal_chain
from measure import RATE

results = []


def check(name, ok, more=""):
    print("ok   " if ok else "WRONG", name, more)
    results.append(bool(ok))


def refused(f, *a):
    try:
        f(*a)
    except (mics.MicError, mic_match.Unusable) as e:
        return str(e)
    return ""


# ---- choosing ----
start = mics.read("/nowhere/mics.json")
check("without settings: SM7dB, no second voice", (start["voice"], start["voice2"]) == ("sm7db", "off"))
a = mics.choose(start, {"voice": "dji1"})
check("DJI as the voice", (a["voice"], a["voice2"]) == ("dji1", "off"))
b = mics.choose(mics.choose(start, {"voice2": "dji1"}), {"voice": "dji1"})
check("taking the other voice's microphone swaps them", (b["voice"], b["voice2"]) == ("dji1", "sm7db"))
check("one microphone cannot be both voices", refused(mics.choose, start, {"voice2": "sm7db"}))
check("unknown microphones are refused", refused(mics.choose, start, {"voice": "off"}) and refused(mics.choose, start, {"voice2": "x"}))
check("the level has limits", mics.choose(start, {"voice2_level": 99})["voice2_level"] == mics.LEVEL[1] and refused(mics.choose, start, {"voice2_level": "nan"}))

# ---- the chain ----
cfg = json.load(open("/work/config/vocal.json"))
plain, second = vocal_chain.parameters({**cfg, "mics": start}), vocal_chain.parameters({**cfg, "mics": {**a, "voice2_level": -4}}, "voice2")
same = [k for k in plain if k not in ("muse_vox_match", "muse_vox_comp")]
check("both voices have the same gate, EQ, reverb and delay", all(plain[k] == second[k] for k in same) and len(same) == 5)
differ = [k for k in plain["muse_vox_comp"] if plain["muse_vox_comp"][k] != second["muse_vox_comp"][k]]
check("only the level of the second voice differs", len(differ) == 1 and abs(20 * np.log10(second["muse_vox_comp"][differ[0]] / plain["muse_vox_comp"][differ[0]]) + 4) < 0.01, differ)

# ---- what is recorded ----
node = lambda i, name, n, **p: [{"id": i, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": name, "media.class": "Audio/Source", **p}}}] + [
    {"id": i * 100 + k, "type": "PipeWire:Interface:Port", "info": {"direction": "output", "props": {"node.id": i, "port.id": k, "port.direction": "out", "format.dsp": "32 bit float mono audio"}}} for k in range(n)]
receiver = [{"id": 7, "type": "PipeWire:Interface:Device", "info": {"props": {"device.vendor.id": "0x2ca3"}}}, *node(8, "alsa_input.usb-Some_Name-00.analog-stereo", 2, **{"device.id": 7})]
check("the receiver is known by its maker's number", pw.dji_node(receiver) == "alsa_input.usb-Some_Name-00.analog-stereo")
cam = node(9, "alsa_input.usb-Elgato_Cam_Link_4K-00.analog-stereo", 2)
t = recorder.Tracks([*receiver, *cam], {**start, "voice": "dji1", "voice2": "dji2"})
check("the camera's sound is a track of its own, may be missing, and leaves the second voice in its place", t.stems["camera"] == [16, 17] and not t.needed(16, True) and t.needed(18, False) and t.stems["mix_vocal2"] == [18, 19] == list(range(20))[t.buses[2]])
check("other inputs are not taken for it", pw.dji_node(node(9, "alsa_input.usb-Cam_Link_4K", 2)) is None)
t = recorder.Tracks([], start)
check("without DJI the recording is as before", t.channels == recorder.CHANNELS and t.stems == dict(recorder.STEMS) and not t.extra)
t = recorder.Tracks(receiver, {**start, "voice": "dji1", "voice2": "dji2"})
check("two DJI microphones: raw, matched and mixed tracks", {"dry_dji1", "dry_dji2", "dry_vocal", "dry_vocal2", "mix_vocal2"} <= set(t.stems) and t.channels == recorder.CHANNELS + 6 and len(t.buses) == 3)
check("then the X8 is not needed", not t.needed(2, False))
check("mono matters only for two singers with a DJI microphone each", mics.mixed(t.mics) and not any(mics.mixed({**start, "voice": a, "voice2": b}) for a, b in (("dji2", "off"), ("dji1", "off"), ("sm7db", "dji2"), ("dji1", "sm7db"))))

top = "S   ID  QUANT   RATE    WAIT    BUSY   W/Q   B/Q  ERR FORMAT           NAME \n"
dead = "I   29      0      0   0.0us   0.0us  ???   ???     0                  Dummy-Driver\nR   59      0      0   0.0us   0.0us  ???   ???     0    S32LE 2 48000 alsa_output.pci-1.analog-stereo\nR   85      0      0   0.0us   0.0us  ???   ???     0     F32P 2 48000 muse_guitar_bus\n"
alive = "S   39      0      0    ---     ---   ---   ---     0                  alsa_output.usb-other\nR   59    512  48000   5.4ms  10.0us  0.51  0.00    6    S32LE 2 48000 alsa_output.pci-1.analog-stereo\nR  316      0      0 322.4us   3.0us  0.03  0.00    0     F32P 2 48000  + muse_vocal_bus\n"
check("a clock that stands still is found, a running or sleeping one is left alone", pw.stopped(top + alive + top + dead) == [59] and pw.stopped(top + dead + top + alive) == [])

# ---- mute: out of the mix, not out of the take ----
no, first, second = {"voice": False, "voice2": False}, {"voice": True, "voice2": False}, {"voice": False, "voice2": True}
check("without a mute nothing is multiplied", recorder.mutes([(0, no)], {"unix": 100}, 0, t) == [])
q = recorder.mutes([(0, no), (102, first), (103, second)], {"unix": 100}, recorder.RATE // 2, t)
check("a mute starts when it was clicked", [(b.start, s) for b, s in q] == [(8, [(0, 1.), (72000, 0.), (120000, 1.)]), (t.channels - 2, [(0, 1.), (72000, 1.), (120000, 0.)])], q)
g = np.concatenate([recorder.heard(q[0][1], a, 50000)[:, 0] for a in (0, 50000, 100000)])
check("in and out within 10 ms, also across blocks", g[71999] == 1 and g[72480:120001].max() == 0 and g[120480:].min() == 1 and np.abs(np.diff(g)).max() < .0021)

# ---- matching ----
rng = np.random.default_rng(5)
seconds = 20
n = seconds * RATE
f = np.maximum(np.fft.rfftfreq(n, 1 / RATE), 1)
shape = lambda x, g: np.fft.irfft(np.fft.rfft(x) * 10 ** (g / 20), n)
bell = lambda hz, width: np.exp(-.5 * (np.log2(f / hz) / width) ** 2)
words = np.repeat(rng.random(seconds * 2) < 0.75, RATE // 2) * (0.5 + 0.5 * np.sin(np.arange(n) / RATE * 7) ** 2)       # sung lines and pauses
sung = shape(rng.normal(0, 1, n), -4.5 * np.log2(f / 150) * (f > 150) - 60 * (f < 80)) * words
sung *= 0.3 / np.abs(sung).max()
lapel = shape(sung, 5 * bell(220, .7) - 6 * bell(3500, .8) - 14) + rng.normal(0, 2e-5, n)
silence = np.zeros(n)

out = mic_match.match(lapel, sung, None)
left = shape(lapel, np.interp(np.log2(f), np.log2(mic_match.BANDS), [mic_match.eq_curve(out["eq"], b) for b in mic_match.BANDS]) + out["level"])
la, ta, _ = mic_match.voice(sung)
lb, tb, _ = mic_match.voice(left)
use = (mic_match.BANDS > 125) & (mic_match.BANDS < 9000)
check("a matched microphone has the tone of the SM7dB", np.abs(tb - ta)[use].max() < 2, f"largest difference {np.abs(tb - ta)[use].max():.1f} dB, before {np.abs((mic_match.voice(lapel)[1] - ta + 14)[use]).max():.1f} dB")
check("and its loudness", abs(la - lb) < 0.7, f"{lb - la:+.1f} dB")
itself = mic_match.match(sung, sung, None)
check("a microphone that already matches is left alone", abs(itself["level"]) < 0.5 and all(abs(b["gain"]) < 0.5 for b in itself["eq"]["bands"]))
take = mic_match.match(lapel, silence, ("2026-01-01_120000_x", sung))
check("without the SM7dB a take is the example", "2026-01-01" in take["note"] and abs(take["level"] - out["level"]) < 0.5)
far = mic_match.match(lapel, sung * 0.02, ("2026-01-01_120000_x", sung))
check("an SM7dB that only hears the room is not the example", "2026-01-01" in far["note"])
check("silence is refused", "silent" in refused(mic_match.match, silence, sung, None))
check("nothing to compare with is refused", "nothing to compare" in refused(mic_match.match, lapel, silence, None))
check("a cut off sound is refused", "too loud" in refused(mic_match.match, np.clip(sung * 20, -1, 1), sung, None))
check("mono is noticed, also with a quieter safety track", mic_match.same(lapel, lapel) and mic_match.same(lapel, lapel * 0.5) and not mic_match.same(lapel, sung[::-1]))

print("ALL OK" if all(results) else f"{results.count(False)} WRONG")
sys.exit(not all(results))
