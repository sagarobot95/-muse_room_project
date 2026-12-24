"""Records one take: every X8 input untouched, plus the finished mix. Started and stopped by ./muse_room.sh record.

All tracks are captured in one stream, so they stay aligned. On stop the capture is split into files:
dry_*.wav (32-bit float, straight from the X8, before any processing), mix_vocal.wav, mix_guitar.wav (32-bit float)
and mix.wav (24-bit, what the headphones play). The settings in use are copied next to them.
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

import pw

RATE = 48000
LIMIT_MINUTES = 30              # the capture is a WAV file, which cannot grow past 4 GB (about 31 minutes)
JACKS = ["in1", "in2", "in3", "in4", "in5", "in6"]
DRUMS = 2                       # EP-133 left and right over USB, after the X8 inputs
BUSES = [("muse_vocal_bus", 0), ("muse_vocal_bus", 1), ("muse_guitar_bus", 0), ("muse_guitar_bus", 1)]
CHANNELS = len(JACKS) + DRUMS + len(BUSES)
STEMS = {"dry_input1": [0], "dry_input2": [1], "dry_vocal": [2], "dry_marshall": [3], "dry_acoustic": [4, 5],
         "dry_drums": [6, 7], "mix_vocal": [8, 9], "mix_guitar": [10, 11]}
CHUNK = 10 * RATE


def db(v):
    return 20 * np.log10(max(float(v), 1e-9))


def wanted(objs):
    x8 = pw.ports(objs, pw.x8_node(objs), "out")
    src = [x8[pw.X8_CHANNEL[j]] if len(x8) == 8 else None for j in JACKS]
    ep = pw.ports(objs, pw.ep133_node(objs), "out")
    src += ep if len(ep) == DRUMS else [None] * DRUMS
    for node, i in BUSES:
        p = pw.ports(objs, node, "out")
        src.append(p[i] if i < len(p) else None)
    dst = pw.ports(objs, "muse_take", "in")
    return list(zip(src, dst)) if len(dst) == CHANNELS else []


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


def switched_off(capture):
    """Names of inputs that are off on the X8: those send (almost) exact zeros, while a silent but live input has some noise."""
    # Count from the start of the data: the end of a file still being written can lie in the middle of a frame.
    with open(capture, "rb") as f:
        start, frame = f.read(4096).index(b"data") + 8, 4 * CHANNELS
        frames = (os.path.getsize(capture) - start) // frame
        f.seek(start + frames // 2 * frame)                 # the newer half
        raw = f.read((frames - frames // 2) * frame)
    a = np.frombuffer(raw, "<f4").reshape(-1, CHANNELS)
    names = {"vocal (3)": 2, "Marshall (4)": 3, "acoustic (5)": 4, "acoustic (6)": 5}
    return [n for n, c in names.items() if np.abs(a[:, c]).max() < 1e-8]


def dropouts(folder):
    with open(f"{folder}/recorder.log") as f:
        return sum("xrun" in line.lower() or "overrun" in line.lower() for line in f)


def note_start(capture, clock):
    """Keeps the best estimate of when the first captured frame was made. Writing to disk only ever makes it look later."""
    frames = os.path.getsize(capture) / (4 * CHANNELS)
    now, mono = time.time(), time.monotonic()
    if frames > RATE:
        clock["unix"] = min(clock.get("unix", now), now - frames / RATE)
        clock["monotonic"] = min(clock.get("monotonic", mono), mono - frames / RATE)


def split(folder, capture, events, clock={}):
    with open(capture, "rb") as f:
        start = f.read(4096).index(b"data") + 8
    frames = (os.path.getsize(capture) - start) // (4 * CHANNELS)
    a = np.memmap(capture, "<f4", "r", start, (frames, CHANNELS))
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
    mix = lambda p: np.asarray(a[p][:, 8:10], "f8") + a[p][:, 10:12]
    mix_peak = max(np.abs(mix(p)).max() for p in parts)
    lower = min(1.0, 10 ** (-1 / 20) / mix_peak) if mix_peak > 10 ** (-1 / 20) else 1.0
    lines = [f"length {frames // RATE // 60}:{frames / RATE % 60:04.1f}"]
    for name, ch in STEMS.items():
        level = db(peak[ch].max())
        if level < -170:
            continue                # input is off on the X8
        write_wav(f"{folder}/{name}.wav", frames, len(ch), 32, (a[p][:, ch] for p in parts))
        note = "   TOO LOUD: over 0 dB" if name.startswith("dry") and level > 0 else ""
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
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append("stopped"))
    signal.signal(signal.SIGINT, lambda *_: stop.append("stopped"))
    capture, events, begun, broken, told, seen, drums = f"{folder}/capture.wav", [], None, False, False, 0, False
    clock = {}
    # repeat+info: otherwise ffmpeg shortens repeated xrun messages and dropouts() misses all but the first.
    # Not pw-record: in a 50 s comparison it lost two to four 5 ms blocks, and ffmpeg's JACK input lost none.
    log = open(f"{folder}/recorder.log", "w")
    rec = subprocess.Popen(["chrt", "-f", "50", "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "repeat+info", "-f", "jack", "-channels", str(CHANNELS),
                            "-i", "muse_take", "-c:a", "pcm_f32le", capture],
                           stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    first = time.monotonic()
    while not stop:
        now = time.monotonic()
        try:
            objs = pw.dump()
            have, rows = pw.links(objs), wanted(objs)
            # The EP-133 may be absent, but not vanish during a take.
            need = [(a, b) for n, (a, b) in enumerate(rows) if a is not None or drums or not 0 <= n - len(JACKS) < DRUMS]
            lost = not rows or any(a is None or (a, b) not in have for a, b in need)
            for a, b in rows:
                if a is not None and (a, b) not in have:
                    subprocess.run(["pw-link", str(a), str(b)], check=False, timeout=5)
            if begun is None and not lost and os.path.getsize(capture) > 4096:
                begun = now
            elif begun is not None and lost and not broken:
                events.append(f"a track was disconnected about {now - begun:.0f} s into the take")
            broken = lost
            if begun is not None:
                note_start(capture, clock)
            if begun is not None and not told and now - begun > 1.5:
                off = switched_off(capture)
                with open(f"{folder}/settings_guitar.json") as f:
                    drums = json.load(f).get("drums", {}).get("on")
                drums = drums and rows[len(JACKS)][0] is not None
                status("recording" + ("\nOFF on the X8, so NOT recorded: " + ", ".join(off) if off else "") +
                       ("" if drums else "\nno drums: the EP-133 is not connected, or drums are off"))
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
    if begun is None:
        status("failed: " + "; ".join(events or ["stopped before it began"]))
        sys.exit(1)
    status("saving")
    log.close()
    try:
        lines = split(folder, capture, events, clock)
    except Exception as e:
        status(f"failed: {e}. The full recording is kept in capture.wav")
        raise
    with open(f"{folder}/summary.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    status("saved")


if __name__ == "__main__":
    main(sys.argv[1])
