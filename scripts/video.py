"""The picture of a take: recorded next to the sound, trimmed like the sound, and made into a video file.

The camera program keeps the camera's own JPEG pictures, unchanged and without a look, one after the other in video.mjpeg. video.times says when each was
made: while recording on the clock of this computer (monotonic, the same for all programs), afterwards in seconds of the take. So nothing depends on a steady
camera, a trim is only another list of the same pictures and loses nothing, and the look stays free to choose until a file is made.
"delay" (timeline.json, seconds): how much later the picture arrives than the sound. It is taken off whenever the two are put together.
"heard" (seconds): how much later the camera's own microphone (camera.wav) has the same sound as the studio's. Once somebody has set the delay of a take by eye, the
difference between the two is known, and every later take gets its delay from what was heard, without a clap (lateness, settled).

How the recorder (container ui) and the camera program (container camera) find each other: the file recordings/.camera holds the name of the running take. The recorder
touches it all the time; the camera records as long as it is fresh, and tells what it does in video.json of the take.

usage: video.py <take folder> <mix | mix_speakers> <target .mp4 or .mov>     prints how far it is, from 0 to 1
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

RATE = 48000
PICTURES, TIMES, REPORT = "video.mjpeg", "video.times", "video.json"
ROW = np.dtype([("time", "<f8"), ("at", "<u8"), ("size", "<u4")])         # when, and where in video.mjpeg
SPEEDS = [(24000, 1001), (24, 1), (25, 1), (30000, 1001), (30, 1), (50, 1), (60000, 1001), (60, 1)]
WIDTH, HEIGHT, UPRIGHT = 1920, 1080, 608                                   # an upright video uses 608 columns of the picture
DELAY = "/work/config/look/delay.json"          # for new takes: the last one that was set
IPHONE = .2                                     # a guess, until the user has set the delay of a take with the iPhone once
STALE = 10                                      # seconds without a sign of the recorder


def load(path, other=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return other


def save(path, what):
    with open(path + ".tmp", "w") as f:
        json.dump(what, f, indent=2)
    os.replace(path + ".tmp", path)


# ---- the recorder asks, the camera answers
def ask(folder):
    path = os.path.join(os.path.dirname(folder), ".camera")
    with open(path + ".tmp", "w") as f:
        f.write(os.path.basename(folder))
    os.replace(path + ".tmp", path)


def still(folder):
    os.utime(os.path.join(os.path.dirname(folder), ".camera"))


def enough(folder):
    try:
        os.remove(os.path.join(os.path.dirname(folder), ".camera"))
    except FileNotFoundError:
        pass


def asked(takes):
    """The folder of the take that wants a picture now, or None."""
    try:
        if time.time() - os.path.getmtime(f"{takes}/.camera") > STALE:
            return None
        with open(f"{takes}/.camera") as f:
            name = f.read()
    except OSError:
        return None
    return f"{takes}/{name}" if re.fullmatch(r"[A-Za-z0-9_-]+", name) and os.path.isdir(f"{takes}/{name}") else None


class Tape:
    """Writes the pictures of one take."""

    def __init__(self, folder, camera="camlink"):
        self.camera = camera
        self.folder, self.count, self.end, self.lost, self.last, self.told = folder, 0, 0, 0, None, None
        self.pictures, self.times = open(f"{folder}/{PICTURES}", "wb"), open(f"{folder}/{TIMES}", "wb", buffering=0)
        self.tell("")

    def add(self, picture, when, number):
        """number: the camera's own count, which shows whether one was lost."""
        self.pictures.write(picture)
        self.times.write(np.array([(when, self.end, len(picture))], ROW).tobytes())
        self.lost += max(0, number - self.last - 1) if self.last is not None else 0
        self.last, self.count, self.end = number, self.count + 1, self.end + len(picture)

    def tell(self, problem, done=False):
        now = {"problem": problem, "done": done}
        if now != self.told:
            save(f"{self.folder}/{REPORT}", {**now, "camera": self.camera, "pictures": self.count, "lost": self.lost})
            self.told = now

    def close(self, problem=""):
        self.pictures.close()
        self.times.close()
        self.tell(problem, True)


def now(folder):
    """While a take starts: (whether pictures arrive, what is wrong). (False, "") when nothing is known yet."""
    report = load(f"{folder}/{REPORT}")
    if report is None:
        return False, "the camera view is not running"
    if os.path.getsize(f"{folder}/{TIMES}") < ROW.itemsize:
        return False, report["problem"]
    return True, "the camera sends a black picture" if dark(folder, 1) else ""


def dark(folder, looks=5):
    """Whether the picture is pure black: what the Cam Link sends when the camera is off. In S-Log even four stops under middle grey is brighter."""
    film = Film(folder)
    raw = b"".join(film.picture(i) for i in np.linspace(0, len(film.times) - 1, looks).astype(int))
    small = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "mjpeg", "-i", "-", "-vf", "scale=16:9:flags=area", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                           input=raw, capture_output=True, timeout=20).stdout
    return bool(small) and max(small) < 12


def forget(folder):
    for f in (PICTURES, TIMES):
        if os.path.exists(f"{folder}/{f}"):
            os.remove(f"{folder}/{f}")


def finish(folder):
    """After the sound is saved: puts the pictures on the clock of the take. Returns lines for the summary."""
    enough(folder)
    report = load(f"{folder}/{REPORT}")
    if report is None:
        return []
    for _ in range(100):
        if report["done"]:
            break
        time.sleep(.1)
        report = load(f"{folder}/{REPORT}", report)
    timeline = load(f"{folder}/timeline.json")
    rows = np.fromfile(f"{folder}/{TIMES}", ROW) if os.path.exists(f"{folder}/{TIMES}") else np.zeros(0, ROW)
    if not len(rows) or dark(folder):
        forget(folder)
        return [f"picture: none. {report['problem'] or 'The camera sent a black picture'}"]
    rows["time"] -= timeline["started_monotonic"]
    rows.tofile(f"{folder}/{TIMES}.tmp")
    os.replace(f"{folder}/{TIMES}.tmp", f"{folder}/{TIMES}")
    top, bottom = speed(rows["time"])
    phone = report.get("camera") == "iphone"
    heard = None if phone else lateness(folder)         # the other microphone belongs to the Cam Link
    save(f"{folder}/timeline.json", {**timeline, "video": {"delay": load(DELAY, {}).get("iphone", IPHONE) if phone else settled(heard), **({"camera": "iphone"} if phone else {}), **({} if heard is None else {"heard": heard}), "speed": [top, bottom], "lost": report["lost"]}})
    length = timeline["frames"] / RATE
    t = np.concatenate([[0], rows["time"][(rows["time"] > 0) & (rows["time"] < length)], [length]])
    out = [f"picture: {len(t) - 2} pictures, {top / bottom:.2f} a second, {report['lost']} lost"]
    return out + [f"PROBLEM no picture for {gap:.1f} s, {at:.0f} s into the take" for at, gap in zip(t, np.diff(t)) if gap > .5]


HEARD = ("dry_dji1", "dry_dji2", "dry_input3", "dry_vocal", "dry_acoustic", "dry_input1", "dry_input2", "dry_marshall")      # whatever the room could hear as well


def lateness(folder, most=.4, sure=2.5):
    """How many seconds later the camera's microphone has the same sound, or None when that is not clear: nothing was loud enough in the room, or only headphones played."""
    def sound(name):
        try:
            with open(f"{folder}/{name}.wav", "rb") as f:
                head = f.read(44)
                return np.fromfile(f, "<f4").reshape(-1, head[22]).mean(1)
        except OSError:
            return None
    camera, best = sound("camera"), None
    if camera is None:
        return None
    size, reach = 4 * RATE, round(most * RATE)
    bins = np.fft.rfftfreq(2 * size, 1 / RATE)
    band = (bins > 200) & (bins < 7000)
    pieces = range(0, max(1, len(camera) - size), size // 2)
    pieces = [pieces[i] for i in np.unique(np.linspace(0, len(pieces) - 1, 60).astype(int))]            # a long take is judged by 60 pieces
    seen = [np.fft.rfft(camera[a:a + size], 2 * size) for a in pieces]
    for name in HEARD:
        x = sound(name)
        if x is None or not x.any():
            continue
        cross = sum(c * np.conj(np.fft.rfft(x[a:a + size], 2 * size)) for a, c in zip(pieces, seen))
        cross = np.where(band, cross / np.maximum(np.abs(cross), 1e-30), 0)                              # only the timing counts, not the tone of the two microphones
        match = np.fft.irfft(cross)
        match = np.abs(np.concatenate([match[-reach:], match[:reach]]))
        top = int(match.argmax())
        rest = np.concatenate([match[:max(0, top - RATE // 50)], match[top + RATE // 50:]]).max()
        if best is None or match[top] / rest > best[0]:
            best = match[top] / rest, (top - reach) / RATE
    return round(best[1], 4) if best and best[0] > sure else None


def settled(heard):
    """The delay for a new take."""
    known = load(DELAY, {})
    last = known.get("seconds", 0)
    if heard is None or "camera" not in known or abs(heard + known["camera"] - last) > .15:
        return last
    return round(heard + known["camera"], 3)


def speed(times):
    """Pictures a second, as the standard one next to what was measured. Lost pictures and jitter do not matter."""
    step = np.diff(times)
    step = step[np.abs(step / np.median(step) - 1) < .4].mean() if len(times) > 1 else 1001 / 30000
    return min(SPEEDS, key=lambda s: abs(np.log(s[0] / s[1] * step)))


class Film:
    """The pictures of a take that has them. times: seconds of the sound, the delay taken off."""

    def __init__(self, folder):
        self.folder, info = folder, (load(f"{folder}/timeline.json") or {}).get("video") or {}
        self.path = f"{folder}/{PICTURES}"
        rows = np.fromfile(f"{folder}/{TIMES}", ROW)
        self.rows = rows[rows["at"] + rows["size"] <= os.path.getsize(self.path)]
        self.times, self.speed = self.rows["time"] - info.get("delay", 0), info.get("speed", [30000, 1001])

    def near(self, t):
        """The number of the picture nearest to each moment."""
        return np.searchsorted((self.times[1:] + self.times[:-1]) / 2, t)

    def steady(self, moments):
        """The pictures for a file with a steady speed: one after the other. Always taking the nearest one would show some twice and leave others out,
        when the moments fall between two pictures and the camera's times tremble a little."""
        out, step, near = [], self.speed[1] / self.speed[0], self.near(np.asarray(moments))
        for t, n in zip(moments, near):
            i = out[-1] + 1 if out else n
            out.append(int(i if i < len(self.times) and abs(self.times[i] - t) < .75 * step else n))
        return out

    def picture(self, i, f=None):
        if f is None:
            with open(self.path, "rb") as f:
                return self.picture(i, f)
        f.seek(int(self.rows["at"][i]))
        return f.read(int(self.rows["size"][i]))


def has(folder):
    return os.path.exists(f"{folder}/{TIMES}") and os.path.exists(f"{folder}/{PICTURES}")


def cut(take, new, keep):
    """Trims the picture for a new mix like its sound ("keep", in samples of the take). Returns its "video" for timeline.json, or None.
    The new folder gets its own list of pictures and shares the camera's file (a hard link): no second copy of many GB, and either take can be deleted."""
    if not has(take):
        return None
    film, begin, rows = Film(take), 0.0, []
    for a, b in keep:
        a, b = a / RATE, b / RATE
        inside = (film.times >= a) & (film.times < b)
        part = film.rows[inside].copy()
        part["time"] = film.times[inside] - a + begin
        rows.append(part)
        begin += b - a
    rows = np.concatenate(rows)
    if not len(rows):
        return None
    try:
        os.link(film.path, f"{new}/{PICTURES}")
    except OSError:                         # another disk
        shutil.copyfile(film.path, f"{new}/{PICTURES}")
    rows.tofile(f"{new}/{TIMES}")
    framing = load(f"{take}/framing.json")
    if framing:
        save(f"{new}/framing.json", framing)
    return {"delay": 0, "speed": list(film.speed)}


# ---- a file to send or to edit
def bake(setting, path, size=65):
    """The whole look, LUT and picture controls, as one LUT: every colour is changed by itself, so a table can hold the recipe of look.py."""
    import look
    x = np.linspace(0, 1, size)
    grid = np.stack(np.meshgrid(x, x, x, indexing="ij"), -1).reshape(-1, 3)[:, ::-1]             # red changes fastest
    files = look.lut_files()
    out = look.develop(grid, setting, look.read_cube(files[setting["lut"]]) if setting["lut"] else None)
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {size}\n")
        np.savetxt(f, out, "%.6f")


def make(folder, version, target, setting, tell=lambda x: None):
    """mp4: with the look and the framing, to share. mov: the camera's own pictures and the exact sound, to edit."""
    import share
    film, sound, kind, part = Film(folder), f"{folder}/{version}.wav", target.rsplit(".", 1)[1], target + ".part"
    length = (os.path.getsize(sound) - 44) / 6 / RATE
    top, bottom = film.speed
    count = max(1, round(length * top / bottom))
    which = film.steady(np.arange(count) * bottom / top)
    with tempfile.TemporaryDirectory() as d:
        if kind == "mp4":
            bake(setting, f"{d}/look.cube")
            crop = (load(f"{folder}/framing.json") or {}).get("crop")
            small = ["scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos", "pad=1920:1080:-1:-1"] if (load(f"{folder}/timeline.json") or {}).get("video", {}).get("camera") == "iphone" else []
            how = [*small, *([f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}:exact=1"] if crop else []), "scale=in_color_matrix=bt601:in_range=pc", "format=gbrp10le", f"lut3d=file={d}/look.cube:interp=tetrahedral",
                   *(["scale=1080:1920:flags=lanczos"] if crop else []), "scale=out_color_matrix=bt709:out_range=tv", "format=yuv420p"]
            try:
                gain = share.gain(sound)
            except ValueError:
                gain = 0                                        # a silent take is still a video
            code = ["-vf", ",".join(how), "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                    "-af", f"volume={gain:.2f}dB", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", "-f", "mp4"]
        else:
            code = ["-c:v", "copy", "-c:a", "pcm_s24le", "-f", "mov"]
        p = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "mjpeg", "-framerate", f"{top}/{bottom}", "-i", "-", "-i", sound, "-map", "0:v", "-map", "1:a", "-map_metadata", "-1",
                              *code, "-t", f"{length:.6f}", part], stdin=subprocess.PIPE)
        with open(film.path, "rb") as f:
            for n, i in enumerate(which):
                try:
                    p.stdin.write(film.picture(i, f))
                except BrokenPipeError:             # it has all it needs, or failed
                    break
                if n % 30 == 0:
                    tell(n / count)
        try:
            p.stdin.close()
        except BrokenPipeError:
            pass
        if p.wait():
            raise RuntimeError("the video could not be made")
    os.replace(part, target)


if __name__ == "__main__":
    import look
    make(*sys.argv[1:4], json.loads(sys.argv[4]) if len(sys.argv) > 4 else look.read(), lambda x: print(f"{x:.3f}", flush=True))
