"""Checks the camera view. Without a camera: docker compose exec -T camera python3 /work/scripts/test_camera.py
Add --live to also check 20 seconds of the real picture."""
import json
import os
import struct
import sys
import tempfile
import time
import urllib.request

import numpy as np

import camera
import look

good = True


def check(name, ok, more=""):
    global good
    good &= bool(ok)
    print("ok  " if ok else "FAIL", name, more)


def cube(text):
    with tempfile.NamedTemporaryFile("w", suffix=".cube") as f:
        f.write(text)
        f.flush()
        try:
            return camera.read_cube(f.name)
        except ValueError as e:
            return str(e)


rows = "\n".join(f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1))
size, table = cube(f'TITLE "a 1"\n# note\nLUT_3D_SIZE 2\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1.0 1.0 1.0\n\n{rows}\n')
check("a LUT is read, red changes fastest", size == 2 and table[1].tolist() == [1, 0, 0] and table[4].tolist() == [0, 0, 1])
for name, text in (("too short", "LUT_3D_SIZE 3\n" + rows), ("1D", "LUT_1D_SIZE 2\n0 0 0\n1 1 1"), ("other range", "LUT_3D_SIZE 2\nDOMAIN_MAX 2 2 2\n" + rows),
                   ("empty", ""), ("not numbers", "LUT_3D_SIZE 2\n" + rows.replace("1 1 1", "nan 1 1"))):
    check(f"a LUT is refused: {name}", isinstance(cube(text), str), cube(text) if isinstance(cube(text), str) else "")
bad = {}
for name, path in camera.lut_files().items():
    try:
        camera.read_cube(path)
    except ValueError as e:
        bad[name] = str(e)
check(f"all {len(camera.lut_files())} LUTs in the luts folder can be used", not bad, bad or "")


p = np.random.default_rng(1).random((500, 3))
check("everything at 0 leaves the picture as it is", abs(look.develop(p, look.START) - p).max() < 1e-9)
x = np.linspace(0, 1, 200)
check("S-Log2 to light and back", abs(look.code_of(look.light_of(x)) - x).max() < 1e-4 and abs(look.code_of(np.array(.2 * 155 / 219)) * 1023 - 347) < 1)
grey = np.repeat(np.linspace(0, 1, 256)[:, None], 3, 1)
steady = all((np.diff(look.develop(grey, {**look.START, k: v})[:, 1]) >= -1e-9).all() for k, r in look.RANGE.items() for v in r[:2])
check("no control turns brightness upside down", steady)
try:
    refused = not look.clean({"lut": "../../etc/passwd"})
except look.LookError:
    refused = True
check("limits and names", refused and look.clean({"contrast": 900, "exposure": -.26, "x": 1}) == {"contrast": 100, "exposure": -.3})
if "Fuji Provia" in camera.lut_files():
    import film_luts
    grey = np.full((1, 3), film_luts.look.code_of(155 / 219 * .2))
    out = {n: look.through(look.read_cube(p), grey)[0] * 255 for n, p in camera.lut_files().items() if n.startswith(("Fuji ", "Kodak "))}
    check("the film looks show middle grey as grey", all(105 < v.mean() < 130 and np.ptp(v) < 12 for v in out.values()), {n: v.round().tolist() for n, v in out.items()})
    check("everyday names find the right version", look.find("eterna", "Fuji Provia") == look.find("eterna") and look.find("fuji eterna") == "Fuji Eterna" and look.find("velvia") == "Fuji Velvia", look.find("eterna", "Fuji Provia"))
if camera.lut_files():
    first = look.looks()[0]
    check("a look is found by its everyday name", look.plain(look.find(first.upper())) == first, look.find(first))


def first_problem(setup, wanted):
    """What a viewer is told when the capture fails, and whether the picture comes back by itself."""
    c, old, state = camera.Camera(), (camera.find_device, camera.frames), {"broken": True}
    camera.find_device = lambda: None if state["broken"] and setup is None else "/dev/x"

    def frames(path, stop):
        if state["broken"]:
            raise setup
        while not stop():
            time.sleep(.03)
            yield b"\xff\xd8 picture", time.monotonic(), 0
    camera.frames = frames
    try:
        camera.threading.Thread(target=c.run, daemon=True).start()
        w = c.watch()
        told = json.loads(next(w))["problem"]
        state["broken"] = False
        back = any(next(w)[:2] == b"\xff\xd8" for _ in range(5))
        w.close()
        time.sleep(.2)
        n = c.count
        time.sleep(.2)
        check(f"told: {told}", wanted in told and back and c.count == n and not c.viewers, "then the picture comes back, and capture stops without viewers")
    finally:
        camera.find_device, camera.frames = old


first_problem(None, "No camera is connected")
first_problem(TimeoutError("x"), "Is the camera on")
first_problem(OSError(16, "busy"), "Another program")
first_problem(OSError(19, "gone"), "connection")

# which camera is used: pretend devices
with tempfile.TemporaryDirectory() as d:
    real = camera.VIDEOS, camera.STREAM
    camera.VIDEOS, camera.STREAM = d + "/v", d + "/pictures"

    def add(number, name):
        os.makedirs(f"{d}/v/video{number}")
        open(f"{d}/v/video{number}/name", "w").write(name + "\n")
    add(0, "Chicony USB2.0 Camera")
    add(20, "Muse Room")
    check("only the laptop's own camera: none", camera.find_device() is None and camera.source() == {"connected": False, "source": None, "lines": 1080})
    add(4, "Cam Link 4K: Cam Link 4K")
    add(5, "Cam Link 4K: Cam Link 4K")
    check("the Cam Link alone", camera.find_device() == "/dev/video4" and camera.source() == {"connected": True, "source": "camlink", "lines": 1080})
    with open(d + "/state.json", "w") as f:
        json.dump({"lines": 720}, f)
    check("the iPhone goes first while it streams", camera.find_device() == camera.STREAM and camera.source() == {"connected": True, "source": "iphone", "lines": 720})
    os.utime(d + "/state.json", (time.time() - 9,) * 2)
    check("a stream that has ended does not count", camera.source()["source"] == "camlink")
    camera.VIDEOS, camera.STREAM = real

if "--live" in sys.argv:
    r = urllib.request.urlopen(f"http://127.0.0.1:{camera.PORT}/live", timeout=8)
    at, sizes, others = [], [], []
    end = time.monotonic() + 20
    while time.monotonic() < end:
        data = r.read(struct.unpack("<I", r.read(4))[0])
        if data[:2] == b"\xff\xd8":
            at.append(time.monotonic())
            sizes.append(len(data))
        else:
            others.append(data)
    gap = max(b - a for a, b in zip(at, at[1:])) if len(at) > 1 else 99
    rate = (len(at) - 1) / (at[-1] - at[0]) if len(at) > 1 else 0
    check("live picture", rate > 29.5 and gap < .15 and not others, f"{rate:.2f} pictures a second, longest gap {gap * 1000:.0f} ms, {sum(sizes) // max(1, len(sizes)) // 1000} kB each {others[:1]}")

print("all passed" if good else "FAILED", flush=True)
os._exit(not good)
