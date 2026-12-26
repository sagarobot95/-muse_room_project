"""Saved tunings: one per singer or instrument, chosen for a voice or a guitar on the page.

A tuning is laid over the user's own settings (config/vocal.json, config/guitar.json) and never written into them. Without one, a voice or
guitar has exactly the user's own sound. A singer's tuning holds gate, EQ, compressor and level; the reverb always comes from the user's settings.
A guitar's tuning holds an EQ and a level difference.

config/tunes/<voice | acoustic | marshall>/<id>/preset.json, and sample.wav: the untouched recording it was made from. Both stay on this laptop.
Which one is in use: "presets" in config/mics.json.
"""
import json
import os
import re
import shutil
import unicodedata

FOLDER = "/work/config/tunes"
SLOTS = {"voice": "voice", "voice2": "voice", "acoustic": "acoustic", "marshall": "marshall"}       # where a tuning is used: its kind
SLIDERS = {"warmth": (-6, 6), "clarity": (-6, 6), "reverb": (-10, 10), "level": (-10, 10)}          # dB
BANDS = [(160, "lowshelf", 0.7), (300, "bell", 1), (650, "bell", 1), (1300, "bell", 1), (2800, "bell", 0.9), (7000, "highshelf", 0.7)]
SHARE = {"warmth": (1, .5, 0, 0, 0, 0), "clarity": (0, 0, 0, 0, .7, 1)}         # how much of a slider goes to each of these bands


def path(kind, ident):
    if kind not in SLOTS.values() or not re.fullmatch(r"[a-z0-9-]{1,60}", ident or ""):
        raise ValueError("no such tuning")
    return f"{FOLDER}/{kind}/{ident}"


def identity(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40]
    return plain or "x" + "-".join(f"{ord(ch):x}" for ch in name[:8])           # a name in another script


def read(kind, ident):
    """A tuning, or None when there is none with this id."""
    try:
        with open(path(kind, ident) + "/preset.json") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return None


def listing():
    out = {k: [] for k in ("voice", "acoustic", "marshall")}
    for kind, found in out.items():
        for ident in sorted(os.listdir(f"{FOLDER}/{kind}")) if os.path.isdir(f"{FOLDER}/{kind}") else []:
            p = read(kind, ident)
            if p:
                found.append({"id": ident, "name": p["name"], "made": p["made"], "mic": p.get("mic"), "again": os.path.exists(path(kind, ident) + "/sample.wav")})
    return out


def save(kind, p, sample):
    folder = path(kind, identity(p["name"]))
    os.makedirs(folder, exist_ok=True)
    if sample != folder + "/sample.wav":
        shutil.copy(sample, folder + "/sample.wav.tmp")
        os.replace(folder + "/sample.wav.tmp", folder + "/sample.wav")
    with open(folder + "/preset.json.tmp", "w") as f:
        json.dump(p, f, indent=2, ensure_ascii=False)
    os.replace(folder + "/preset.json.tmp", folder + "/preset.json")
    return identity(p["name"])


def delete(kind, ident):
    folder = path(kind, ident)
    for f in ("preset.json", "sample.wav"):
        if os.path.exists(f"{folder}/{f}"):
            os.remove(f"{folder}/{f}")
    if os.path.isdir(folder):
        os.rmdir(folder)


def tuned_eq(p):
    """The EQ with warmth and clarity added. The first six bands are BANDS, a seventh is a narrow cut."""
    eq, s = json.loads(json.dumps(p["eq"])), p.get("sliders") or {}
    for i, b in enumerate(eq["bands"][:len(BANDS)]):
        b["gain"] = round(max(-15, min(15, b["gain"] + sum(s.get(k, 0) * share[i] for k, share in SHARE.items()))), 2)
    return eq


def on_voice(c, p):
    """The user's vocal settings c with a tuning p laid over them."""
    s = p.get("sliders") or {}
    out = {**c, "trim": p["trim"], "gate": p["gate"], "eq": tuned_eq(p), "compressor": {**p["compressor"], "makeup": p["compressor"]["makeup"] + s.get("level", 0)},
           "reverb": {**c["reverb"], "level": c["reverb"]["level"] + s.get("reverb", 0)}}
    if p.get("dji"):                        # the matching it was made with, so a later matching does not change this singer
        out["dji"] = p["dji"]
    return out


def on_guitar(c, kind, p):
    return {**c, kind: {**c[kind], "eq": tuned_eq(p), "level": c[kind]["level"] + p["gain"] + (p.get("sliders") or {}).get("level", 0)}}


def voice(c, m, slot):
    p = read("voice", m["presets"].get(slot)) if m["presets"].get(slot) else None
    return on_voice(c, p) if p else c


def guitars(c, m):
    for kind in ("acoustic", "marshall"):
        p = read(kind, m["presets"].get(kind)) if m["presets"].get(kind) else None
        c = on_guitar(c, kind, p) if p else c
    return c
