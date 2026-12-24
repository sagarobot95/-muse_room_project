"""Prints the level of every X8 channel over 10 seconds."""
import subprocess

import numpy as np

import pw

node = pw.x8_node(pw.dump())
if not node:
    raise SystemExit("X8 not found. Is it on and connected to the dock?")
p = subprocess.run(["timeout", "-s", "INT", "10", "pw-record", "--target", node, "--channels", "8", "--channel-map",
                    ",".join(f"AUX{i}" for i in range(8)), "--rate", "48000", "--format", "f32", "/tmp/levels.wav"],
                   capture_output=True)
a = pw.read_wav("/tmp/levels.wav", 8)
if not len(a):
    raise SystemExit("no audio received: " + p.stderr.decode())
for name, c in pw.X8_CHANNEL.items():
    peak = 20 * np.log10(max(np.abs(a[:, c]).max(), 1e-9))
    note = "input is off on the X8" if peak < -170 else "nothing connected?" if peak < -65 else \
           "TOO HOT, lower the gain" if peak > -3 else ""
    print(f"{name:5} peak {peak:7.1f} dBFS  {note}")
