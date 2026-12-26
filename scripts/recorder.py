"""Records one take: every X8 input untouched, plus the finished mix. Started and stopped by ./muse_room.sh record.

All tracks are captured in one stream, so they stay aligned. On stop the capture is split into files:
dry_*.wav (32-bit float, straight from the X8, before any processing), mix_vocal.wav, mix_guitar.wav (32-bit float)
and mix.wav (24-bit, what the headphones play). The settings in use are copied next to them.
A camera is recorded at the same time by its own program (video.py).
With a DJI microphone or a second voice there are more tracks: dry_dji1/2 (untouched), dry_vocal2 and mix_vocal2. dry_vocal is always what
the voice chain got: the SM7dB as it is, or the DJI microphone after its matching. camera is the camera's own microphone, only for the sync.
"""
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import time

import numpy as np

import guitar_mix
import mics
import pw
import video
import vocal_chain

RATE = 48000
LIMIT_MINUTES = 30              # the capture has 12 channels or more: 4 GB and up
JACKS = ["in1", "in2", "in3", "in4", "in5", "in6"]
DRUMS = 2                       # EP-133 left and right over USB, after the X8 inputs
BUSES = [("muse_vocal_bus", 0), ("muse_vocal_bus", 1), ("muse_guitar_bus", 0), ("muse_guitar_bus", 1)]
CHANNELS = len(JACKS) + DRUMS + len(BUSES)
STEMS = {"dry_input1": [0], "dry_input2": [1], "dry_vocal": [2], "dry_marshall": [3], "dry_acoustic": [4, 5],
         "dry_drums": [6, 7], "mix_vocal": [8, 9], "mix_guitar": [10, 11]}
CHUNK = 10 * RATE


class Tracks:
    """What is captured, decided when the take starts: the fixed channels above, and more with a wireless microphone or a second voice."""

    def __init__(self, objs, m):
        self.mics, self.x8 = m, len(pw.ports(objs, pw.x8_node(objs), "out")) == 8
        self.extra, self.stems = [], dict(STEMS)            # extra: (node name, "dji" or "camera", port)
        add = lambda name, *ports: (self.stems.update({name: [CHANNELS + len(self.extra) + i for i in range(len(ports))]}), self.extra.extend(ports))
        for i in range(min(2, len(pw.ports(objs, pw.dji_node(objs), "out")))):
            add(f"dry_dji{i + 1}", ("dji", i))
        for voice, track in (("voice", "dry_vocal"), ("voice2", "dry_vocal2")):
            if mics.wireless(m[voice]):
                add(track, (vocal_chain.named(voice)("match"), 0))
            elif m[voice] == "sm7db":
                self.stems[track] = STEMS["dry_vocal"]
        if "sm7db" not in (m["voice"], m["voice2"]):
            self.stems["dry_input3"] = STEMS["dry_vocal"]
        if len(pw.ports(objs, pw.camera_node(objs), "out")) == 2:           # never in the mix: it shows how sound and picture belong together
            add("camera", ("camera", 0), ("camera", 1))
        if m["voice2"] != "off":
            add("mix_vocal2", ("muse_vocal2_bus", 0), ("muse_vocal2_bus", 1))
        self.channels = CHANNELS + len(self.extra)
        self.buses = [slice(8, 10), slice(10, 12)] + ([slice(self.channels - 2, self.channels)] if m["voice2"] != "off" else [])

    def needed(self, n, drums):
        """Whether channel n must be there. The EP-133 may be absent, but not vanish during a take. The X8 may be absent when no voice uses it."""
        if n < len(JACKS):
            return self.x8 or "sm7db" in (self.mics["voice"], self.mics["voice2"])
        return n not in self.stems.get("camera", ()) and (bool(drums) or n >= len(JACKS) + DRUMS)

    def silent_names(self):
        """Channels that should carry a sound, by the name to show when they are off."""
        out = {"Marshall (4)": 3, "acoustic (5)": 4, "acoustic (6)": 5} if self.x8 else {}
        for voice, word in (("voice", "vocal"), ("voice2", "second voice")):
            mic = self.mics[voice]
            if mic == "sm7db":
                out = {f"{word} (3)": 2, **out}
            elif mic != "off" and "dry_" + mic in self.stems:
                out = {f"{word} ({mics.NAMES[mic]})": self.stems["dry_" + mic][0], **out}
        return out


def db(v):
    return 20 * np.log10(max(float(v), 1e-9))


def wanted(objs, tracks):
    x8 = pw.ports(objs, pw.x8_node(objs), "out")
    src = [x8[pw.X8_CHANNEL[j]] if len(x8) == 8 else None for j in JACKS]
    ep = pw.ports(objs, pw.ep133_node(objs), "out")
    src += ep if len(ep) == DRUMS else [None] * DRUMS
    for node, i in BUSES:
        p = pw.ports(objs, node, "out")
        src.append(p[i] if i < len(p) else None)
    for node, i in tracks.extra:
        p = pw.ports(objs, pw.dji_node(objs) if node == "dji" else pw.camera_node(objs) if node == "camera" else node, "out")
        src.append(p[i] if i < len(p) else None)
    dst = pw.ports(objs, "muse_take", "in")
    return list(zip(src, dst)) if len(dst) == tracks.channels else []


def wav_header(channels, frames, bits):
    kind, block = (3 if bits == 32 else 1), channels * bits // 8
    size = frames * block
    return (b"RIFF" + struct.pack("<I", 36 + size) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, kind, channels, RATE, RATE * block, block, bits) + b"data" + struct.pack("<I", size))


def write_wav(path, frames, channels, bits, chunks):
    with open(path, "wb") as f:
        f.write(wav_header(channels, frames, bits))
        for x in chunks:
            if bits == 32:
                f.write(x.astype("<f4").tobytes())
            else:
                i = np.round(np.clip(x, -1, 1) * (2**23 - 1)).astype("<i4")
                f.write(i.reshape(-1, 1).view("u1").reshape(-1, 4)[:, :3].tobytes())
    expected = 44 + frames * channels * bits // 8
    if os.path.getsize(path) != expected:
        raise RuntimeError(f"{path} is incomplete")


def switched_off(capture, tracks):
    """Names of inputs that are off: those send (almost) exact zeros, while a silent but live input has some noise."""
    # Count from the start of the data: the end of a file still being written can lie in the middle of a frame.
    with open(capture, "rb") as f:
        start, frame = f.read(4096).index(b"data") + 8, 4 * tracks.channels
        frames = (os.path.getsize(capture) - start) // frame
        f.seek(start + frames // 2 * frame)                 # the newer half
        raw = f.read((frames - frames // 2) * frame)
    a = np.frombuffer(raw, "<f4").reshape(-1, tracks.channels)
    return [n for n, c in tracks.silent_names().items() if np.abs(a[:, c]).max() < 1e-8]


def dropouts(folder):
    with open(f"{folder}/recorder.log") as f:
        return sum("xrun" in line.lower() or "overrun" in line.lower() for line in f)


def note_start(capture, clock, channels):
    """Keeps the best estimate of when the first captured frame was made. Writing to disk only ever makes it look later."""
    frames = os.path.getsize(capture) / (4 * channels)
    now, mono = time.time(), time.monotonic()
    if frames > RATE:
        clock["unix"] = min(clock.get("unix", now), now - frames / RATE)
        clock["monotonic"] = min(clock.get("monotonic", mono), mono - frames / RATE)


def mutes(changes, clock, lead, tracks):
    """When each voice is heard in the mix: [(columns of its bus, [(first frame, 0 or 1)])]. changes: [(unix time, muted)], the first one from the start."""
    out = []
    for voice, bus in (("voice", tracks.buses[0]), ("voice2", tracks.buses[2] if len(tracks.buses) > 2 else None)):
        if bus and any(m[voice] for _, m in changes):
            out.append((bus, [(0 if n == 0 else max(0, round((t - clock["unix"]) * RATE) - lead), 0. if m[voice] else 1.) for n, (t, m) in enumerate(changes)]))
    return out


def heard(steps, start, frames):
    """The volume of a voice in the mix for some frames, with 10 ms from off to on."""
    t, v = np.arange(start, start + frames), np.full(frames, steps[0][1])
    for (at, new), (_, old) in zip(steps[1:], steps):
        v = np.where(t >= at, old + (new - old) * np.clip((t - at) / (RATE / 100), 0, 1), v)
    return v[:, None]


def split(folder, capture, events, clock, tracks, changes=()):
    with open(capture, "rb") as f:
        start = f.read(4096).index(b"data") + 8
    frames = (os.path.getsize(capture) - start) // (4 * tracks.channels)
    a = np.memmap(capture, "<f4", "r", start, (frames, tracks.channels))
    # Leave out the moment before the tracks were connected.
    lead = 0
    for s in range(0, frames, CHUNK):
        hit = np.flatnonzero(np.abs(a[s:s + CHUNK]).max(1) > 0)
        if len(hit):
            lead = s + int(hit[0])
            break
    a = a[lead:]
    frames = len(a)
    if not frames:
        raise RuntimeError("the take is empty")
    with open(f"{folder}/timeline.json", "w") as f:       # when frame 0 of every track was made, to line up a video. Good to about 0.05 s
        json.dump({"rate": RATE, "frames": frames, **{"started_" + k: round(v + lead / RATE, 3) for k, v in clock.items()}}, f, indent=2)
    parts = [slice(s, s + CHUNK) for s in range(0, frames, CHUNK)]
    peak = np.max([np.abs(a[p]).max(0) for p in parts], 0)
    quiet = mutes(changes, clock, lead, tracks)

    def mix(p):
        rows = {b.start: np.asarray(a[p][:, b], "f8") for b in tracks.buses}
        for b, steps in quiet:
            rows[b.start] = rows[b.start] * heard(steps, p.start, len(rows[b.start]))
        return sum(rows.values())
    mix_peak = max(np.abs(mix(p)).max() for p in parts)
    lower = min(1.0, 10 ** (-1 / 20) / mix_peak) if mix_peak > 10 ** (-1 / 20) else 1.0
    lines = [f"length {frames // RATE // 60}:{frames / RATE % 60:04.1f}"]
    for name, ch in tracks.stems.items():
        level = db(peak[ch].max())
        if level < -170:
            continue                # input is off on the X8
        write_wav(f"{folder}/{name}.wav", frames, len(ch), 32, (a[p][:, ch] for p in parts))
        # A wireless receiver cannot go over 0 dB, it cuts off there. Its matched track may: that is only a level.
        limit = -0.05 if name.startswith("dry_dji") else 99 if tracks.stems[name][0] >= CHANNELS else 0
        note = "   TOO LOUD: over 0 dB" if name.startswith("dry") and level > limit else ""
        lines.append(f"{name:13} peak {level:6.1f} dB{note}")
    write_wav(f"{folder}/mix.wav", frames, 2, 24, (mix(p) * lower for p in parts))
    lines.append(f"{'mix':13} peak {db(mix_peak * lower):6.1f} dB" + (f"   turned down {-db(lower):.1f} dB to avoid clipping" if lower < 1 else ""))
    lines += ["PROBLEM " + e for e in events]
    del a
    os.remove(capture)              # everything in it is now in the files above, each checked for size
    return lines


def main(folder):
    os.makedirs(folder)
    status = lambda s: (open(f"{folder}/status.tmp", "w").write(s), os.replace(f"{folder}/status.tmp", f"{folder}/status"))
    status("starting")
    for f in ("vocal.json", "guitar.json"):
        shutil.copy(f"/work/config/{f}", f"{folder}/settings_{f}")
    tracks = Tracks(pw.dump(), mics.read())
    # With a saved tuning or in talk mode: the settings that were really in use.
    chosen = tracks.mics["presets"]
    for file, on, load in (("vocal", chosen["voice"] or tracks.mics["talk"], vocal_chain.load), ("vocal2", tracks.mics["voice2"] != "off", lambda: vocal_chain.load(voice="voice2")),
                           ("guitar", chosen["acoustic"] or chosen["marshall"], guitar_mix.load)):
        if on:
            mics.write({k: v for k, v in load().items() if k != "mics"}, f"{folder}/settings_{file}.json")
    mics.write(tracks.mics, f"{folder}/settings_mics.json")
    video.ask(folder)               # the camera begins first: opening it takes a moment
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append("stopped"))
    signal.signal(signal.SIGINT, lambda *_: stop.append("stopped"))
    capture, events, begun, broken, told, seen, drums = f"{folder}/capture.wav", [], None, False, False, 0, False
    clock, changes = {}, [(0, tracks.mics["muted"])]
    # repeat+info: otherwise ffmpeg shortens repeated xrun messages and dropouts() misses all but the first.
    # Not pw-record: in a 50 s comparison it lost two to four 5 ms blocks, and ffmpeg's JACK input lost none.
    log = open(f"{folder}/recorder.log", "w")
    rec = subprocess.Popen(["chrt", "-f", "50", "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "repeat+info", "-f", "jack", "-channels", str(tracks.channels),
                            "-i", "muse_take", "-c:a", "pcm_f32le", "-rf64", "auto", capture],
                           stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    first = time.monotonic()
    while not stop:
        now = time.monotonic()
        try:
            video.still(folder)
            objs = pw.dump()
            have, rows = pw.links(objs), wanted(objs, tracks)
            need = [(a, b) for n, (a, b) in enumerate(rows) if a is not None or tracks.needed(n, drums)]
            lost = not rows or any(a is None or (a, b) not in have for a, b in need)
            for a, b in rows:
                if a is not None and (a, b) not in have:
                    subprocess.run(["pw-link", str(a), str(b)], check=False, timeout=5)
            if begun is None and not lost and os.path.getsize(capture) > 4096:
                begun = now
            elif begun is not None and lost and not broken:
                events.append(f"a track was disconnected about {now - begun:.0f} s into the take")
            broken = lost
            muted = mics.read()["muted"]
            if muted != changes[-1][1]:                 # the moment it was written is when it was heard
                changes.append((os.path.getmtime(mics.PATH), muted))
            if begun is not None:
                note_start(capture, clock, tracks.channels)
            picture, wrong = video.now(folder) if begun is not None and not told else (False, "")
            if begun is not None and not told and now - begun > 1.5 and (picture or wrong or now - begun > 5):
                off = switched_off(capture, tracks)
                with open(f"{folder}/settings_guitar.json") as f:
                    drums = json.load(f).get("drums", {}).get("on")
                drums = drums and rows[len(JACKS)][0] is not None
                status(f"recording {now - begun:.1f}" + ("\nOFF, so NOT recorded: " + ", ".join(off) if off else "") + ("" if tracks.x8 else "\nno guitars: the X8 is not connected") +
                       ("" if drums else "\nno drums: the EP-133 is not connected, or drums are off") +
                       (f"\nno picture: {wrong or 'the camera does not answer'}" if wrong or not picture else ""))
                told, seen = True, dropouts(folder)       # connecting the tracks may cause one, before the playing starts
            if told and dropouts(folder) > seen:
                seen = dropouts(folder)
                events.append(f"possible click about {now - begun:.0f} s into the take")
        except Exception as e:
            events.append(f"{type(e).__name__}: {e}")
        if rec.poll() is not None:
            events.append("the recording program stopped early")
            break
        if begun is None and now - first > 15:
            events.append("could not connect all tracks")
            break
        if begun is not None and now - begun > LIMIT_MINUTES * 60:
            events.append(f"stopped at the {LIMIT_MINUTES} minute limit")
            break
        if shutil.disk_usage(folder).free < 8e9:
            events.append("stopped: the disk is nearly full")
            break
        time.sleep(1 if told else 0.2)
    if rec.poll() is None:
        rec.send_signal(signal.SIGINT)
        rec.wait(10)
    video.enough(folder)
    if begun is None:
        status("failed: " + "; ".join(events or ["stopped before it began"]))
        sys.exit(1)
    status("saving")
    log.close()
    try:
        lines = split(folder, capture, events, clock, tracks, changes)
    except Exception as e:
        status(f"failed: {e}. The full recording is kept in capture.wav")
        raise
    try:
        lines += video.finish(folder)
    except Exception as e:          # the sound is safe, whatever happens to the picture
        lines.append(f"PROBLEM the picture could not be finished: {e!r}")
    with open(f"{folder}/summary.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    status("saved")


if __name__ == "__main__":
    main(sys.argv[1])
