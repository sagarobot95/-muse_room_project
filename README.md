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

## What is where
| Path | Contents |
|---|---|
| `PROGRESS.md` | Decisions, verified facts, wiring, open questions, log |
| `compose.yaml`, `docker/` | Containers |
| `config/` | Sound settings. Edits to `vocal.json` and `guitar.json` apply live |
| `scripts/` | Code that runs inside the containers |
| `carla/` | Carla mixer projects |
| `systemd/` | Templates for dock auto-start |
| `recordings/` | Takes. **Not in git: back these up separately** |

## Not in this repo
Recordings, the design document (Google Docs), the Hambe assistant (separate project), passwords and API tokens,
and settings stored on the X8, Quad Cortex, camera and light.
