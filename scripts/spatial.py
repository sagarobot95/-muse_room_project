"""3D sound for headphones: places the instruments of a remix around the listener.

The ear filters are measured from the IEM BinauralDecoder (7th-order Ambisonics), so the sound is the plugin's, but no
live plugin host is needed. Below 150 Hz everything stays mono and is not placed, which keeps the bass solid.
No room, echo or reverb is added. Angles in degrees: azimuth 0 is in front, 90 left, -90 right, 180 behind.

spatial.py measure <file.npy>    writes the filters, (64 Ambisonic channels, 2 ears, samples)
"""
import sys

import numpy as np

RATE = 48000
IEM = "/usr/lib/x86_64-linux-gnu/iem-plugin-suite/vst/"
ORDER = 7
TAPS = 512
BASS = 150
REACH = 2048 + TAPS             # samples of sound needed before and after a block
SCENE = {"voice": {"az": 0, "width": 30, "el": 0}, "voice2": {"az": -18, "width": 30, "el": 0}, "acoustic": {"az": 35, "width": 30, "el": 0},
         "marshall": {"az": -35, "width": 0, "el": 0}, "drums": {"az": 180, "width": 130, "el": 0}}
LIMITS = {"az": (-180, 180), "width": (0, 180), "el": (-40, 90)}


def measure(path):
    import vst2
    p = vst2.Plugin(IEM + "libBinauralDecoder.so")
    n, gap = (ORDER + 1) ** 2, 1024
    if p.e.contents.numInputs < n or p.set("Input Normalization", 1.0) != "SN3D" or p.set("Headphone Equalization", 0.0) != "OFF":
        raise RuntimeError("the decoder does not have the expected settings")
    x = np.zeros((n * gap, n), "f4")
    x[np.arange(n) * gap, np.arange(n)] = 1
    y = p.run(x)[:, :2].reshape(n, gap, 2)
    if np.abs(y[:, TAPS:]).max() > 1e-4 * np.abs(y).max():
        raise RuntimeError("the filters are longer than expected")
    np.save(path, y[:, :TAPS].transpose(0, 2, 1))


def harmonics(az, el):
    """Ambisonic gains (ACN order, SN3D) of a sound from one direction."""
    a, s, c = np.radians(az), np.sin(np.radians(el)), np.cos(np.radians(el))
    leg = np.zeros((ORDER + 1, ORDER + 1))
    for m in range(ORDER + 1):                  # associated Legendre functions, without the alternating sign
        leg[m, m] = 1 if m == 0 else leg[m - 1, m - 1] * (2 * m - 1) * c
        for n in range(m + 1, ORDER + 1):
            leg[n, m] = ((2 * n - 1) * s * leg[n - 1, m] - (n + m - 1) * (leg[n - 2, m] if n - 2 >= m else 0)) / (n - m)
    fact = np.cumprod([1.0] + list(range(1, 2 * ORDER + 1)))
    out = []
    for n in range(ORDER + 1):
        for m in range(-n, n + 1):
            k = abs(m)
            out.append(np.sqrt((2 - (m == 0)) * fact[n - k] / fact[n + k]) * leg[n, k] * (np.cos(k * a) if m >= 0 else np.sin(k * a)))
    return np.array(out)


def pair(place):
    """Directions of the left and right channel. The left channel stays on the listener's left, also behind."""
    az, half = place["az"], place["width"] / 2
    if abs(az) > 90:
        half = -half
    return az + half, az - half


class Space:
    def __init__(self, path):
        self.ears = np.load(path)
        front = self.direction(0, 0).mean(0)
        f = np.fft.rfftfreq(8192, 1 / RATE)
        H = np.fft.rfft(front, 8192)
        self.level = 1 / np.sqrt((np.abs(H[(f > 300) & (f < 4000)]) ** 2).mean())       # in front as loud as the plain mix
        phase = np.unwrap(np.angle(H))
        band = (f > 150) & (f < 500)
        self.delay = -np.polyfit(2 * np.pi * f[band] / RATE, phase[band], 1)[0]          # travel time inside the filters, in samples
        t = np.arange(-2048, 2049)
        low = 2 * BASS / RATE * np.sinc(2 * BASS / RATE * t) * np.blackman(len(t))
        self.low = low / low.sum()
        self.cache = {}

    def direction(self, az, el):
        return np.tensordot(harmonics(az, el), self.ears, 1)

    def filters(self, place, size):
        """Spectra (2 channels, 2 ears) that turn a stereo track into what the ears hear. Centred on time zero."""
        key = (place["az"], place["width"], place["el"], size)
        if key not in self.cache:
            if len(self.cache) > 64:
                self.cache.clear()
            w = 2 * np.pi * np.fft.rfftfreq(size)
            around = np.zeros(size)
            around[np.arange(-2048, 2049) % size] = self.low
            low = np.fft.rfft(around).real
            h = np.stack([self.direction(az, place["el"]) for az in pair(place)])
            self.cache[key] = 0.5 * ((1 - low) * self.level * np.fft.rfft(h, size) * np.exp(1j * w * self.delay) + low)
        return self.cache[key]

    def render(self, x, place):
        """x: (REACH + n + REACH, 2) -> (n, 2)."""
        size = 1 << int(np.ceil(np.log2(len(x))))
        X = np.fft.rfft(x, size, axis=0)
        H = self.filters(place, size)
        return np.fft.irfft(X[:, 0, None] * H[0].T + X[:, 1, None] * H[1].T, size, axis=0)[REACH:len(x) - REACH]


if __name__ == "__main__":
    measure(sys.argv[2])
