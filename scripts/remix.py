"""Remixes a finished take. The take itself is never changed. Run by the control page.

remix.py prepare <take folder> <work folder>    rebuild voice, acoustic, Marshall and drums as separate tracks
remix.py play <work folder> <seconds>           play them in the laptop headphones; settings.json is followed while playing
remix.py save <work folder> <new take folder>   write the result as a new take

The tracks go through the same plugins and settings as in the live mix, so an unchanged remix equals the original mix.
Levels in settings.json are dB relative to the original level.
"""
import concurrent.futures
import json
import os
import subprocess
import sys

import numpy as np

import edit
import guitar_mix
import lift
import pw
import spatial
import vocal_chain
from recorder import RATE, db, wav_header, write_wav

PARTS = ("voice", "acoustic", "marshall", "drums")
BLOCK = 1024
CHUNK = 10 * RATE
CEILING = 10 ** (-1 / 20)


def through(plugins, name, parameters, source, target):
    """Run a file through one plugin of the live chains."""
    uri = dict(plugins)[name].replace(":", "\\\\\\:")
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", source, "-af", f"lv2=p={uri}:c=" +
                    "|".join(f"{k}={float(v):.6f}" for k, v in parameters[name].items()), "-c:a", "pcm_f32le", target], check=True)


def read(path, channels, frames):
    x = pw.read_wav(path, channels)[:frames]
    if len(x) < frames:
        x = np.concatenate([x, np.zeros((frames - len(x), channels), "f4")])
    return x


def track(work, part, x):
    np.asarray(x, "<f4").tofile(f"{work}/{part}.raw")


def voice_now(take, work, frames, then):
    """The voice as today's settings in config/vocal.json make it, with the reverb of the recording. False when nothing differs."""
    with open("/work/config/vocal.json") as f:
        now = vocal_chain.parameters(json.load(f))
    chain = ("muse_vox_gate", "muse_vox_eq", "muse_vox_comp")
    if all(now[p] == then[p] for p in chain):
        return False
    made = []
    for name, parameters in (("then", then), ("now", now)):
        source = f"{take}/dry_vocal.wav"
        for i, plugin in enumerate(chain):
            through(vocal_chain.PLUGINS, plugin, parameters, source, f"{work}/{name}{i}.wav")
            source = f"{work}/{name}{i}.wav"
        made.append(read(source, 1, frames))
    track(work, "voice_now", read(f"{take}/mix_vocal.wav", 2, frames) - made[0] + made[1])
    return True


def prepare(take, work):
    with open(f"{take}/settings_vocal.json") as f:
        voice = vocal_chain.parameters(json.load(f))
    with open(f"{take}/settings_guitar.json") as f:
        c = json.load(f)
    c.setdefault("drums", guitar_mix.NO_DRUMS)
    band = guitar_mix.parameters(c)
    if any(c[p]["pan"] for p in PARTS[1:]):
        raise ValueError("panned instruments cannot be remixed yet")
    frames = (os.path.getsize(f"{take}/mix.wav") - 44) // 6
    here = lambda f: os.path.exists(f"{take}/{f}.wav")
    dry = pw.read_wav(f"{take}/dry_vocal.wav", 1)[:frames, 0] if here("dry_vocal") else None
    found = []
    if here("mix_vocal"):
        track(work, "voice", read(f"{take}/mix_vocal.wav", 2, frames))
        found.append("voice")
    newer = dry is not None and "voice" in found and voice_now(take, work, frames, voice)
    key = None
    if dry is not None and c["vocal_pocket"]["on"]:         # the guitars dip a little while the voice sings
        through(vocal_chain.PLUGINS, "muse_vox_gate", voice, f"{take}/dry_vocal.wav", f"{work}/gate.wav")
        through(vocal_chain.PLUGINS, "muse_vox_eq", voice, f"{work}/gate.wav", f"{work}/key.wav")
        key = read(f"{work}/key.wav", 1, frames)

    def rebuild(part):
        channels = 1 if part == "marshall" else 2
        x = read(f"{take}/dry_{part}.wav", channels, frames)
        write_wav(f"{work}/{part}_in.wav", frames, 2, 32, [np.repeat(x, 3 - channels, 1)])
        eq = "muse_gtr_drumeq" if part == "drums" else "muse_gtr_" + part
        through(guitar_mix.PLUGINS, eq, band, f"{work}/{part}_in.wav", f"{work}/{part}_eq.wav")
        y = read(f"{work}/{part}_eq.wav", 2, frames) * np.float32(10 ** (c[part]["level"] / 20))
        if part != "drums" and key is not None:
            write_wav(f"{work}/{part}_in.wav", frames, 4, 32, [np.concatenate([y, key, key], 1)])
            through(guitar_mix.PLUGINS, "muse_gtr_pocket", band, f"{work}/{part}_in.wav", f"{work}/{part}_eq.wav")
            y = read(f"{work}/{part}_eq.wav", 2, frames)
        track(work, part, y)

    dries = [p for p in PARTS[1:] if here("dry_" + p)]
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(rebuild, dries))
    found += dries
    try:
        ride = lift.curve(lift.pauses(dry.astype("f8")), frames, 1.0) if dry is not None else None
    except ValueError:
        ride = None                     # no singing: nothing to lift around
    if ride is not None:
        np.asarray(ride, "<f4").tofile(f"{work}/ride.raw")
    for f in os.listdir(work):
        if f.endswith(".wav"):
            os.remove(f"{work}/{f}")
    original = {p: {"on": p == "voice" or bool(c[p]["on"]), "db": 0} for p in found}
    info = {"frames": frames, "original": {**original, "lift": 0}, "can_lift": ride is not None, "can_3d": False, "can_voice_now": newer, "same": True}
    with open(f"{work}/info.json", "w") as f:
        json.dump(info, f)
    # The mix may have been changed on the page while recording. Then the take's settings do not describe all of it.
    m, wrong, total = Mixer(work), 0, 0
    raw = np.memmap(f"{take}/mix.wav", "u1", "r", 44)
    scale = None
    for s in range(0, frames, RATE):
        b = np.asarray(raw[s * 6:(s + RATE) * 6]).reshape(-1, 3).astype("i4")
        b = b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16
        b = (np.where(b >= 1 << 23, b - (1 << 24), b) / (2**23 - 1)).reshape(-1, 2)
        a = m.block(s, len(b), info["original"])
        if scale is None or abs(scale - 1) > 1e-3:
            scale = (a * b).sum() / max((a * a).sum(), 1e-12)           # the recorder may have turned the whole mix down
        if (b ** 2).mean() > 1e-8:
            total += 1
            wrong += bool(((a * scale - b) ** 2).mean() > 1e-3 * (b ** 2).mean())
    # In a process of its own: a plugin that crashes must not take the remix with it.
    ears = subprocess.run([sys.executable, spatial.__file__, "measure", f"{work}/ears.npy"], capture_output=True, text=True, timeout=60)
    info["can_3d"] = ears.returncode == 0 and os.path.exists(f"{work}/ears.npy")
    if not info["can_3d"]:
        print("no 3D:", ears.returncode, ears.stderr[-500:])
    info["same"] = wrong <= 2 + 0.03 * total                # single seconds can differ: a dropout in the live mix is not in the rebuilt one
    with open(f"{work}/info.json", "w") as f:
        json.dump(info, f)


class Mixer:
    def __init__(self, work):
        with open(f"{work}/info.json") as f:
            self.info = json.load(f)
        self.frames = self.info["frames"]
        self.parts = {p: np.memmap(f"{work}/{p}.raw", "<f4", "r", shape=(self.frames, 2)) for p in PARTS if os.path.exists(f"{work}/{p}.raw")}
        self.voice_now = np.memmap(f"{work}/voice_now.raw", "<f4", "r", shape=(self.frames, 2)) if self.info.get("can_voice_now") else None
        self.ride = np.memmap(f"{work}/ride.raw", "<f4", "r") if self.info["can_lift"] else None
        self.space = spatial.Space(f"{work}/ears.npy") if self.info.get("can_3d") else None

    def steady(self, start, end, settings):
        """Frames start to end with fixed settings. In 3D each instrument is placed by its ear filters."""
        space = settings.get("space") or {}
        placed = self.space is not None and space.get("on")
        reach = spatial.REACH if placed else 0
        a, b = max(0, start - reach), min(self.frames, end + reach)
        out, up = np.zeros((end - start, 2)), settings.get("lift", 0)
        for p, x in self.parts.items():
            s = settings.get(p) or {}
            if not s.get("on"):
                continue
            if p == "voice" and settings.get("voice_now") and self.voice_now is not None:
                x = self.voice_now
            y = x[a:b] * 10 ** (s["db"] / 20)
            if self.ride is not None and up and p in ("acoustic", "marshall"):
                y = y * 10 ** (up * self.ride[a:b, None] / 20)
            if placed:
                y = np.pad(y, ((a - (start - reach), end + reach - b), (0, 0)))
                y = self.space.render(y, space.get(p) or spatial.SCENE[p])
            out += y
        return out

    def block(self, start, count, settings, before=None):
        """Mix some frames. With `before`, glide from those settings to avoid clicks."""
        end = min(start + count, self.frames)
        out = self.steady(start, end, settings)
        if before is not None and before != settings:
            slope = np.linspace(0, 1, end - start)[:, None]
            out = self.steady(start, end, before) * (1 - slope) + out * slope
        return out


def settings(work):
    with open(f"{work}/settings.json") as f:
        s = json.load(f)
    return s


def play(work, at):
    m = Mixer(work)
    sink = pw.laptop_headphones(pw.dump())
    if not sink:
        sys.exit("Plug headphones into the laptop first.")
    cut = settings(work).get("edit")                            # the page starts playing again when this changes
    line = edit.Timeline(m.frames, cut)
    pos = line.result(min(max(0, int(at * RATE)), m.frames))
    p = subprocess.Popen(["pw-play", "--target", sink, "/dev/stdin"], stdin=subprocess.PIPE)
    before, turn = None, 1.0
    try:
        p.stdin.write(wav_header(2, line.length - pos, 32))
        while pos < line.length:
            s = settings(work)
            s = m.info["original"] if s.get("hear_original") else s
            x = line.render(lambda a, b: m.block(a, b - a, s, before), pos, BLOCK)
            turn = min(turn, CEILING / max(np.abs(x).max(), 1e-9))      # too loud: turn down and stay there
            p.stdin.write((x * turn).astype("<f4").tobytes())
            before, pos = s, pos + BLOCK
        p.stdin.close()
    except BrokenPipeError:
        pass
    sys.exit(p.wait())


def save(work, new):
    m, s = Mixer(work), settings(work)
    line = edit.Timeline(m.frames, s.get("edit"))
    starts = range(0, line.length, CHUNK)
    piece = lambda i, how: line.render(lambda a, b: m.block(a, b - a, how), i, CHUNK)
    peak = max(np.abs(piece(i, s)).max() for i in starts)
    if peak < 1e-6:
        raise ValueError("everything is switched off")
    lower = min(1.0, CEILING / peak)
    in_3d = m.space is not None and (s.get("space") or {}).get("on")
    os.makedirs(new)
    write_wav(f"{new}/mix.wav", line.length, 2, 24, (piece(i, s) * lower for i in starts))
    lines = [f"length {line.length // RATE // 60}:{line.length / RATE % 60:04.1f}", f"{'mix':13} peak {db(peak * lower):6.1f} dB"]
    if in_3d:                       # ear filters sound wrong on speakers, so those get the same mix in plain stereo
        plain = {**s, "space": None}
        fit = min(1.0, CEILING / max(np.abs(piece(i, plain)).max() for i in starts))
        write_wav(f"{new}/mix_speakers.wav", line.length, 2, 24, (piece(i, plain) * fit for i in starts))
        lines.append("mix.wav is 3D for headphones, mix_speakers.wav is plain stereo")
    if lower < 1:
        lines.append(f"turned down {-db(lower):.1f} dB to avoid clipping")
    with open(f"{new}/timeline.json", "w") as f:       # for cutting a video the same way, see edit.py
        json.dump({"source": s["source"], "source_started_unix": s.get("started"), "rate": RATE, "source_frames": m.frames, "frames": line.length, "keep": line.keep}, f, indent=2)
    with open(f"{new}/remix.json", "w") as f:
        json.dump({"source": s["source"], "settings": {k: v for k, v in s.items() if k in PARTS + ("lift", "space", "edit", "voice_now")}}, f, indent=2)
    with open(f"{new}/summary.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(f"{new}/status", "w") as f:
        f.write("saved")


if __name__ == "__main__":
    what, a, b = sys.argv[1:]
    {"prepare": prepare, "play": lambda w, s: play(w, float(s)), "save": save}[what](a, b)
