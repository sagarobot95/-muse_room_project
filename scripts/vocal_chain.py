"""SM7dB vocal chain, hosted by Carla's engine without a window.

X8 input 3 -> gate -> EQ -> compressor -> muse_vocal_bus (stereo)
                                    |-> plate reverb -> ducker (keyed by the vocal) -> bus
                                    '-> filtered delay -> bus

Settings: /work/config/vocal.json, re-read whenever it changes. A broken file is reported and the last good
settings stay active. The bus plays in the laptop headphone jack only while headphones are plugged in there. It is
disconnected as soon as they are pulled out, because the laptop speakers would feed back into the microphones.
--check exits 0 only when every connection of the chain is in place.
"""
import sys

import carla_host as ch
import pw
from carla_host import LSP, lin

CONFIG = "/work/config/vocal.json"
BUS = "muse_vocal_bus"
PLUGINS = [
    ("muse_vox_gate", LSP + "gate_mono"),
    ("muse_vox_eq", LSP + "para_equalizer_x8_mono"),
    ("muse_vox_comp", LSP + "compressor_mono"),
    ("muse_vox_plate", "urn:dragonfly:plate"),
    ("muse_vox_duck", LSP + "sc_compressor_stereo"),
    ("muse_vox_delay", LSP + "slap_delay_mono"),
]


def parameters(c):
    """Turn the settings file into plugin parameters: {plugin: {symbol: value}}."""
    g, e, k, r, d, t = (c[n] for n in ("gate", "eq", "compressor", "reverb", "reverb_duck", "delay"))
    # LSP's zone reaches from the threshold down; hysteresis closes the gate lower than it opens.
    gate = {"enabled": g["on"], "gt": lin(g["threshold"]), "gz": lin(-3), "at": g["attack"], "rt": g["release"],
            "gr": lin(g["reduction"]), "gh": 1, "g_in": lin(c["trim"]), "ht": lin(-g["hysteresis"]), "hz": lin(-3), "scm": 1, "scr": 3}
    eq = ch.eq_parameters(e)
    # The 15 ms level window is longer than a cycle of any sung note. At 5 ms the gain wobbled within each cycle.
    comp = {"enabled": k["on"], "cm": 0, "al": lin(k["threshold"]), "cr": k["ratio"], "at": k["attack"],
            "rt": k["release"], "kn": lin(-6), "mk": lin(k["makeup"]), "scm": 1, "scr": 15}
    plate = {"dry_level": 0, "early_level": 100, "predelay": r["predelay"], "decay": r["decay_s"],
             "early_damp": r["damping"], "low_cut": 200, "high_cut": 16000, "width": 100}
    duck = {"enabled": 1, "sct": 2, "scs": 0, "scm": 1, "al": lin(d["threshold"]), "at": d["attack"],
            "rt": d["release"], "cr": d["ratio"] if d["on"] else 1, "mk": 1,
            "g_out": lin(r["level"]) if r["on"] else 0}
    if t["mode"] == "tempo":
        step = 45000 / t["bpm"]          # dotted eighth note
        taps = [(step, -60, 0), (2 * step, 60, -6)]
    elif t["mode"] == "slapback":
        taps = [(t["slapback_ms"], 0, 0)]
    else:
        raise ValueError('delay mode must be "tempo" or "slapback"')
    delay = {"enabled": 1, "dm": 1, "wet": 1, "g_out": lin(t["level"]) if t["on"] else 0}
    for i in range(2):
        if i < len(taps) and taps[i][0] <= 1000:
            ms, pan, gain = taps[i]
            delay.update({f"dm{i}": 1, f"dt{i}": ms, f"p{i}": pan, f"dg{i}": lin(gain), f"lfc{i}": 1,
                          f"flc{i}": t["lowcut"], f"hfc{i}": 1, f"fhc{i}": t["highcut"]})
        else:
            delay[f"dm{i}"] = 0
    if c["input"] not in pw.X8_CHANNEL:
        raise ValueError(f"unknown input {c['input']!r}")
    return dict(zip([n for n, _ in PLUGINS], (gate, eq, comp, plate, duck, delay)))


def wanted_links(objs, c):
    """(description, source port, target port) for the chain. A port is None while it does not exist yet."""
    rows = [("X8 to gate", ch.input_port(objs, c["input"]), ch.port(objs, "muse_vox_gate", "in", 0))]
    routes = [("gate", 0, "eq", 0), ("eq", 0, "comp", 0), ("comp", 0, "plate", 0), ("comp", 0, "plate", 1),
              ("comp", 0, "delay", 0), ("plate", 0, "duck", 0), ("plate", 1, "duck", 1),
              ("comp", 0, "duck", 2), ("comp", 0, "duck", 3)]
    routes += [("comp", 0, BUS, s) for s in (0, 1)]
    routes += [(n, s, BUS, s) for n in ("duck", "delay") for s in (0, 1)]
    for a, i, b, j in routes:
        target = b if b == BUS else "muse_vox_" + b
        rows.append((f"{a} to {b}", ch.port(objs, "muse_vox_" + a, "out", i), ch.port(objs, target, "in", j)))
    return rows


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(ch.check("vocal", CONFIG, wanted_links))
    ch.run("vocal", BUS, PLUGINS, CONFIG, parameters, wanted_links)
