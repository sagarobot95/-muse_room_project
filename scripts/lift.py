"""Finds the pauses of the voice in a finished take and rides the guitar up in them. Used by remix.py, never live.

A recording allows looking ahead: the guitar is back at its normal level before the voice returns.
This is a slow level ride, not compression. While the voice sings the lift is exactly 0 dB.
"""
import numpy as np

from recorder import RATE

STEP = RATE // 100              # the voice is judged every 10 ms
UNDER_SINGING = 18              # dB below loud singing that still counts as voice
SHORT, LONG = 1.0, 2.5          # a pause up to SHORT seconds gets no lift, from LONG seconds the full lift
AFTER, UP = 0.15, 0.7           # seconds: wait after the last word, then rise
DOWN, BEFORE = 0.5, 0.1         # seconds: fall, finished this long before the next word


def db(v):
    return 20 * np.log10(np.maximum(v, 1e-9))


def pauses(voice):
    """(start, end) in seconds of every stretch without voice."""
    spectrum = np.fft.rfft(voice)
    f = np.fft.rfftfreq(len(voice), 1 / RATE)
    spectrum[(f < 150) | (f > 5000)] = 0
    v = np.fft.irfft(spectrum, len(voice))
    n = len(v) // STEP
    power = (v[:n * STEP].reshape(n, STEP) ** 2).mean(1)
    level = db(np.sqrt(np.convolve(power, np.ones(5) / 5, "same")))
    loud = np.percentile(level, 95)
    if loud < -40:
        raise ValueError("there is no singing in this take")
    on = level > loud - UNDER_SINGING
    # Ignore blips under 60 ms, such as a knock on the stand.
    edge = np.flatnonzero(np.diff(np.concatenate([[0], on.astype(int), [0]])))
    sung = [(a, b) for a, b in zip(edge[::2], edge[1::2]) if b - a >= 6]
    out, last = [], 0
    for a, b in sung + [(n, n)]:
        if a > last:
            out.append((last * STEP / RATE, a * STEP / RATE))
        last = b
    return out


def curve(gaps, frames, lift):
    """Lift in dB for every sample: 0 while singing, up to `lift` in the pauses."""
    t = np.arange(0, frames, STEP) / RATE
    end, out = frames / RATE, np.zeros(len(t))
    smooth = lambda x: 0.5 - 0.5 * np.cos(np.pi * np.clip(x, 0, 1))
    for a, b in gaps:
        size = lift * np.clip((b - a - SHORT) / (LONG - SHORT), 0, 1)
        up = smooth((t - a - AFTER) / UP) if a > 0 else np.ones(len(t))                     # already lifted at the start of the song
        down = smooth((b - BEFORE - t) / DOWN) if b < end - 0.05 else np.ones(len(t))       # stays lifted at the end
        inside = (t >= a) & ((t < b) | (b >= end - 0.05))
        out[inside] = np.maximum(out, size * np.minimum(up, down))[inside]
    return np.interp(np.arange(frames) / RATE, t, out)
