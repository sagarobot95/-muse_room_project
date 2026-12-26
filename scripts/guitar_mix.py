"""Guitar mixer. Tone, drive and effects are made on the Quad Cortex, the Hologram pedal and the amp; this only mixes.

AT2020 on the Marshall (X8 in4) -> low cut and mud cut -.
Acoustic from the QC (X8 in5/in6) -> low cut and mud cut -> level, pan, on/off -> vocal pocket -> muse_guitar_bus
Drums from the EP-133 (USB stereo) -> EQ -> level, pan, on/off -> muse_guitar_bus, without the pocket
The vocal pocket dips a narrow band by about 2 dB while the voice is singing.

Settings: /work/config/guitar.json, applied live. --check exits 0 only when every connection is in place.
"""
import sys

import carla_host as ch
import mics
import tunes

CONFIG = "/work/config/guitar.json"
BUS = "muse_guitar_bus"
GUITARS = ("marshall", "acoustic")
PLUGINS = [
    ("muse_gtr_marshall", ch.LSP + "para_equalizer_x8_stereo"),
    ("muse_gtr_acoustic", ch.LSP + "para_equalizer_x8_stereo"),
    ("muse_gtr_mixer", ch.LSP + "mixer_x4_stereo"),
    ("muse_gtr_pocket", ch.LSP + "sc_mb_compressor_stereo"),
    ("muse_gtr_drumeq", ch.LSP + "para_equalizer_x8_stereo"),
    ("muse_gtr_drums", ch.LSP + "mixer_x4_stereo"),
]


NO_DRUMS = {"on": False, "inputs": ["epL", "epR"], "level": -10, "pan": 0}      # for presets made before the drums were added


def load(config=CONFIG):
    """The user's settings, with the tunings of other guitars laid over them if any are chosen."""
    return tunes.guitars(ch.load(config), mics.read())


def parameters(c):
    out = {"muse_gtr_" + g: ch.eq_parameters(c[g]["eq"]) for g in GUITARS}
    mixer = {"enabled": 1, "dry": 0, "wet": 1, "g_out": 1}
    for i, g in enumerate(GUITARS, 1):
        s = c[g]
        if len(s["inputs"]) not in (1, 2):
            raise ValueError(f"{g}: give one input (mono) or two (left, right)")
        mixer.update({f"cm_{i}": not s["on"], f"cg_{i}": ch.lin(s["level"]), f"cb_{i}": s["pan"],
                      f"cp_{i}l": -100, f"cp_{i}r": 100})
    p = c["vocal_pocket"]
    # Band 1 lies between the two split frequencies. Its level detector listens to the voice, not the guitars.
    # The ratio is chosen so the dip reaches "depth" when the voice is 20 dB above the threshold.
    pocket = {"enabled": p["on"], "mode": 1, "cbe_1": 1, "cbe_2": 1, "sf_1": p["from"], "sf_2": p["to"],
              "ce_0": 0, "ce_2": 0, "ce_1": 1, "sce_1": 1, "scm_1": 1, "scr_1": 15, "cm_1": 0,
              "sclc_1": 1, "sclf_1": 100, "schc_1": 1, "schf_1": 8000,
              "al_1": ch.lin(p["threshold"]), "at_1": p["attack"], "rt_1": p["release"],
              "cr_1": 20 / (20 - p["depth"]), "kn_1": ch.lin(-6), "mk_1": 1}
    d = c.get("drums", NO_DRUMS)
    if len(d["inputs"]) not in (1, 2):
        raise ValueError("drums: give one input (mono) or two (left, right)")
    drums = {"enabled": 1, "dry": 0, "wet": 1, "g_out": 1, "cm_1": not d["on"], "cg_1": ch.lin(d["level"]),
             "cb_1": d["pan"], "cp_1l": -100, "cp_1r": 100}
    return {**out, "muse_gtr_mixer": mixer, "muse_gtr_pocket": pocket, "muse_gtr_drums": drums,
            "muse_gtr_drumeq": ch.eq_parameters(d.get("eq", {"on": False, "highpass": 40, "bands": []}))}


def wanted_links(objs, c):
    rows = []
    for i, g in enumerate(GUITARS):
        jacks = c[g]["inputs"]
        for s in (0, 1):
            rows.append((f"X8 to {g}", ch.input_port(objs, jacks[s % len(jacks)]), ch.port(objs, "muse_gtr_" + g, "in", s)))
            # Mixer inputs: 0-1 main (unused), then a left/right pair per channel.
            rows.append((f"{g} to mixer", ch.port(objs, "muse_gtr_" + g, "out", s),
                         ch.port(objs, "muse_gtr_mixer", "in", 2 + 2 * i + s)))
    for s in (0, 1):
        rows.append(("drum EQ to drums", ch.port(objs, "muse_gtr_drumeq", "out", s), ch.port(objs, "muse_gtr_drums", "in", 2 + s)))
        rows.append(("drums to bus", ch.port(objs, "muse_gtr_drums", "out", s), ch.port(objs, BUS, "in", s)))
        rows.append(("mixer to pocket", ch.port(objs, "muse_gtr_mixer", "out", s), ch.port(objs, "muse_gtr_pocket", "in", s)))
        rows.append(("pocket to bus", ch.port(objs, "muse_gtr_pocket", "out", s), ch.port(objs, BUS, "in", s)))
    return rows


def optional(objs, c):
    """The voices that drive the pocket, and the EP-133. The guitars also work while these are missing."""
    jacks = c.get("drums", NO_DRUMS)["inputs"]
    return ([("voice to pocket", ch.port(objs, n, "out", 0), ch.port(objs, "muse_gtr_pocket", "in", 2 + s)) for n in ("muse_vox_eq", "muse_vox2_eq") for s in (0, 1)] +
            [("EP-133 to drums", ch.input_port(objs, jacks[s % len(jacks)]), ch.port(objs, "muse_gtr_drumeq", "in", s)) for s in (0, 1)])


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(ch.check("guitar", CONFIG, wanted_links, load))
    ch.run("guitar", BUS, PLUGINS, CONFIG, parameters, wanted_links, optional, load=load, also=[mics.PATH])
