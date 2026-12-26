"""Checks trimming and cutting: the arithmetic, the joins, that the picture of a take is trimmed at the same moments, and the video files. Uses a made-up take in a temporary folder.

docker compose exec -T ui python3 /work/scripts/test_trim.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

import edit
import look
import video
from recorder import wav_header

RATE, FPS = 48000, 30000 / 1001
results = []


def check(name, ok, more=""):
    print("ok   " if ok else "WRONG", name, more)
    results.append(bool(ok))


def refused(cuts):
    try:
        edit.clean(cuts, 20)
        return False
    except ValueError:
        return True


check("cuts are sorted, joined and kept inside the take", edit.clean([(15, 16), (5, 7), (6, 8), (19.99, 99)], 20) == [[5, 8], [15, 16]] and edit.clean([(18, 21)], 20) == [[18, 20]])
check("something must remain", refused([(0, 19.5)]) and refused([(float("nan"), 3)]))
CUTS = edit.clean([(0, 2.3), (7.1, 9.87), (15, 16.217), (19, 21)], 20)
line = edit.Timeline(20 * RATE, {"cuts": CUTS, "fade_in": 0, "fade_out": 0})
ramp = lambda a, b: np.repeat(np.arange(a, b)[:, None] / (20 * RATE), 2, 1)
out = np.concatenate([line.render(ramp, i, 7777) for i in range(0, line.length, 7777)])
want = np.array([line.source(i) for i in range(line.length)]) / (20 * RATE)
clear = np.ones(line.length, bool)
for b in line.begin:
    clear[max(0, b - edit.JOIN):b + edit.JOIN] = False
check("every kept sample is the one of the take", len(out) == line.length and np.abs(out[clear, 0] - want[clear]).max() < 1e-9, f"{line.length / RATE:.3f} s of 20 s")


def run(*c, data=None):
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *c], input=data, capture_output=True, check=True).stdout


def numbers(path, crop=""):
    """The number each picture of a video shows, as ten black or white bars in the middle."""
    raw = run("-i", path, "-vf", crop + "scale=100:8:flags=area", "-f", "rawvideo", "-pix_fmt", "gray", "-")
    return ((np.frombuffer(raw, "u1").reshape(-1, 8, 100)[:, 6, 5::10] > 110) << np.arange(10)).sum(1)


# A camera whose pictures show their own number, with uneven times and two pictures lost, 0.4 s ahead of the sound. The upper half has colours.
rng, wide, high = np.random.default_rng(3), 1920, 1080
colours = np.kron(rng.integers(30, 225, (2, 8, 3)), np.ones((270, 240, 1))).astype("u1")
n = np.delete(np.arange(round(20.6 * FPS)), [200, 201])
sound = lambda path, x: open(path, "wb").write(wav_header(2, len(x), 24) + np.repeat((x * 8388607).astype("<i4")[:, None], 2, 1).reshape(-1, 1).view("u1").reshape(-1, 4)[:, :3].tobytes())
with tempfile.TemporaryDirectory() as root:
    d, new = f"{root}/take", f"{root}/new"
    os.makedirs(d), os.makedirs(new)
    bars = np.repeat((((n[:, None] >> np.arange(10)) & 1) * 200 + 28)[:, None, :], 1, 1).astype("u1")
    open(f"{root}/top.rgb", "wb").write(colours.tobytes())
    raw = run("-f", "rawvideo", "-pix_fmt", "gray", "-s", "10x1", "-r", "30", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x540", "-r", "30", "-i", f"{root}/top.rgb", "-filter_complex",
              "[0]scale=1920:540:flags=neighbor,format=rgb24[b];[1]loop=-1:1[t];[t][b]vstack=shortest=1,scale=out_range=pc:out_color_matrix=bt601,format=yuvj444p", "-q:v", "2", "-f", "mjpeg", "-", data=bars.tobytes())
    edges = [m.start() for m in re.finditer(b"\xff\xd8\xff", raw)] + [len(raw)]
    check("the made-up camera", len(edges) - 1 == len(n), f"{len(edges) - 1} pictures")
    times = 5000 - .4 + n / FPS + rng.normal(0, .002, len(n))
    video.ask(d)
    check("the camera hears the recorder", video.asked(root) == d)
    os.utime(f"{root}/.camera", (1, 1))
    check("and stops by itself when the recorder is gone", video.asked(root) is None)
    video.ask(d)
    tape = video.Tape(d)
    check("before the first picture", video.now(d) == (False, ""))
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        tape.add(raw[a:b], times[i], int(n[i]))
    tape.close()
    json.dump({"rate": RATE, "frames": 20 * RATE, "started_unix": 1.0, "started_monotonic": 5000.0}, open(f"{d}/timeline.json", "w"))
    said = video.finish(d)
    check("finished on the clock of the sound", video.asked(root) is None and said == [f"picture: {sum((times > 5000) & (times < 5020))} pictures, 29.97 a second, 2 lost"], said)
    for delay in (0, .08):
        t = json.load(open(f"{d}/timeline.json"))
        t["video"]["delay"] = delay
        json.dump(t, open(f"{d}/timeline.json", "w"))
        for f in (video.PICTURES, video.TIMES):
            if os.path.exists(f"{new}/{f}"):
                os.remove(f"{new}/{f}")
        t["video"] = video.cut(d, new, line.keep)
        json.dump(t, open(f"{new}/timeline.json", "w"))
        film = video.Film(new)
        sound(f"{new}/mix.wav", np.sin(np.arange(line.length) * .03) * .2)
        video.make(new, "mix", f"{new}/a.mov", look.START)
        shown = numbers(f"{new}/a.mov")
        at = np.arange(len(shown)) / FPS
        want = np.array([line.source(min(line.length - 1, round(x * RATE))) / RATE for x in at])
        off = np.abs(shown / FPS - .4 - delay - want) * 1000
        away = np.all([np.abs(at - b / RATE) > 1.01 / FPS for b in line.begin[1:-1]], 0) & (np.abs(want - 201 / FPS + .4 + delay) > .07)
        check(f"trimmed like the sound, picture {delay * 1000:.0f} ms late", off[away].max() < 26 and abs(len(shown) / FPS - line.length / RATE) < .035, f"at most {off[away].max():.0f} ms beside it, at the end {off[away][-1]:.0f} ms")
        check("nothing that was cut is shown", not [s for s in shown if any(a + .02 < s / FPS - .4 - delay < b - .02 for a, b in CUTS)])
        i = len(film.rows) // 2
        check("the pictures are the camera's own, byte for byte", film.picture(i) in raw and os.path.samefile(film.path, f"{d}/{video.PICTURES}"))
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,duration,width,height,avg_frame_rate", "-of", "json", f"{new}/a.mov"], capture_output=True, text=True).stdout
    v, a = json.loads(streams)["streams"]
    check("mov: untouched picture and sound", v["codec_name"] == "mjpeg" and a["codec_name"] == "pcm_s24le" and v["avg_frame_rate"] == "30000/1001" and run("-i", f"{new}/a.mov", "-map", "0:a", "-f", "s24le", "-") == open(f"{new}/mix.wav", "rb").read()[44:])

    # The look in the file against the exact recipe.
    luts = look.lut_files()
    setting = {**look.START, "lut": next(iter(luts), ""), "strength": 80, "exposure": .4, "contrast": 25, "shadows": 30, "highlights": -20, "saturation": 15, "warmth": 20, "fade": 10}
    video.make(new, "mix", f"{new}/a.mp4", setting)
    first = film.picture(video.Film(new).near(0))
    rgb = lambda path, *more: np.frombuffer(run("-i", path, "-frames:v", "1", "-vf", "scale=in_color_matrix=%s:in_range=%s,format=rgb24" % more, "-f", "rawvideo", "-"), "u1").reshape(high, wide, 3)[60:540:270, 120::240]
    open(f"{root}/one.jpg", "wb").write(first)
    want = look.develop(rgb(f"{root}/one.jpg", "bt601", "pc") / 255., setting, look.read_cube(luts[setting["lut"]]) if setting["lut"] else None) * 255
    diff = np.abs(rgb(f"{new}/a.mp4", "bt709", "tv") - want)
    check(f"mp4: the look is the one of the page ({setting['lut'] or 'no LUT here'})", diff.max() < 6, f"at most {diff.max():.1f} of 255 beside it, on average {diff.mean():.1f}")
    check("mp4: the same pictures", (numbers(f"{new}/a.mp4") == shown).mean() > .995, f"{len(numbers(f'{new}/a.mp4'))} of {len(shown)}")
    json.dump({"aspect": "9:16", "cropX": 0, "crop": {"x": 0, "y": 0, "w": 608, "h": 1080}}, open(f"{new}/framing.json", "w"))
    video.make(new, "mix", f"{new}/b.mp4", setting)
    v = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "json", f"{new}/b.mp4"], capture_output=True, text=True).stdout)["streams"][0]
    up = np.frombuffer(run("-i", f"{new}/b.mp4", "-frames:v", "1", "-vf", "scale=in_color_matrix=bt709:in_range=tv,format=rgb24", "-f", "rawvideo", "-"), "u1").reshape(1920, 1080, 3)[100, [213, 639]]
    check("mp4 upright", (v["width"], v["height"]) == (1080, 1920) and np.abs(up - want[0, :2]).max() < 6, v)

    # Without a camera, and with one that is switched off.
    for name, picture in (("off", run("-f", "lavfi", "-i", "color=black:s=1920x1080,format=gbrp,scale=out_range=pc,format=yuvj420p", "-frames:v", "1", "-q:v", "2", "-f", "mjpeg", "-")), ("none", None)):
        e = f"{root}/{name}"
        os.makedirs(e)
        json.dump({"frames": RATE, "started_monotonic": 0}, open(f"{e}/timeline.json", "w"))
        tape = video.Tape(e)
        for i in range(30 if picture else 0):
            tape.add(picture, i / 30, i)
        tape.close("" if picture else "The Cam Link is not connected.")
        told = video.finish(e)
        check(f"camera {name}", not video.has(e) and told == ["picture: none. " + ("The camera sent a black picture" if picture else "The Cam Link is not connected.")] and video.cut(e, new, [[0, RATE]]) is None, told)
print("ALL OK" if all(results) else f"{results.count(False)} WRONG")
sys.exit(not all(results))
