"""Voice chain, hosted by Carla's engine without a window. vocal_chain.py 2 is the same chain once more, for a second voice.

SM7dB (X8 input 3), or a DJI microphone -> matching EQ -> gate -> EQ -> compressor -> muse_vocal_bus (stereo)
                                    |-> plate reverb -> ducker (keyed by the vocal) -> bus
                                    '-> filtered delay -> bus

Settings: /work/config/vocal.json, re-read whenever it changes. A broken file is reported and the last good
settings stay active. The bus plays in the laptop headphone jack only while headphones are plugged in there. It is
disconnected as soon as they are pulled out, because the laptop speakers would feed back into the microphones.
Which microphone it is: /work/config/mics.json, see mics.py. The second voice has the same settings, and its own bus muse_vocal2_bus.
--check exits 0 only when every connection of the chain is in place.
"""
import sys

import carla_host as ch
import mics
import pw
import tunes
from carla_host import LSP, lin

CONFIG = "/work/config/vocal.json"
BUSES = {"voice": "muse_vocal_bus", "voice2": "muse_vocal2_bus"}
PLUGINS = [
    ("muse_vox_match", LSP + "para_equalizer_x8_mono"),            # only for DJI microphones
    ("muse_vox_gate", LSP + "gate_mono"),
    ("muse_vox_eq", LSP + "para_equalizer_x8_mono"),
    ("muse_vox_comp", LSP + "compressor_mono"),
    ("muse_vox_plate", "urn:dragonfly:plate"),
    ("muse_vox_duck", LSP + "sc_compressor_stereo"),
    ("muse_vox_delay", LSP + "slap_delay_mono"),
]


def named(voice):
    """Plugin names of a voice: named("voice2")("eq") is muse_vox2_eq."""
    return lambda n: ("muse_vox2_" if voice == "voice2" else "muse_vox_") + n


def load(config=CONFIG, voice="voice"):
    """The user's settings, with the tuning of the singer laid over them if one is chosen."""
    m = mics.read()
    c = tunes.voice(ch.load(config), m, voice)
    if m["talk"]:                           # only what is loaded: the user's file and the tunings stay as they are
        c = {**c, "reverb": {**c["reverb"], "on": False}}
    # A muted voice only leaves the headphones: its bus goes on, so that a take has it, and a remix can bring it back.
    return {**c, "mics": m, **({"headphones": "off"} if m["muted"][voice] else {})}


def parameters(c, voice="voice"):
    """Turn the settings into plugin parameters: {plugin: {symbol: value}}, with the plugin names of the first voice."""
    g, e, k, r, d, t = (c[n] for n in ("gate", "eq", "compressor", "reverb", "reverb_duck", "delay"))
    m = c.get("mics") or mics.START
    dji = c.get("dji") or m["dji"]
    match = {**ch.eq_parameters(dji["eq"]), "g_out": lin(dji["level"])}
    # LSP's zone reaches from the threshold down; hysteresis closes the gate lower than it opens.
    gate = {"enabled": g["on"], "gt": lin(g["threshold"]), "gz": lin(-3), "at": g["attack"], "rt": g["release"],
            "gr": lin(g["reduction"]), "gh": 1, "g_in": lin(c["trim"]), "ht": lin(-g["hysteresis"]), "hz": lin(-3), "scm": 1, "scr": 3}
    eq = ch.eq_parameters(e)
    # The 15 ms level window is longer than a cycle of any sung note. At 5 ms the gain wobbled within each cycle.
    comp = {"enabled": k["on"], "cm": 0, "al": lin(k["threshold"]), "cr": k["ratio"], "at": k["attack"],
            "rt": k["release"], "kn": lin(-6), "mk": lin(k["makeup"] + (m["voice2_level"] if voice == "voice2" else 0)), "scm": 1, "scr": 15}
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
    return dict(zip([n for n, _ in PLUGINS], (match, gate, eq, comp, plate, duck, delay)))


def wanted_links(objs, c, voice="voice"):
    """(description, source port, target port) for the chain. A port is None while it does not exist yet."""
    own, bus, mic = named(voice), BUSES[voice], (c.get("mics") or mics.START)[voice]
    rows = []
    if mics.wireless(mic):
        rows = [("DJI to match", ch.input_port(objs, mic), ch.port(objs, own("match"), "in", 0)),
                ("match to gate", ch.port(objs, own("match"), "out", 0), ch.port(objs, own("gate"), "in", 0))]
    elif mic != "off":
        rows = [("X8 to gate", ch.input_port(objs, c["input"]), ch.port(objs, own("gate"), "in", 0))]
    routes = [("gate", 0, "eq", 0), ("eq", 0, "comp", 0), ("comp", 0, "plate", 0), ("comp", 0, "plate", 1),
              ("comp", 0, "delay", 0), ("plate", 0, "duck", 0), ("plate", 1, "duck", 1),
              ("comp", 0, "duck", 2), ("comp", 0, "duck", 3)]
    routes += [("comp", 0, bus, s) for s in (0, 1)]
    routes += [(n, s, bus, s) for n in ("duck", "delay") for s in (0, 1)]
    for a, i, b, j in routes:
        rows.append((f"{a} to {b}", ch.port(objs, own(a), "out", i), ch.port(objs, b if b == bus else own(b), "in", j)))
    return rows


if __name__ == "__main__":
    voice = "voice2" if "2" in sys.argv else "voice"
    name, own = {"voice": "vocal", "voice2": "vocal2"}[voice], lambda n: named(voice)(n.removeprefix("muse_vox_"))
    links, own_load = lambda objs, c: wanted_links(objs, c, voice), lambda config: load(config, voice)
    if "--check" in sys.argv:
        sys.exit(ch.check(name, CONFIG, links, own_load))
    ch.run(name, BUSES[voice], [(own(n), uri) for n, uri in PLUGINS], CONFIG,
           lambda c: {own(n): p for n, p in parameters(c, voice).items()}, links, load=own_load, also=[mics.PATH])
