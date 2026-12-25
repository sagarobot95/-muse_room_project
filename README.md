# muse_room_project

A home studio that records, mixes, lights, films and stages cover songs from one take.
Everything runs in Docker, so the laptop's own libraries are left alone.

**Current state and next steps are in [PROGRESS.md](PROGRESS.md).** Read that before working on anything.

## Set up on a new laptop
You need Ubuntu 24.04 desktop (other PipeWire distributions may work but are untested), the Dell WD19 dock and the Tascam Portacapture X8.

1. Install [Docker Engine with the Compose plugin](https://docs.docker.com/engine/install/ubuntu/).
2. Let your user run Docker, then log out and back in: `sudo usermod -aG docker $USER`
3. For later phases that use the GPU, also install the NVIDIA driver and the
   [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
   Phase 1 does not need them.
4. Connect the dock and the X8, then run:

```sh
git clone https://github.com/sagarobot95/-muse_room_project.git muse_room_project
cd muse_room_project
./setup.sh
./muse_room.sh start
```

`./setup.sh --check` only checks the requirements. If you move the folder or change docks, run `./setup.sh` again.

## Daily use
The studio starts when the dock is connected and stops when it is unplugged, while you are logged in.

| Command | What it does |
|---|---|
| `./muse_room.sh start` / `stop` | Start or stop by hand |
| `./muse_room.sh quit` | Like `stop`, also when the dock started it (what the widget's Quit does) |
| `./muse_room.sh hambe on\|off` | Load or unload Hambe's language model (about 17 GB of RAM, 10 GB of GPU memory) |
| `./muse_room.sh status` / `logs` | See whether it is healthy, and recent messages |
| `./muse_room.sh ui` | Open the control page, http://127.0.0.1:8770: record, takes, remix, 3D mix, share, meters. Without the dock it starts the page only |
| `./muse_room.sh levels` | Show the level of every X8 input for 10 seconds |
| `./muse_room.sh guitar acoustic\|marshall\|both` | Choose which guitars are in the mix; the other is muted |
| `./muse_room.sh drums on\|off\|up\|down` | Put the EP-133 (USB, firmware 2.5 or later) in the mix, mute it, or change its level by 2 dB |
| `./muse_room.sh record [name]` / `record stop` | Record a take into `recordings/`, every input separately plus the mix |
| `./muse_room.sh play [take]` | Play the latest take, or the one named, in the laptop headphones |
| `./muse_room.sh test` | Measure the vocal and guitar chains with test signals (cuts live sound for about 20 s) |
| `./muse_room.sh carla` | Open an empty Carla window |
| `./muse_room.sh build` | Rebuild after changing a Dockerfile |

Turn off auto-start: `systemctl --user disable --now muse-room.service muse-room-login.service`

## Top bar widget

A microphone in the GNOME top bar: grey = off, orange = control page only, green = studio running, red with a clock = recording. Its menu opens the control
page, loads or unloads Hambe's model, and quits the studio (during a take: second click, the take is saved first). `setup.sh` installs it; by itself:
`./widget/install.sh`, remove with `--remove`. After installing press Alt+F2, type `r`, Enter (Wayland: log out and in). Made for GNOME 46.

## Talk to Hambe about the mix

The control page has a chat. Say what you hear ("the guitar is too quiet while I sing"), and Hambe changes the open remix. Every change has an Undo
button, takes are never changed or deleted, and changes to the live sound wait for your click. Everything runs on this laptop.

- The chat worker is `scripts/hambe.py` (container `muse-room-hambe`). What Hambe knows about mixing and your taste is in `config/hambe_mixing.md`.
- The language model is the one part that is not in Docker: [colibri](https://github.com/JustVugg/colibri) in `~/colibri` (or `HAMBE_COLIBRI_DIR`), serving
  on 127.0.0.1:8000, set up once with its own `coli setup`. `muse_room.sh start` and `ui` start it when it is not running. Without it only the chat is off.
- After changing the guide or the model, run the exam: `docker compose exec -T hambe python3 /work/scripts/test_hambe.py`

## What is where
| Path | Contents |
|---|---|
| `PROGRESS.md` | Decisions, verified facts, wiring, open questions, log |
| `compose.yaml`, `docker/` | Containers |
| `widget/` | Top bar widget |
| `config/` | Sound settings. Edits to `vocal.json` and `guitar.json` apply live |
| `scripts/` | Code that runs inside the containers |
| `carla/` | Carla mixer projects |
| `systemd/` | Templates for dock auto-start |
| `recordings/` | Takes. **Not in git: back these up separately** |

## Not in this repo
Recordings, the design document (Google Docs), the Hambe assistant (separate project), passwords and API tokens,
and settings stored on the X8, Quad Cortex, camera and light.
