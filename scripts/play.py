"""Plays a take's mix.wav from a position in seconds, in the laptop headphones only, never the speakers."""
import os
import subprocess
import sys

import pw
from recorder import RATE, wav_header

FRAME = 6                       # mix.wav is 24-bit stereo with a 44 byte header

path, at = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
sink = pw.laptop_headphones(pw.dump())
if not sink:
    sys.exit("Plug headphones into the laptop first.")
frames = (os.path.getsize(path) - 44) // FRAME
skip = min(max(0, int(at * RATE)), frames)
p = subprocess.Popen(["pw-play", "--target", sink, "/dev/stdin"], stdin=subprocess.PIPE)
try:
    with open(path, "rb") as f:
        f.seek(44 + skip * FRAME)
        p.stdin.write(wav_header(2, frames - skip, 24))
        while chunk := f.read(48000):
            p.stdin.write(chunk)
    p.stdin.close()
except BrokenPipeError:
    pass
sys.exit(p.wait())
