"""Helpers shared by the test scripts."""
import numpy as np

RATE = 48000


def db(v):
    return 20 * np.log10(max(float(v), 1e-9))


def eq_curve(e, hz):
    """Textbook response in dB of an EQ block (RBJ filters plus a 4th order Butterworth high-pass)."""
    z = np.exp(-2j * np.pi * hz / RATE)
    k = np.tan(np.pi * e["highpass"] / RATE) / np.tan(np.pi * hz / RATE)
    out = 1 / np.sqrt(1 + k ** 8)
    for b in e["bands"]:
        A, w0 = 10 ** (b["gain"] / 40), 2 * np.pi * b["freq"] / RATE
        al, c = np.sin(w0) / (2 * b["q"]), np.cos(w0)
        if b["type"] == "bell":
            B, D = (1 + al * A, -2 * c, 1 - al * A), (1 + al / A, -2 * c, 1 - al / A)
        else:
            s, r = (1 if b["type"] == "highshelf" else -1), 2 * np.sqrt(A) * al
            B = (A * ((A + 1) + s * (A - 1) * c + r), -2 * s * A * ((A - 1) + s * (A + 1) * c), A * ((A + 1) + s * (A - 1) * c - r))
            D = ((A + 1) - s * (A - 1) * c + r, 2 * s * ((A - 1) - s * (A + 1) * c), (A + 1) - s * (A - 1) * c - r)
        out *= abs((B[0] + B[1] * z + B[2] * z * z) / (D[0] + D[1] * z + D[2] * z * z))
    return db(out)


def response(x, y, size=8192):
    """Gain in dB from x to y as a function of frequency. Sounds in y that are unrelated to x average out."""
    win, sxx, sxy = np.hanning(size), 0, 0
    for s in range(0, len(x) - size, size // 2):
        fx, fy = np.fft.rfft(x[s:s + size] * win), np.fft.rfft(y[s:s + size] * win)
        sxx, sxy = sxx + abs(fx) ** 2, sxy + fy * np.conj(fx)
    h, f = np.abs(sxy / sxx), np.fft.rfftfreq(size, 1 / RATE)

    def at(hz, width=0.06):         # average over a narrow band to reduce the scatter
        return db(np.sqrt(np.mean(h[(f > hz * (1 - width)) & (f < hz * (1 + width))] ** 2)))
    return at


class Report:
    fails = 0

    def __call__(self, name, value, target, tol, unit="dB"):
        ok = abs(value - target) <= tol
        self.fails += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:34} {value:8.1f} {unit}  (expected {target:.1f} +/- {tol})")
