"""The look of the camera picture: LUT and picture controls. One saved setting, shared by the camera view, the control page and Hambe.

`develop` is the exact recipe on the processor, for Hambe's eyes and a later export. camera.html does the same on the graphics card (function `look`):
change both together, test_camera.py --browser-values prints what the browser must show.
"""
import fcntl
import glob
import json
import os
import re
import subprocess

import numpy as np

LUTS = "/work/luts"
FILE = "/work/config/look/look.json"
# name: (lowest, highest, step). Everything at 0 changes nothing. exposure is in stops.
RANGE = {"strength": (0, 100, 1), "exposure": (-2, 2, .1), "contrast": (-100, 100, 1), "highlights": (-100, 100, 1), "shadows": (-100, 100, 1),
         "fade": (0, 100, 1), "saturation": (-100, 100, 1), "warmth": (-100, 100, 1)}
START = {"lut": "", "strength": 100, **{k: 0 for k in RANGE if k != "strength"}}


class LookError(Exception):
    """The text is shown to the user."""


def lut_files():
    """{name: path}. Looking up a name here, not on the disk, keeps every other file out of reach."""
    return {os.path.basename(p)[:-5]: p for p in sorted(glob.glob(LUTS + "/*.[cC][uU][bB][eE]"), key=str.lower)}


def read_cube(path):
    """(size, colours as float32, red changing fastest) of a 3D LUT. ValueError when it is not one that can be shown."""
    size, rows = 0, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            word = line.split()
            if not word or word[0].startswith("#") or word[0] == "TITLE":
                continue
            if word[0] == "LUT_3D_SIZE":
                size = int(word[1])
            elif word[0] in ("DOMAIN_MIN", "DOMAIN_MAX", "LUT_3D_INPUT_RANGE"):
                want = {"DOMAIN_MIN": [0, 0, 0], "DOMAIN_MAX": [1, 1, 1], "LUT_3D_INPUT_RANGE": [0, 1]}[word[0]]
                if [float(w) for w in word[1:]] != want:
                    raise ValueError("its input range is not 0 to 1")
            elif word[0][0].isalpha():
                raise ValueError(f"{word[0]} is not supported")
            else:
                rows.append(word)
    table = np.array(rows, dtype=np.float32) if rows else np.zeros((0, 3), np.float32)
    if not 2 <= size <= 65 or table.shape != (size ** 3, 3) or not np.isfinite(table).all():
        raise ValueError("it is not a complete 3D LUT")
    return size, table


def clean(new):
    """The known settings in a wish, checked and within their limits."""
    out = {}
    for k, v in new.items():
        if k == "lut":
            if v not in ("", *lut_files()):
                raise LookError("There is no LUT with that name.")
            out[k] = v
        elif k in RANGE and v is not None:
            low, high, step = RANGE[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
                raise LookError(f"{k} must be a number.")
            v = round(round(max(low, min(high, v)) / step) * step, 1)
            out[k] = v if step < 1 else int(v)
    if not out:
        raise LookError("Say what to change: lut, " + ", ".join(RANGE) + ".")
    return out


def read():
    try:
        with open(FILE) as f:
            saved = json.load(f)
        now = {**START, **{k: v for k, v in saved.items() if k in START}}
        return now if now["lut"] in ("", *lut_files()) else {**now, "lut": ""}
    except (OSError, ValueError, AttributeError):
        return dict(START)


def change(new):
    """Saves the wish and returns the whole setting. The page and the camera view may both write: one after the other."""
    new = clean(new)
    with open(FILE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = {**read(), **new}
        with open(FILE + ".tmp", "w") as f:
            json.dump(now, f, indent=1)
        os.replace(FILE + ".tmp", FILE)
    return now


def differences(a, b):
    """The changes between two settings in plain words."""
    out = [f"Look {a['lut'] or 'No LUT'} → {b['lut'] or 'No LUT'}"] if a["lut"] != b["lut"] else []
    return out + [f"{k.capitalize()} {a[k]:+g} → {b[k]:+g}" if k not in ("strength", "fade") else f"{k.capitalize()} {a[k]} → {b[k]}" for k in RANGE if a[k] != b[k]]


# ---- the recipe
A, B, C, D, E = .432699, .646596, .037584, .030001, 5.0     # Sony S-Log2: y = A log10(light + C) + B, straight below 0


def light_of(code):
    y = (code * 1023 - 64) / 876
    return np.where(y >= D, 10 ** ((y - B) / A) - C, (y - D) / E)


def code_of(light):
    y = np.where(light >= 0, A * np.log10(np.maximum(light, 0) + C) + B, light * E + D)
    return (y * 876 + 64) / 1023


def through(cube, x):
    """The LUT's colour for each value, mixed from the 8 nearest ones."""
    n, table = cube
    p = np.clip(x, 0, 1) * (n - 1)
    i = np.minimum(p.astype(int), n - 2)
    f, out = p - i, 0
    for k in range(8):
        d = np.array([k & 1, k >> 1 & 1, k >> 2])
        q = i + d
        out = out + np.where(d, f, 1 - f).prod(-1)[..., None] * table[q[..., 0] + n * (q[..., 1] + n * q[..., 2])]
    return out


def develop(picture, s, cube=None):
    """picture: RGB 0 to 1 as the Cam Link's MJPEG decodes. Returns RGB 0 to 1 as shown."""
    x = (picture * 219 + 16) / 255                                          # the camera's own S-Log2 values
    if s["exposure"] or s["warmth"]:                                        # like opening the lens, or another white balance
        x = code_of(light_of(x) * 2 ** (s["exposure"] + np.array([.5, 0, -.5]) * s["warmth"] / 100))
    c = np.clip((x * 255 - 16) / 219, 0, 1)
    if cube is not None:
        c = c + (through(cube, x) - c) * s["strength"] / 100
    c = np.clip(c, 0, 1)
    if s["contrast"]:                                                       # around a middle grey, black and white stay
        g, m = 2 ** (s["contrast"] / 100), .4
        c = np.where(c < m, m * (c / m) ** g, 1 - (1 - m) * ((1 - c) / (1 - m)) ** g)
    y = (c @ [.2126, .7152, .0722])[..., None]
    if s["shadows"] or s["highlights"]:
        new = y + .9 * y * (1 - y) * (s["shadows"] / 100 * (1 - y) ** 2 + s["highlights"] / 100 * y ** 2)
        c, y = c * new / np.maximum(y, 1e-4), new
    c = y + (c - y) * (1 + s["saturation"] / 100)
    f = s["fade"] / 100 * .15
    return np.clip(f + np.clip(c, 0, 1) * (1 - f), 0, 1)


def see(jpeg, s, width=640):
    """A camera picture as the user sees it: (JPEG, what can be measured in it). Brightness is 0 black to 100 white."""
    h = width * 9 // 16
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-vf", f"scale={width}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], input=jpeg, capture_output=True, timeout=20).stdout
    if len(raw) != width * h * 3:
        raise LookError("The camera's picture could not be read.")
    files = lut_files()
    rgb = develop(np.frombuffer(raw, np.uint8).reshape(h, width, 3) / 255, s, read_cube(files[s["lut"]]) if s["lut"] else None)
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{h}", "-i", "-", "-q:v", "3", "-f", "mjpeg", "-"],
                         input=(rgb * 255).round().astype(np.uint8).tobytes(), capture_output=True, timeout=20).stdout
    return out, measure(rgb)


def measure(rgb):
    y = rgb @ [.2126, .7152, .0722] * 100
    third = rgb.shape[1] // 3
    left, right = y[:, :third].mean(), y[:, -third:].mean()
    return {"average": round(y.mean()), "darkest": round(np.percentile(y, 2)), "brightest": round(np.percentile(y, 98)),
            "saturation": round((rgb.max(-1) - rgb.min(-1)).mean() * 100), "warm": round((rgb[..., 0] - rgb[..., 2]).mean() * 100),
            "side": "left" if left > right else "right", "ratio": round(max(left, right) / max(min(left, right), .5), 1)}


# ---- names of looks: "EternaLeg" is the version of Eterna for older Sony cameras such as the a7C
def plain(name):
    return re.sub(r"[\s_-]*(legacy|leg)\b", "", name, flags=re.I).strip()


def looks():
    return sorted({plain(n) for n in lut_files()}, key=str.lower)


def find(word, now=""):
    """The LUT file for a look's name, in the version that is in use, otherwise the one for older cameras."""
    key = lambda n: re.sub(r"[^a-z0-9]", "", n.lower())
    if key(word) in ("", "none", "nolut", "off"):
        return ""
    names = [n for n in lut_files() if key(word) in (key(n), key(plain(n)))]
    if not names:                                       # "velvia" for "Fuji Velvia", "fujifilm classic chrome film look"
        w = re.sub(r"fujifilm|fuji|kodak|film|look|simulation", "", key(word))
        part = [n for n in lut_files() if len(w) > 3 and (w in key(plain(n)) or key(re.sub("^(Fuji|Kodak) ", "", plain(n))) in w)]
        names = [n for n in part if plain(n) == min((plain(x) for x in part), key=len)]
    if not names:
        raise LookError("There is no such look. Looks: " + ", ".join(looks()))
    newer = bool(now) and plain(now) == now and any(n != now and plain(n) == now for n in lut_files())       # film looks have one version for all cameras
    return next((n for n in names if key(n) == key(word) and key(n) != key(plain(n))), None) or sorted(names, key=lambda n: (plain(n) == n) != newer)[0]
