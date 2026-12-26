"""Makes Fujifilm and Kodak film looks usable on the camera's S-Log2 picture.

Source: Fujifilm's own LUTs "FLog2C_to_...", package GFX ETERNA 55 on fujifilm-x.com/support/download/lut. They expect F-Log2 C / F-Gamut C. For every S-Log2 colour this works out the
light in the scene, writes it as F-Log2 C, and looks up Fujifilm's colour. So the look itself is Fujifilm's; the camera's own sensor colours stay Sony's.

Kodak: LUTs baked by spektrafilm (github.com/andreavolpato/spektrafilm, a simulation from Kodak's data sheets) for S-Log3 / S-Gamut3.Cine. Here only the log curve changes.
The Kodak results are "film modeling powered by spektrafilm", licence CC BY-SA 4.0.

usage: film_luts.py <Fujifilm's package.zip, or the folder with spektrafilm's bundles> <folder> [S-Gamut3.Cine | S-Gamut]      the camera's Color Mode, S-Gamut3.Cine when left out
"""
import glob
import os
import sys
import tempfile
import zipfile

import numpy as np

import look

NAMES = {"PROVIA": "Provia", "Velvia": "Velvia", "ASTIA": "Astia", "CLASSIC-CHROME": "Classic Chrome", "REALA-ACE": "Reala Ace", "PRO-Neg.Std": "Pro Neg Std", "CLASSIC-Neg.": "Classic Neg",
         "ETERNA": "Eterna", "ETERNA-BB": "Eterna Bleach", "ACROS": "Acros"}
# x and y of red, green, blue. All with the same white, D65.
GAMUT = {"S-Gamut3.Cine": ((.766, .275), (.225, .8), (.089, -.087)), "S-Gamut": ((.73, .28), (.14, .855), (.1, -.05)), "F-Gamut C": ((.7347, .2653), (.0263, .9737), (.1173, -.0224))}
SOURCE = {"Fuji": "Fujifilm's F-Log2 C LUT", "Kodak": "a spektrafilm LUT (Andrea Volpato), CC BY-SA 4.0"}
KODAK = {"portra160": "Portra 160", "portra400": "Portra 400", "portra800": "Portra 800", "gold200": "Gold 200", "ultramax400": "Ultramax 400", "ektar100": "Ektar 100", "kodachrome64": "Kodachrome 64",
         "ektachrome100": "Ektachrome 100", "vision350d": "Vision3 50D", "vision3250d": "Vision3 250D", "vision3500t": "Vision3 500T"}
SIZE = 33


def to_xyz(name):
    p = np.array([[x / y, 1, (1 - x - y) / y] for x, y in GAMUT[name]]).T
    return p * np.linalg.solve(p, [.3127 / .329, 1, (1 - .3127 - .329) / .329])


def flog2c(light):
    """Fujifilm's F-Log2 C data sheet 1.0. light: 0.18 is middle grey."""
    return np.where(light >= .000889, .245281 * np.log10(np.maximum(5.555556 * light + .064829, 1e-9)) + .384316, 8.799461 * light + .092864)


def slog3(light):
    """Sony's S-Log3."""
    return np.where(light >= .01125, (420 + np.log10(np.maximum(light + .01, 1e-9) / .19) * 261.5) / 1023, (light * (171.2102946929 - 95) / .01125 + 95) / 1023)


def scene(code):
    """S-Log2 values as light, 0.18 is middle grey (Sony: code 347 of 1023)."""
    return look.light_of(code) * .9 * 219 / 155


def convert(code, cube, camera, maker="Fuji"):
    matrix = np.linalg.solve(to_xyz("F-Gamut C" if maker == "Fuji" else "S-Gamut3.Cine"), to_xyz(camera))
    return np.clip(look.through(cube, np.clip((flog2c if maker == "Fuji" else slog3)(scene(code) @ matrix.T), 0, 1)), 0, 1)


def sources(package, folder):
    """(maker, name, LUT) of everything in the package."""
    for path in sorted(glob.glob(os.path.join(package, "*slog3cine*", "*.cube"))):
        name = KODAK.get(os.path.basename(path).split("_")[2])
        if name:
            yield "Kodak", name, look.read_cube(path)
    if os.path.isdir(package):
        return
    with zipfile.ZipFile(package) as z:
        for n in z.namelist():
            base = os.path.basename(n)
            sim = base.removeprefix("FLog2C_to_").split("_65grid")[0]
            if base.startswith("FLog2C_to_") and "_65grid" in base and sim in NAMES:
                path = os.path.join(folder, "source.cube")
                with open(path, "wb") as f:
                    f.write(z.read(n))
                yield "Fuji", NAMES[sim], look.read_cube(path)


if __name__ == "__main__":
    package, target, camera = sys.argv[1], sys.argv[2], (sys.argv[3:] or ["S-Gamut3.Cine"])[0]
    steps = np.linspace(0, 1, SIZE)
    grid = np.stack(np.meshgrid(steps, steps, steps, indexing="ij"), -1).reshape(-1, 3)[:, ::-1]      # red changes fastest
    with tempfile.TemporaryDirectory() as work:
        for maker, name, cube in sources(package, work):
            with open(os.path.join(target, f"{maker} {name}.cube"), "w") as f:
                f.write(f'TITLE "{maker} {name}"\n# {camera} / S-Log2 to BT.709, made by film_luts.py from {SOURCE[maker]}\nLUT_3D_SIZE {SIZE}\n')
                np.savetxt(f, convert(grid, cube, camera, maker), "%.6f")
            print("made:", maker, name)
