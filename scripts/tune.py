"""Tune mode: listens to a singer or a guitar and works out the settings for them. The arithmetic is fixed: the same recording gives the same settings.

tune.py listen <voice mic | acoustic | marshall> <work folder>   record sample.wav: 5 s silence, 20 s normal, 10 s the loudest part
tune.py work <kind> <mic> <work folder>                          sample.wav -> draft.json, before.wav and after.wav
tune.py render <kind> <mic> <work folder>                        after.wav again, after draft.json was changed

A singer: their own voice, with the user's reverb and loudness. It starts from the user's own settings. Then
  level       brings them to the loudness the user has at the same place of the chain, so the compressor works on them in the same way
  gate        lies between the noise of the room and their quiet singing
  low cut     follows how low they sing
  tone        goes part of the way towards the broad brightness of the user's finished voice, only where they are clearly away from it. What makes
              a voice that voice, its smaller ups and downs, is left alone
  narrow cut  one, for sharp "s" sounds or a boxy resonance, only when there is one
  compressor  a little firmer when their loud parts stick out more
A guitar: only a gentle EQ, at most 3 dB away from the user's, and the level.
"""
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
import time

import numpy as np

import carla_host as ch
import guitar_mix
import mic_match
import mics
import pw
import tunes
import vocal_chain
from measure import RATE, eq_curve
from mic_match import BANDS, Unusable, voice

PHASES = [("silence", 5), ("normal", 20), ("loud", 10)]
LENGTH = sum(s for _, s in PHASES)
EDGE = 0.7                                  # seconds left out where a phase begins, for the singer's reaction
TAKES = "/work/recordings"
CENTRE = (BANDS > 200) & (BANDS < 5000)
START = {"level": -28.0, "out": None, "tone": None, "from": ""}         # without a take of the user: only the usual level is known


def save_json(path, what):
    with open(path + ".tmp", "w") as f:
        json.dump(what, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def load_json(path):
    with open(path) as f:
        return json.load(f)


def part(x, name):
    at = 0
    for n, s in PHASES:
        if n == name:
            return x[int((at + EDGE) * RATE):(at + s) * RATE]
        at += s


# ---- Listening ----
def sources(objs, what, guitar):
    """Ports to record: a microphone, or the inputs of a guitar."""
    jacks = guitar[what]["inputs"] if what in ("acoustic", "marshall") else ["in3" if what == "sm7db" else what]
    if mics.wireless(what) and not pw.dji_node(objs):
        raise Unusable("The DJI receiver is not connected.")
    if not mics.wireless(what) and len(pw.ports(objs, pw.x8_node(objs), "out")) != 8:
        raise Unusable("The X8 is not connected.")
    out = [ch.input_port(objs, j) for j in jacks]
    if None in out:
        raise Unusable("The microphone is not connected.")
    return out


def listen(what, work):
    from recorder import write_wav
    guitar = load_json("/work/config/guitar.json")
    ports = sources(pw.dump(), what, guitar)
    n = len(ports)
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "jack", "-channels", str(n), "-i", "muse_tune", "-f", "f32le", "-"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    try:
        for _ in range(100):
            into = pw.ports(pw.dump(), "muse_tune", "in")
            if len(into) == n:
                break
            time.sleep(.05)
        else:
            raise Unusable("The sound system did not answer.")
        for a, b in zip(ports, into):
            subprocess.run(["pw-link", str(a), str(b)], check=True, timeout=5)
        want, data, begun = LENGTH * RATE * n * 4, bytearray(), False
        skip = RATE // 5 * n * 4                                    # the first moment after connecting
        end = time.monotonic() + LENGTH + 10
        while len(data) < want:
            chunk = p.stdout.read(4096 * n)
            if not chunk or time.monotonic() > end:
                raise Unusable("The microphone was disconnected.")
            if skip > 0:
                skip -= len(chunk)
                continue
            if not begun:                                           # the page counts the phases from here
                begun = True
                open(f"{work}/listening", "w").close()
            data += chunk
    finally:
        p.kill()
        p.wait()
    x = np.frombuffer(bytes(data[:want]), "<f4").reshape(-1, n)
    write_wav(f"{work}/sample.wav", len(x), n, 32, [x])


# ---- The user's own sound, as the example for loudness and broad brightness ----
def through(plugin, parameters, x, work, name, plugins=vocal_chain.PLUGINS):
    from recorder import write_wav
    from remix import through as run
    x = x.reshape(len(x), -1)
    write_wav(f"{work}/{name}_in.wav", len(x), x.shape[1], 32, [x])
    run(plugins, plugin, parameters, f"{work}/{name}_in.wav", f"{work}/{name}_out.wav")
    return pw.read_wav(f"{work}/{name}_out.wav", 1 if plugin in ("muse_vox_match", "muse_vox_gate", "muse_vox_eq", "muse_vox_comp") else 2)[:len(x)]


def sung(x, c, work, name="sung"):
    """A voice through match (when c has one), gate, EQ and compressor."""
    p = vocal_chain.parameters(c)
    for plugin in ("muse_vox_gate", "muse_vox_eq", "muse_vox_comp"):
        x = through(plugin, p, x, work, name + plugin[-4:])
    return x[:, 0]


def broad(tone):
    """A tone without its small ups and downs: an octave on both sides."""
    at = np.log2(BANDS)
    w = np.exp(-.5 * ((at[:, None] - at[None]) / 1.0) ** 2)
    return (w * tone).sum(1) / w.sum(1)


def flat_curve(eq):
    """What an EQ does without its low cut."""
    return np.array([eq_curve({**eq, "highpass": 15}, b) for b in BANDS]) if eq["on"] else np.zeros(len(BANDS))


def gained(tone, curve):
    """How much louder a sound gets."""
    w = 10 ** (tone / 10) * BANDS
    return 10 * np.log10((w * 10 ** (curve / 10)).sum() / w.sum())


def own_takes(kind, seconds):
    """(name, sound) of the user's finished takes with this voice or guitar and none of the saved tunings, newest first."""
    for name in sorted(os.listdir(TAKES), reverse=True):
        file = f"{TAKES}/{name}/dry_{'vocal' if kind == 'voice' else kind}.wav"
        if not os.path.exists(file):
            continue
        m = mics.read(f"{TAKES}/{name}/settings_mics.json")
        if m["presets"].get(kind) or kind == "voice" and m["voice"] != "sm7db" or kind != "voice" and not load_json(f"{TAKES}/{name}/settings_guitar.json")[kind]["on"]:
            continue
        x = pw.read_wav(file, 1 if kind != "acoustic" else 2)[:200 * RATE].mean(1)
        loud, _, active = voice(x)
        if active >= seconds and loud > -60:
            yield name, x


def example(kind, c, work):
    """Loudness and tone of the user's own sound: {"level", "out", "tone", "from"}. Measured once and kept, until the user's settings change."""
    file = f"{tunes.FOLDER}/own_{kind}.json"
    used = {k: c[k] for k in ("trim", "gate", "eq", "compressor")} if kind == "voice" else c[kind]["eq"]
    stamp = hashlib.sha256(json.dumps(used, sort_keys=True).encode()).hexdigest()
    try:
        known = load_json(file)
        if known["stamp"] == stamp:
            return known
    except (OSError, ValueError, KeyError):
        pass
    for name, x in own_takes(kind, 15 if kind == "voice" else 10):
        loud, tone, _ = voice(x)
        curve = flat_curve(used["eq"] if kind == "voice" else used)
        out = {"stamp": stamp, "from": name, "tone": (tone + curve).tolist()}
        if kind == "voice":
            out |= {"level": loud + c["trim"] + gained(tone, curve), "out": voice(sung(x, c, work, "own"))[0]}
        else:
            out |= {"level": loud + gained(tone, curve), "out": None}
        os.makedirs(tunes.FOLDER, exist_ok=True)
        save_json(file, out)
        return out
    return START


# ---- Working it out ----
def frames(x):
    n = len(x) // mic_match.STEP
    return 10 * np.log10(np.maximum((x[:n * mic_match.STEP].reshape(n, -1).astype("f8") ** 2).mean(1), 1e-12))


def lowest_note(x):
    """How low the singer goes, in Hz: the lowest tenth of their notes. None when no notes are heard."""
    size, hop, found = 4096, RATE // 20, []
    level = frames(x)
    loud = np.percentile(level, 95) - 15
    win = np.hanning(size)
    for s in range(0, len(x) - size, hop):
        if level[min(len(level) - 1, s // mic_match.STEP)] < loud:
            continue
        f = np.abs(np.fft.rfft(x[s:s + size] * win, 2 * size)) ** 2
        f[int(2000 * 2 * size / RATE):] = 0
        r = np.fft.irfft(f)[:size]
        a, b = RATE // 700, RATE // 65
        k = a + int(np.argmax(r[a:b]))
        if r[k] > .5 * r[0]:
            found.append(RATE / k)
    return float(np.percentile(found, 10)) if len(found) >= 20 else None


def towards(d, still=2.0, share=0.6, voice_like=8.0):
    """The part of a deviation that is corrected: nothing up to `still` dB, a share of what a voice can explain, all of what only a microphone or a room can."""
    a = np.abs(d)
    return np.sign(d) * (np.clip(a - still, 0, voice_like - still) * share + np.maximum(a - voice_like, 0))


def highs(x):
    """How far the sharpest "s" sounds are above the singing in dB, and where they are."""
    size, win, f, out = 1024, np.hanning(1024), np.fft.rfftfreq(1024, 1 / RATE), []
    n = (len(x) - size) // 512
    s = np.stack([np.abs(np.fft.rfft(x[i * 512:i * 512 + size] * win)) ** 2 for i in range(n)])
    top, body = s[:, (f > 4500) & (f < 11000)].sum(1), s[:, (f > 150) & (f < 3500)].sum(1)
    sharp = np.argsort(top)[-max(1, n // 25):]
    spectrum = s[sharp].mean(0) * ((f > 4500) & (f < 11000))
    return 10 * np.log10(top[sharp].mean() / max(np.sort(body)[-max(1, n // 4):].mean(), 1e-20)), float(f[int(np.argmax(np.convolve(spectrum, np.ones(9), "same")))])


def new_eq(want, highpass, most):
    eq, curve = mic_match.fit(want, [(f, t, q) for f, t, q in tunes.BANDS], most, highpass)
    for b, name in zip(eq["bands"], ("warmth", "boxiness", "body", "nose", "presence", "air")):
        b["name"] = name
    return eq, curve


def checks(x, parts):
    """Refuses what cannot be used. Returns warnings."""
    if voice(parts["normal"])[0] < -75:
        raise Unusable("Nothing was heard. Is the microphone on, and not muted?")
    if voice(parts["normal"])[2] < 7:
        raise Unusable("That was too short. Sing or play for most of the 20 seconds.")
    if np.abs(x).max() > 0.995:
        return ["The input was too loud and may have cut off. Turn its gain down and tune again."]
    return []


def tune_voice(x, mic, work):
    m = mics.read()
    c = {**ch.load("/work/config/vocal.json"), "mics": m}
    notes = checks(x, {n: part(x, n) for n, _ in PHASES})
    out = {"mic": "dji" if mics.wireless(mic) else "sm7db"}
    if mics.wireless(mic):
        out["dji"] = {k: m["dji"][k] for k in ("level", "eq", "matched")}
        x = through("muse_vox_match", vocal_chain.parameters(c), x, work, "match")[:, 0]
    own = example("voice", c, work)
    quiet, normal, loud = (part(x, n) for n, _ in PHASES)
    level, tone, _ = voice(normal)
    style = flat_curve(c["eq"])

    note = lowest_note(normal)
    low = float(np.clip(note * .72, 70, 160)) if note else c["eq"]["highpass"]
    want = style.copy()
    if own["tone"]:
        d = broad(np.array(own["tone"])) - broad(tone + style)
        d -= d[CENTRE].mean()
        change = towards(d)
        change[BANDS < 400] = np.minimum(change[BANDS < 400], 1)        # a higher voice has less down there. That is theirs, not a fault
        want = np.clip(style + change, -10, 10)
        if np.abs(change).max() >= 1.5:
            i = int(np.argmax(np.abs(change)))
            word = "low end" if BANDS[i] < 300 else "middle" if BANDS[i] < 1500 else "clarity" if BANDS[i] < 6000 else "air"
            notes.append(f"{'More' if d[i] > 0 else 'Less'} {word}: {abs(change[i]):.0f} dB.")
        else:
            notes.append("The tone fits as it is.")
    else:
        notes.append("There is no take with your own voice to compare with, so the tone is the one of your settings.")
    eq, curve = new_eq(want, round(low), 10)

    # One narrow cut: for "s" sounds that stick out after the EQ, otherwise for a boxy resonance.
    sharp, where = highs(normal)
    sharp += float(np.interp(np.log2(where), np.log2(BANDS), curve) - np.interp(np.log2(700), np.log2(BANDS), curve))
    bumps = (tone + curve - broad(tone + curve)) * ((BANDS > 180) & (BANDS < 900))
    if sharp > -4:
        cut = float(np.clip((sharp + 4) * .6, 1, 6))
        eq["bands"].append({"name": "sharp s", "type": "bell", "freq": round(where), "gain": round(-cut, 1), "q": 1.6})
        notes.append(f'Sharp "s" sounds at {where / 1000:.1f} kHz: {cut:.0f} dB less there.')
    elif bumps.max() > 10:                  # a smaller one is a vowel, part of the voice
        cut, where = float(np.clip((bumps.max() - 8) * .5, 1, 3)), BANDS[int(np.argmax(bumps))]
        eq["bands"].append({"name": "resonance", "type": "bell", "freq": round(where), "gain": round(-cut, 1), "q": 2.5})
        notes.append(f"A resonance at {where:.0f} Hz: {cut:.0f} dB less there.")
    curve = flat_curve(eq)

    trim = float(np.clip(own["level"] - level - gained(tone, curve), -45, 45))
    if trim > 30:
        notes.append("The microphone is very quiet. Turn its gain up and tune again for less noise.")
    noise = float(np.percentile(frames(quiet), 95)) + trim
    soft = frames(normal) + trim
    soft = float(np.percentile(soft[soft > np.percentile(soft, 95) - 18], 10))
    gate = dict(c["gate"])
    if noise + 6 < soft - 8:
        gate["threshold"] = round(float(np.clip(gate["threshold"], noise + 6, soft - 8)), 1)
    else:                                   # noise and quiet singing are close: better some noise than cut off words
        gate.update(threshold=round(soft - 8, 1), reduction=max(gate["reduction"], -5))
        notes.append("The room is loud compared with quiet singing, so the gate is gentle. Come closer to the microphone or make it quieter.")
    louder = max(0, voice(loud)[0] - level) if voice(loud)[2] > 1 else 0
    comp = dict(c["compressor"])
    comp["ratio"] = round(float(np.clip(comp["ratio"] + max(0, louder - 5) * .2, comp["ratio"], 4)), 2)
    if comp["ratio"] > c["compressor"]["ratio"]:
        notes.append(f"The loud part is {louder:.0f} dB louder, so the compressor holds it a little firmer.")
    out |= {"trim": round(trim, 1), "gate": gate, "eq": eq, "compressor": comp}

    if own["out"] is not None:              # what comes out is as loud as the user
        made = voice(sung(normal, tunes.on_voice(c, out) | {"dji": None}, work))[0]
        comp["makeup"] = round(float(np.clip(comp["makeup"] + own["out"] - made, -12, 18)), 1)
        notes.append("As loud as you.")
    return out, notes


def tune_guitar(x, kind, work):
    c = guitar_mix.ch.load("/work/config/guitar.json")
    notes = checks(x, {n: part(x, n).mean(1) for n, _ in PHASES})
    own, normal = example(kind, c, work), part(x, "normal").mean(1)
    level, tone, _ = voice(normal)
    style = flat_curve(c[kind]["eq"])
    want = style
    if own["tone"]:
        d = broad(np.array(own["tone"])) - broad(tone + style)
        d -= d[CENTRE].mean()
        want = style + np.clip(towards(d, share=.5), -3, 3)
        i = int(np.argmax(np.abs(towards(d))))
        notes.append("The tone fits as it is." if np.abs(want - style).max() < 1 else
                     f"{'More' if d[i] > 0 else 'Less'} {'low end' if BANDS[i] < 300 else 'middle' if BANDS[i] < 2000 else 'brightness'}: up to {np.abs(want - style).max():.0f} dB.")
    eq, _ = new_eq(want, c[kind]["eq"]["highpass"], 8)
    gain = 0.0
    if own["tone"]:
        gain = round(float(np.clip(own["level"] - level - gained(tone, flat_curve(eq)), -24, 24)), 1)
        notes.append(f"As loud as your own guitar: {gain:+.0f} dB.")
    else:
        notes.append("There is no take with your own guitar to compare with, so tone and level are the ones of your settings.")
    noise = float(np.percentile(frames(part(x, "silence").mean(1)), 95))
    if level - noise < 30:
        notes.append(f"Hum or noise is only {level - noise:.0f} dB below the playing. Check the cable and the pickup.")
    return {"eq": eq, "gain": gain}, notes


# ---- Hearing it ----
PLATE = 1.53                                # brings plate() to the loudness of the live reverb, measured on a take


def plate(x, r):
    """Like the live reverb, for comparing before and after only: its plugin does not run on files. Decay, delay and brightness follow the settings."""
    n, size = int(r["decay_s"] * RATE * 1.2), 1 << int(np.ceil(np.log2(len(x) + r["decay_s"] * RATE * 1.3 + RATE)))
    noise = np.random.default_rng(1).normal(0, 1, (n, 2)) * 10 ** (-3 * np.arange(n) / RATE / r["decay_s"])[:, None]
    f = np.maximum(np.fft.rfftfreq(size, 1 / RATE), 1)
    cut = 1 / np.sqrt((1 + (200 / f) ** 4) * (1 + (f / r["damping"]) ** 2))
    late = np.exp(-2j * np.pi * f * r["predelay"] / 1000)
    norm = PLATE / np.sqrt((noise ** 2).sum(0))
    y = np.fft.irfft(np.fft.rfft(x[:, :1], size, axis=0) * np.fft.rfft(noise * norm, size, axis=0) * (cut * late)[:, None], size, axis=0)
    return y[:len(x)].astype("f4")

def render(kind, preset, x, work, name):
    """The normal and the loud part as they will sound, with the reverb. preset None: the user's own settings."""
    from recorder import write_wav
    x = x[PHASES[0][1] * RATE:]
    if kind != "voice":
        c = ch.load("/work/config/guitar.json")
        c = tunes.on_guitar(c, kind, preset) if preset else c
        y = through("muse_gtr_" + kind, guitar_mix.parameters(c), np.repeat(x, 3 - x.shape[1], 1), work, name, guitar_mix.PLUGINS) * 10 ** (c[kind]["level"] / 20)
    else:
        c = {**ch.load("/work/config/vocal.json"), "mics": mics.read()}
        c = tunes.on_voice(c, preset) if preset else c
        p = vocal_chain.parameters(c)
        dry = np.repeat(sung(x[:, 0], c, work, name)[:, None], 2, 1)
        wet = plate(dry, c["reverb"])
        y = dry + through("muse_vox_duck", p, np.concatenate([wet, dry], 1), work, name + "d")
    peak = np.abs(y).max()
    write_wav(f"{work}/{name}.wav.tmp", len(y), 2, 24, [y * min(1, 0.89 / max(peak, 1e-9))])
    os.replace(f"{work}/{name}.wav.tmp", f"{work}/{name}.wav")


def sample(kind, mic, work, raw=False):
    x = pw.read_wav(f"{work}/sample.wav", 2 if kind != "voice" and os.path.getsize(f"{work}/sample.wav") > LENGTH * RATE * 6 else 1)
    if kind == "voice" and mics.wireless(mic) and not raw:
        d = load_json(f"{work}/draft.json").get("dji") or mics.read()["dji"]
        x = through("muse_vox_match", vocal_chain.parameters({**ch.load("/work/config/vocal.json"), "dji": d}), x, work, "match_r")
    return x


def work_out(kind, mic, work):
    x = sample(kind, mic, work, raw=True)
    p, notes = tune_voice(x[:, 0], mic, work) if kind == "voice" else tune_guitar(x, kind, work)
    old = load_json(f"{work}/keep.json") if os.path.exists(f"{work}/keep.json") else {}
    save_json(f"{work}/draft.json", {**p, "notes": notes, "sliders": old.get("sliders") or {k: 0 for k in tunes.SLIDERS if kind == "voice" or k != "reverb"}})
    x = sample(kind, mic, work)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda a: render(kind, a[1], x, work, a[0]), (("before", None), ("after", load_json(f"{work}/draft.json")))))


if __name__ == "__main__":
    what, folder = sys.argv[1], sys.argv[-1]
    try:
        if what == "listen":
            listen(sys.argv[2], folder)
        elif what == "work":
            work_out(sys.argv[2], sys.argv[3], folder)
        else:
            render(sys.argv[2], load_json(f"{folder}/draft.json"), sample(sys.argv[2], sys.argv[3], folder), folder, "after")
    except Unusable as e:
        save_json(f"{folder}/error.json", str(e))
        sys.exit(3)
