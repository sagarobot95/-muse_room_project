"""Measures the running vocal chain with test signals (about 20 s) and compares it with config/vocal.json.

Run with ./muse_room.sh test. The chain disconnects the X8 and the headphones meanwhile, so not during a take.
"""
import json
import signal as signal_module
import subprocess
import sys
import time
import wave

import numpy as np

import pw
from measure import eq_curve

RATE = 48000
cfg = json.load(open("/work/config/vocal.json"))
db = lambda v: 20 * np.log10(max(float(v), 1e-9))
rms = lambda x: np.sqrt(np.mean(np.square(x)))
t = lambda s: np.arange(int(s * RATE)) / RATE

rng = np.random.default_rng(1)
noise = rng.normal(0, 10 ** (-28 / 20), 6 * RATE)
quiet = 10 ** (-60 / 20) * np.sqrt(2) * np.sin(2 * np.pi * 1000 * t(2))
loud = 10 ** (-12 / 20) * np.sin(2 * np.pi * 1000 * t(2))
gap = lambda s: np.zeros(int(s * RATE))
# Undo the trim so the chain itself always sees the same test levels.
signal = np.concatenate([gap(0.5), noise, gap(2.5), quiet, gap(0.5), loud, gap(3)]) * 10 ** (-cfg["trim"] / 20)
marks = {"noise": (1.5, 6.3), "quiet": (10.0, 10.9), "loud": (12.5, 13.4), "tail": (13.6, 16.0)}

with wave.open("/tmp/stim.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(4); w.setframerate(RATE)
    signal = np.clip(signal, -1, 1)
    w.writeframes((signal * (2**31 - 1)).astype("<i4").tobytes())

taps = [("muse_vox_gate", 0), ("muse_vox_eq", 0), ("muse_vox_comp", 0), ("muse_vox_duck", 0),
        ("muse_vox_delay", 0), ("muse_vocal_bus", 0), ("muse_vocal_bus", 1)]
n = len(taps) + 1       # the last channel records the stimulus itself
rec = subprocess.Popen(["pw-record", "--target", "0", "-P", "{ node.name=muse_test_rec }", "--channels", str(n),
                        "--channel-map", ",".join(f"AUX{i}" for i in range(n)), "--rate", str(RATE),
                        "--format", "f32", "/tmp/rec.wav"])
time.sleep(3)           # the chains see the recorder and disconnect the mics and headphones first
play = subprocess.Popen(["pw-play", "--target", "0", "-P", "{ node.name=muse_test_play }", "/tmp/stim.wav"])
for _ in range(50):
    objs = pw.dump()
    ri, po = pw.ports(objs, "muse_test_rec", "in"), pw.ports(objs, "muse_test_play", "out")
    if len(ri) == n and po:
        break
    time.sleep(0.05)
for i, (node, p) in enumerate(taps):
    subprocess.run(["pw-link", str(pw.ports(objs, node, "out")[p]), str(ri[i])], check=True)
subprocess.run(["pw-link", str(po[0]), str(ri[n - 1])], check=True)
subprocess.run(["pw-link", str(po[0]), str(pw.ports(objs, "muse_vox_gate", "in")[0])], check=True)
time.sleep(len(signal) / RATE + 0.5)
rec.send_signal(signal_module.SIGINT); rec.wait(); play.terminate(); play.wait()

a = pw.read_wav("/tmp/rec.wav", n)
gate, eq, comp, plate, delay, busl, busr, stim = a.T
# Line the recording up with the stimulus, which starts with 0.5 s of digital silence.
offset = np.flatnonzero(np.abs(stim) > 1e-4)[0] / RATE - 0.5
cut = lambda x, k: x[int((marks[k][0] + offset) * RATE): int((marks[k][1] + offset) * RATE)]

fails = 0


def report(name, value, target, tol, unit="dB"):
    global fails
    ok = abs(value - target) <= tol
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name:34} {value:8.1f} {unit}  (expected {target:.1f} +/- {tol})")


# EQ curve: averaged spectrum ratio of EQ output to EQ input
size = 16384
win = np.hanning(size)
x, y = cut(gate, "noise"), cut(eq, "noise")
sxx, sxy = 0, 0
for s in range(0, len(x) - size, size // 2):
    fx, fy = np.fft.rfft(x[s:s + size] * win), np.fft.rfft(y[s:s + size] * win)
    sxx, sxy = sxx + abs(fx) ** 2, sxy + fy * np.conj(fx)
h, f = np.abs(sxy / sxx), np.fft.rfftfreq(size, 1 / RATE)
at = lambda hz: db(h[np.argmin(abs(f - hz))])


for hz in (45, 90, 150, 260, 1000, 3500, 11000, 16000):
    report(f"EQ at {hz} Hz", at(hz), eq_curve(cfg["eq"], hz), 1.0)

g, k = cfg["gate"], cfg["compressor"]
report("gate cut on a -60 dB sound", db(rms(cut(gate, "quiet"))) - db(rms(cut(stim, "quiet"))), g["reduction"] + cfg["trim"], 3)
report("gate on a loud note", db(rms(cut(gate, "loud"))) - db(rms(cut(stim, "loud"))), cfg["trim"], 0.5)
level = db(rms(cut(eq, "loud")))
over = max(0, level - k["threshold"])
report("compressor gain on a loud note", db(rms(cut(comp, "loud"))) - level, k["makeup"] - over * (1 - 1 / k["ratio"]), 1)
sung, tail = db(rms(cut(plate, "loud"))), db(rms(cut(plate, "tail")[: RATE // 2]))
report("reverb rises when the note stops", tail - sung, 6, 6)
if not cfg["delay"]["on"]:
    report("delay is silent when off", db(np.abs(delay).max()), -180, 60)
elif cfg["delay"]["mode"] == "slapback":
    first = np.flatnonzero(np.abs(comp) > 0.1)
    c0 = first[first / RATE > 11.4 + offset][0]
    d0 = c0 + np.flatnonzero(np.abs(delay[c0:]) > 0.3 * np.abs(cut(delay, "loud")).max())[0]
    report("slapback time", (d0 - c0) / RATE * 1000, cfg["delay"]["slapback_ms"], 5, "ms")
bus_peak = db(max(np.abs(busl).max(), np.abs(busr).max()))
print(f"info bus peak {bus_peak:.1f} dBFS, reverb under note {sung:.1f} dB, tail {tail:.1f} dB, delay {db(rms(cut(delay, 'loud'))):.1f} dB")
print("VOCAL ALL OK" if not fails else f"VOCAL {fails} FAILED")
sys.exit(bool(fails))
