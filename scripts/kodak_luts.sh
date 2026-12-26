#!/usr/bin/env bash
# Makes the Kodak film looks in luts/ with spektrafilm (github.com/andreavolpato/spektrafilm, GPL-3.0; its LUTs are CC BY-SA 4.0), a simulation from Kodak's data sheets.
# Everything runs in a container without network, removed at the end. Needs about 2 GB of free disk for the build. The camera must be on S-Log2 / S-Gamut3.Cine.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
work=$(mktemp -d); trap 'rm -rf "$work"; docker image rm -f muse-kodak-luts >/dev/null 2>&1 || true' EXIT
mkdir "$work/src" "$work/out"
curl -fsSL https://codeload.github.com/andreavolpato/spektrafilm/tar.gz/3bb2c2d2801ff68b92019cf1dbcbb133d60832bc | tar xz -C "$work/src" --strip 1
cat > "$work/slides.py" <<'P'
# Slide films are looked at directly, not printed: the same command with the simulator's own scan_film switched on.
import sys
import spektrafilm.runtime.params_builder as pb
old = pb.init_params
def init(*a, **k):
    p = old(*a, **k)
    p.io.scan_film = True
    return p
pb.init_params = init
from spektrafilm_lut_creator.cli import main
sys.exit(main(sys.argv[1:]))
P
cat > "$work/Dockerfile" <<'D'
FROM python:3.13-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libgomp1 libgl1 libglib2.0-0 libfftw3-bin >/dev/null && rm -rf /var/lib/apt/lists/*
RUN pip install -q --no-cache-dir "numpy~=2.4" "scipy~=1.17" "colour-science~=0.4.6" "scikit-image~=0.26" "matplotlib~=3.10" "opt-einsum~=3.4.0" "numba~=0.64" "OpenImageIO~=3.1.11" "pyfftw~=0.15.0" "rawpy~=0.26.1" "exiv2~=0.18.1" "lensfunpy~=1.18.0" "Pillow~=12.1" "markdown~=3.7"
COPY src /sf
RUN pip install -q --no-cache-dir --no-deps /sf
COPY slides.py /slides.py
D
docker build -q -t muse-kodak-luts "$work" >/dev/null
bake() {  # command, film, print
  docker run --rm -u "$(id -u):$(id -g)" --network none -e HOME=/tmp -e NUMBA_CACHE_DIR=/tmp -e MPLCONFIGDIR=/tmp -e NUMBA_NUM_THREADS=4 -v "$work/out:/out" muse-kodak-luts \
    $1 build --film "kodak_$2" --print "kodak_$3" --input slog3cine --output Rec.709 --topology 1lut --resolution 65 --out /out >/dev/null; }
for f in portra_160 portra_400 portra_800 gold_200 ultramax_400 ektar_100; do bake spektrafilm-lut $f portra_endura; done
for f in vision3_50d vision3_250d vision3_500t; do bake spektrafilm-lut $f 2383; done            # cinema negative on cinema print film
for f in kodachrome_64 ektachrome_100; do bake "python3 /slides.py" $f portra_endura; done       # the print is not used
docker run --rm -u "$(id -u):$(id -g)" --network none -v "$PWD/scripts:/work/scripts:ro" -v "$PWD/luts:/luts" -v "$work/out:/in:ro" --entrypoint python3 muse-room-audio:local \
  -B /work/scripts/film_luts.py /in /luts
