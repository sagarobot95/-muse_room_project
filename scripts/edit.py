"""Trims and cuts without touching the recording, and keeps sound and video in step.

An edit is {"cuts": [[from, to], ...], "fade_in": s, "fade_out": s}, in seconds of the ORIGINAL take. A cut at the very start or end is a trim.
A saved mix has a timeline.json with the parts it keeps, in samples of the original take ("keep"). To cut a video the same way, take the
picture of moment t of the result from moment Timeline.source(t) of the take, for every video frame. Rounding then never adds up.
"""
import numpy as np

RATE = 48000
JOIN = 240                      # samples on either side of a cut that blend into each other (5 ms), without changing the length
SHORTEST = 0.05                 # seconds: anything shorter is not worth cutting or keeping
EMPTY = {"cuts": [], "fade_in": 0.0, "fade_out": 0.0}


def clean(cuts, seconds):
    """Sorted, joined cuts within the take. Raises ValueError when nothing would remain."""
    out, cuts = [], [(float(a), float(b)) for a, b in cuts]
    if not np.isfinite(cuts).all():
        raise ValueError("A cut needs two times.")
    for a, b in sorted((max(0.0, a), min(seconds, b)) for a, b in cuts):
        if b - a < SHORTEST:
            continue
        a = 0.0 if a < SHORTEST else round(a, 3)
        b = seconds if b > seconds - SHORTEST else round(b, 3)
        if out and a - out[-1][1] < SHORTEST:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    if seconds - sum(b - a for a, b in out) < 1:
        raise ValueError("At least one second must remain.")
    return out


class Timeline:
    """Translates between a take and its edited version. Positions are samples."""

    def __init__(self, frames, edit=None):
        edit = edit or EMPTY
        self.frames, self.edit, at = frames, edit, 0
        self.keep = []
        for a, b in edit["cuts"]:
            if round(a * RATE) > at:
                self.keep.append((at, round(a * RATE)))
            at = min(frames, round(b * RATE))
        if at < frames:
            self.keep.append((at, frames))
        self.begin = [0, *np.cumsum([b - a for a, b in self.keep]).tolist()]        # where each part starts in the result
        self.length = self.begin[-1]

    def source(self, position):
        """Place in the take of a place in the result."""
        i = min(max(0, int(np.searchsorted(self.begin, position, "right")) - 1), len(self.keep) - 1)
        return min(self.keep[i][0] + position - self.begin[i], self.keep[i][1])

    def result(self, position):
        """Place in the result of a place in the take. Inside a cut: where the sound continues after it."""
        for (a, b), s in zip(self.keep, self.begin):
            if position < b:
                return s + max(0, position - a)
        return self.length

    def render(self, reader, start, count):
        """Frames of the result. reader(a, b) gives frames a to b of the take."""
        end = min(start + count, self.length)
        out = np.zeros((max(0, end - start), 2))
        for i, ((a, b), s) in enumerate(zip(self.keep, self.begin)):
            before, after = JOIN * (i > 0), JOIN * (i < len(self.keep) - 1)
            lo, hi = max(start, s - before), min(end, s + b - a + after)
            if hi <= lo:
                continue
            x = reader(a + lo - s, min(self.frames, a + hi - s))
            n = np.arange(lo, lo + len(x))
            if before and lo < s + JOIN:
                x = x * np.sin(np.pi / 4 * np.clip((n - s) / JOIN + 1, 0, 2))[:, None]
            if after and hi > s + b - a - JOIN:
                x = x * np.cos(np.pi / 4 * np.clip((n - s - b + a) / JOIN + 1, 0, 2))[:, None]
            out[lo - start:lo - start + len(x)] += x
        n = np.arange(start, end)
        fade_in = max(self.edit["fade_in"] * RATE, JOIN * (self.keep[0][0] > 0))
        fade_out = max(self.edit["fade_out"] * RATE, JOIN * (self.keep[-1][1] < self.frames))
        for size, left in ((fade_in, n), (fade_out, self.length - 1 - n)):
            if size and len(n) and left.min() < size:
                out *= np.sin(np.pi / 2 * np.clip(left / size, 0, 1))[:, None]
        return out
