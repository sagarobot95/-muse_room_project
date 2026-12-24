"""Measures the running guitar mixer with test noise (about 15 s) and compares it with config/guitar.json.

Run with ./muse_room.sh test. The chain disconnects the X8, voice and headphones meanwhile, so not during a take.
"""
import json
import signal
import subprocess
import sys
import time
import wave

import numpy as np

import pw
from measure import RATE, Report, db, eq_curve, response

cfg = json.load(open("/work/config/guitar.json"))
rng = np.random.default_rng(2)
SECONDS = 12
a_noise, b_noise, d_noise = rng.normal(0, 10 ** (-20 / 20), (3, SECONDS * RATE))
key = 10 ** (-15 / 20) * np.sqrt(2) * np.sin(2 * np.pi * 700 * np.arange(SECONDS * RATE) / RATE)
key[: SECONDS // 2 * RATE] = 0          # the "voice" sings only in the second half
stim = np.clip(np.stack([a_noise, b_noise, key, d_noise], 1), -1, 1)
stim = np.concatenate([np.zeros((RATE // 2, 4)), stim])
with wave.open("/tmp/gstim.wav", "wb") as w:
    w.setnchannels(4); w.setsampwidth(4); w.setframerate(RATE)
    w.writeframes((stim * (2**31 - 1)).astype("<i4").tobytes())

taps = [("muse_gtr_marshall", 0), ("muse_gtr_acoustic", 0), ("muse_gtr_mixer", 0), ("muse_gtr_mixer", 1),
        ("muse_gtr_pocket", 0), ("muse_guitar_bus", 0), ("muse_guitar_bus", 1),
        ("muse_gtr_drums", 0), ("muse_gtr_drums", 1), ("muse_gtr_drumeq", 0)]
n = len(taps) + 4
rec = subprocess.Popen(["pw-record", "--target", "0", "-P", "{ node.name=muse_gtest_rec }", "--channels", str(n),
                        "--channel-map", ",".join(f"AUX{i}" for i in range(n)), "--rate", str(RATE), "--format", "f32", "/tmp/grec.wav"])
time.sleep(3)           # the chains see the recorder and disconnect the mics and headphones first
play = subprocess.Popen(["pw-play", "--target", "0", "-P", "{ node.name=muse_gtest_play }", "--channel-map", "AUX0,AUX1,AUX2,AUX3", "/tmp/gstim.wav"])
for _ in range(50):
    objs = pw.dump()
    ri, po = pw.ports(objs, "muse_gtest_rec", "in"), pw.ports(objs, "muse_gtest_play", "out")
    if len(ri) == n and len(po) == 4:
        break
    time.sleep(0.05)
link = lambda a, b: subprocess.run(["pw-link", str(a), str(b)], check=True)
for i in range(4):
    link(po[i], ri[len(taps) + i])
for i, (node, p) in enumerate(taps):
    link(pw.ports(objs, node, "out")[p], ri[i])
for s in (0, 1):
    link(po[0], pw.ports(objs, "muse_gtr_marshall", "in")[s])
    link(po[1], pw.ports(objs, "muse_gtr_acoustic", "in")[s])
    link(po[3], pw.ports(objs, "muse_gtr_drumeq", "in")[s])
    link(po[2], pw.ports(objs, "muse_gtr_pocket", "in")[2 + s])
time.sleep(len(stim) / RATE + 0.5)
rec.send_signal(signal.SIGINT); rec.wait(); play.terminate(); play.wait()

marshall, acoustic, mixl, mixr, pocket, busl, busr, druml, drumr, drumeq, sa, sb, sk, sd = pw.read_wav("/tmp/grec.wav", n).T
sung = np.flatnonzero(np.abs(sk) > 0.05)
start, end = sung[0], sung[-1]
silent, singing = slice(start - 4 * RATE, start - RATE // 4), slice(start + RATE, end - RATE // 4)
whole = slice(start - 4 * RATE, end - RATE // 4)

# Solve for both guitars' gains together, so a loud one cannot disturb the reading of a quiet one.
gains = np.linalg.lstsq(np.stack([marshall[whole], acoustic[whole]], 1).astype(float),
                        np.stack([mixl[whole], mixr[whole]], 1).astype(float), rcond=None)[0]
report = Report()
for i, (name, src, eq) in enumerate((("marshall", sa, marshall), ("acoustic", sb, acoustic))):
    c = cfg[name]
    curve = response(src[whole], eq[whole])
    for hz in (100, 270, 1000, 5000):
        report(f"{name} EQ at {hz} Hz", curve(hz, 0.02 if hz < 200 else 0.06), eq_curve(c["eq"], hz) if c["eq"]["on"] else 0, 1.0)
    for j, side in enumerate(("left", "right")):
        gain = db(abs(gains[i, j]))
        if not c["on"]:
            report(f"{name} is off, {side}", max(gain, -60), -60, 0)
        elif c["pan"] == 0:
            report(f"{name} level, {side}", gain, c["level"], 0.7)
d = cfg.get("drums", {"on": False, "level": 0, "pan": 0})
for side, out in (("left", druml), ("right", drumr)):
    level = db(abs(np.dot(drumeq[whole].astype(float), out[whole]) / np.dot(drumeq[whole].astype(float), drumeq[whole])))
    if not d["on"]:
        report(f"drums are off, {side}", max(level, -60), -60, 0)
    elif d["pan"] == 0:
        report(f"drums level, {side}", level, d["level"], 0.7)
if "eq" in d:
    curve = response(sd[whole], drumeq[whole])
    for hz in (60, 100, 200, 1000):
        report(f"drums EQ at {hz} Hz", curve(hz, 0.1 if hz < 200 else 0.06), eq_curve(d["eq"], hz) if d["eq"]["on"] else 0, 1.0)
p = cfg["vocal_pocket"]
if any(cfg[g]["on"] for g in ("marshall", "acoustic")):
    centre = (p["from"] * p["to"]) ** 0.5
    quiet, sing = response(mixl[silent], pocket[silent]), response(mixl[singing], pocket[singing])
    report("pocket without the voice", quiet(centre), 0, 0.5)
    report("pocket while singing", sing(centre), -p["depth"] if p["on"] else 0, 0.8)
    report("600 Hz while singing", sing(600), 0, 0.5)
    report("8 kHz while singing", sing(8000), 0, 0.5)
print(f"info bus peak {db(max(np.abs(busl).max(), np.abs(busr).max())):.1f} dBFS")
print("GUITAR ALL OK" if not report.fails else f"GUITAR {report.fails} FAILED")
sys.exit(bool(report.fails))
