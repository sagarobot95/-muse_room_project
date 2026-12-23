# muse_room_project: progress and handoff

Read this first. It is the working record for anyone (person, Claude or local LLM) picking up a task.
Design source: Google Doc "muse_room_project: Smart Home Studio Architecture & 6-Phase Build Plan"
in the user's Google Drive (link left out because this repo is public).
Where this file and the Google Doc disagree, this file wins. Do not edit the Google Doc unless asked.

## Rules for updating
- Mark something DONE only after its check has been run, and record the command and result.
- Label anything untested as PROPOSED or UNVERIFIED.
- Add a dated line to the log at the bottom for every change.
- This repo is PUBLIC. Never commit recordings, tokens, `.env` files, private links, or hardware serials/addresses.
- Commit and push only when the user asks.

## Status
Current stage: Phase 1 started. The audio container and dock service work; channel strips are next.

| Phase | Scope | Status |
|---|---|---|
| 1 | X8 inputs, PipeWire, Carla channel strips, headphones | In progress |
| 2 | IEM 3D audio, Qwen3 MCP bridge | Not started |
| 3 | 4K S-Log2 capture, LUT preview, exports | Blocked: no capture card |
| 4 | Molus G60 Bluetooth control | Not started |
| 5 | Dashboard, dock auto-start | Not started |
| 6 | YouTube / Instagram drafts | Not started |

## Confirmed by the user (2026-12-23)
- Owns everything in the plan except the HDMI capture card and the ADAM D3V monitors.
- Monitoring is therefore headphones only. No speaker auto-mute needed for now.
- The dock is for home studio use only, so docking can safely trigger studio mode.
- The AT2020 will hang close to the speaker of the Marshall Origin 50C combo.
- Quad Cortex (QC): input 1 = electric guitar (always). A dry preset sends input 1, no effects, to Out 3 -> Marshall input.
- Acoustic guitar is assumed to be QC input 2 (user wrote "output 3"; confirm).
- Amp will be loud; some bleed into the vocal mic is accepted. Vocal mic will be placed away from the amp.
- X8 is powered by the USB-C cable from the dock.
- EP-133 splitter cable not owned yet; expected 2026-12-24.
- Task handoff goes to Google Antigravity (user's subscription).
- The studio agent will be Hambe, the user's own local assistant in `~/hambe` (Qwen4 through Colibri), not Qwen3/llama-server.
- Everything is installed in Docker only. Never apt/pip install on the laptop itself for this project.

## How to run it
- `./muse_room.sh start|stop|status|logs|carla|build` (`carla` opens the Carla window from the container).
- New laptop: follow `README.md`, then run `./setup.sh`.
- `docker/audio/Dockerfile` is the audio image (Carla, LSP/x42/ZAM/Dragonfly plugins, IEM, ffmpeg). `compose.yaml` runs it.
- `scripts/audio_boot.py` keeps the X8 on its 8-channel Pro Audio profile. Takes go in `recordings/`, Carla projects in `carla/`.
- Host footprint: Docker images, plus `muse-room.service` and its enable link in `~/.config/systemd/user`, both written by
  `setup.sh` from `systemd/muse-room.service.in`. No sudo, no udev rules.
- Auto-start: the user service follows the dock's Ethernet adapter, which `setup.sh` detects. It runs only while the user is logged in.
- Remove auto-start: `systemctl --user disable --now muse-room.service`.

## Verified facts
### Laptop
- Ubuntu 24.04.5, kernel 7.0.0-44, RTX 5070 Ti Laptop 12 GB, 30 GiB RAM, PipeWire 1.0.5.
- Not installed on the host, and should stay that way: carla, ffmpeg, llama-server, v4l2-ctl, pipewire-jack, IEM plugins.
- Ubuntu's IEM package is VST2 (`iem-plugin-suite-vst`), not LV2. Carla can host VST2.
- User is not in the `audio` group and the shell's realtime priority limit is 0; rtkit is installed.

### Dock: Dell WD19 (USB-C, not Thunderbolt)
- Identified by fwupd and ALSA. Dock USB IDs: `413c:b06e` and `413c:b06f`.
- USB 3 side is on bus 2 at 10 Gb/s; USB 2 side is on bus 3. A USB 2 audio device and a USB 3
  capture card therefore land on separate buses even through the same dock.
- The dock has its own sound card (ALSA "WD19 Dock"). Do not let it become the default device.

### Tascam Portacapture X8 (from its reference manual)
- EXT IN and inputs 5/6 CANNOT be used at the same time. The Google Doc's wiring is wrong here.
- USB 1-2 = stereo mix, 3-4 = inputs 1-2, 5-6 = inputs 3-4, 7-8 = inputs 5-6 or EXT IN.
- USB 3-8 are pre-fader and unaffected by the X8's EQ, low cut, gate or compressor. Gain does affect them.
- With a microSD card loaded, USB audio needs record standby and matching sample rates.
  Without a card, the X8 follows the computer's sample rate.
- Needs 5 V at 1.5 A or more, from a USB-C port. With less it enters POWER SAVE MODE, and phantom power on several
  inputs could switch it off. UNVERIFIED on this dock: test with +48 V on inputs 3 and 4 before relying on it.
- Tested 2026-12-23 through the dock's USB-C port: ALSA card `X8`, USB ID `0644:8074`, 8 in / 2 out at 44.1, 48 and 96 kHz,
  24-bit or 32-bit float. `arecord -D hw:CARD=X8,DEV=0 -f FLOAT_LE -c 8 -r 48000 -d 20` captured all 960000 frames
  with no overrun, and signal on every channel. The mapping of jacks to channels has not been tested by ear.
- PipeWire Pro Audio profile gives all 8 channels. Source node: `alsa_input.usb-TASCAM_Portacapture_X8-01.pro-input-0`.
  Side effect seen: the X8 became the default sound output and input for the desktop.

### Other
- Molus G60: https://github.com/aaditagrawal/zhiyun-light-control reports working Linux BLE control. Not tested here.
- Instagram draft via WhatsApp to Meta Muse: UNVERIFIED. Needs a manual fallback.

## PROPOSED X8 wiring (not yet tested)
| X8 jack | Source | USB channel |
|---|---|---|
| 1 and 2 (3.5 mm, XY mics removed, plug-in power off) | EP-133, via stereo 3.5 mm to two mono 3.5 mm cable | 3, 4 |
| 3 (XLR, mic, +48 V) | SM7dB | 5 |
| 4 (XLR, mic, +48 V) | AT2020 on the Marshall | 6 |
| 5 and 6 (TRS, line) | Quad Cortex Out 1/2 | 7, 8 |

Inputs 1/2 are mic-level (max +1 dBV). Start with the EP-133 volume low and check for clipping.

## Open questions
1. Is the acoustic guitar on QC input 2?
2. Does the X8 stay out of POWER SAVE MODE with +48 V on inputs 3 and 4?

## Design gaps to settle later
- What starts, stops and saves a take, and how audio and video are aligned.
- Where tempo comes from for synced delays (EP-133 MIDI clock is a candidate).
- True-peak limiter before the -14 LUFS export.
- Hambe's Qwen4-35B exceeds 12 GB VRAM. Test it alongside live audio and video.
- PipeWire's buffer is 1024 samples (about 21 ms). Lower it if live effects are monitored through the laptop.
- Capture card must do 4K30 in NV12 (about 3.0 Gb/s). YUY2 needs about 4.0 Gb/s, too much for a 5 Gb/s USB port.

## Log
- 2026-12-23: Plan reviewed, X8 input conflict found, dock identified as WD19, this file created.
- 2026-12-23: X8 connected through the dock; 8-channel float capture passed. QC/Marshall routing and power choice recorded.
- 2026-12-23: Built `muse-room-audio:local`. Service start to healthy in about 6 s; container has realtime priority; 10 s 8-channel
  float recording inside the container worked; Carla window opened and connected to PipeWire. It logs one `newFrames > 0`
  assertion at startup, effect unknown. Physical dock unplug/replug NOT yet tested.
- 2026-12-23: Added README.md and setup.sh so the project can move to another laptop. Repo published on GitHub.
