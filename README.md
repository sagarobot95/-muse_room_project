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
| `./muse_room.sh app` | Open the studio page as an app, in a window of its own (also in the start menu) |
| `./muse_room.sh ui` | Open the studio page with its six windows (setup, film and light, record, mixing, spatial, export), http://127.0.0.1:8770. The legacy page is on http://127.0.0.1:8770/legacy. Without the dock only the pages run |
| `./muse_room.sh levels` | Show the level of every X8 input for 10 seconds |
| `./muse_room.sh guitar acoustic\|marshall\|both` | Choose which guitars are in the mix; the other is muted |
| `./muse_room.sh drums on\|off\|up\|down` | Put the EP-133 (USB, firmware 2.5 or later) in the mix, mute it, or change its level by 2 dB |
| `./muse_room.sh record [name]` / `record stop` | Record a take into `recordings/`, every input separately plus the mix |
| `./muse_room.sh play [take]` | Play the latest take, or the one named, in the laptop headphones |
| `./muse_room.sh test` | Measure the vocal and guitar chains with test signals (cuts live sound for about 20 s) |
| `./muse_room.sh carla` | Open an empty Carla window |
| `./muse_room.sh build` | Rebuild after changing a Dockerfile |

Turn off auto-start: `systemctl --user disable --now muse-room.service muse-room-login.service`

## Desktop app
**Muse Room** in the start menu opens the studio page in a window of its own, with its own icon, and starts what it needs first. It is the same page as in the browser,
shown by Chrome or Chromium without tabs (without either, your browser opens). `setup.sh` installs it; by itself: `./app/install.sh`, remove with `--remove`.
Right-click its icon to pin it to the dock.

**DARK MODE / LIGHT MODE**, next to MENU, changes the page. The studio remembers it, so the app, the browser and the widget look the same.

## Widget
The Muse Room logo in the GNOME top bar has a lamp: grey = off, orange = listening only, green = studio running, red with a clock = recording. A click opens the status panel:
voice, electric, acoustic, beats, mixer, camera, remote and key light, each with a green (ready), orange (muted, asleep or off) or grey (not connected) lamp. Its keys open the app,
load or unload Hambe's model, and quit the studio (during a take: second click, the take is saved first).

The same panel lies on the desktop as a card, under your windows. DESKTOP CARD moves it to the next corner, or switches it off.

`setup.sh` installs it; by itself: `./widget/install.sh`, remove with `--remove`. It appears after you log out and in. Made for GNOME 46.
(On X11 with a display scale such as 150 %, do not reload the desktop with Alt+F2, `r`: GNOME can then show everything twice as big. Setting the scale to 100 % and back in Settings > Displays repairs that.)

## Talk to Hambe about the mix

The control page has a chat. Say what you hear ("the guitar is too quiet while I sing"), and Hambe changes the open remix. Every change has an Undo
button, takes are never changed or deleted, and changes to the live sound wait for your click.

Hambe leads three experts and picks the right one for each message: a sound engineer (recording and mixing), a lighting assistant and a videographer. For a whole look, light and
video work together. Hambe runs on this laptop; when a message is clear by itself, Laya, a small decision model of `~/hambe`, picks the expert in half a second and Hambe is skipped. The experts run on Claude and agy, through the subscription logins of `~/hambe` (never a paid API); `config/team.json` says which model does what,
with the local model as the last resort. For a studio without cloud, put only `["local"]` there.
**What leaves the laptop:** your messages, settings, take names and measurements. Never sound or camera pictures.
**What they learn** stays in `memory/` (not in git): `sound.md`, `light.md` and `video.md` list your preferences, which you can edit; say "from now on ..." or "forget ..." in the chat. `journal.jsonl` keeps
every job as a chat with its tools, and whether you undid it, for training a local model later.

- The chat worker is `scripts/hambe.py` (container `muse-room-hambe`). The guides of Hambe and the experts are in `config/agents/`.
- `scripts/experts.py` asks Claude and agy. It runs on the laptop itself, because the logins are there. `./muse_room.sh experts on|off`
- The language model is the one part that is not in Docker: [colibri](https://github.com/JustVugg/colibri) in `~/colibri` (or `HAMBE_COLIBRI_DIR`), serving
  on 127.0.0.1:8000, set up once with its own `coli setup`. `muse_room.sh start` and `ui` start it when it is not running. Without it only the chat is off.
- After changing the guide or the model, run the exam: `docker compose exec -T hambe python3 /work/scripts/test_hambe.py`

## Microphones

The voice can be the SM7dB on the X8 or a DJI wireless microphone, whose receiver is connected over USB. A second singer can have another one.
Choose them on the page: Setup, Voices. The choice is kept in `config/mics.json` (not in the repo).

- Every singer has one microphone and one mono track (`dry_dji1`, `dry_dji2`). One singer with one DJI microphone works in any setting of the receiver.
- Two singers with a DJI microphone each: set the receiver to **S**. DJI calls it stereo, but it only means that microphone 1 comes on the left channel and 2 on the right,
  which are then two mono tracks. In **M** the receiver mixes both into one, and they cannot be told apart any more.
- On the page: click a microphone in the setup window to use it as the main voice, click it again to mute it. Right-click: main or second voice, mute, solo, tune.
- A muted voice leaves the headphones and the mix. Its own track goes on, with its reverb, so a remix can bring it back.
- **Match** makes a DJI microphone sound closer to the SM7dB: wear it, press the button and sing for 20 seconds, best into the SM7dB at the same time.
  Otherwise the newest take with the SM7dB is the example. The matching comes before the voice chain, so all microphones then get the same gate, EQ, compressor and reverb.
  Tone and loudness get close. How much of the room a microphone hears stays different.
- A take keeps the untouched DJI tracks (`dry_dji1`, `dry_dji2`), and the second voice as its own track for remixes and 3D.
- With only DJI microphones the X8 may be missing. Then no guitars are recorded.

## Tune mode: a sound for each singer and instrument

Setup, Singers and instruments, TUNE (or right-click the microphone, the amp or the guitar). It listens for 35 seconds: 5 of silence, 20 normal, 10 of the
loudest part. Then compare before and after in the headphones, move warmth, clarity, reverb and level (or tell Hambe "less sharp"), and save it with a name.

- A singer keeps their own voice and gets your reverb and your loudness. Gate, low cut, tone, compressor and level are worked out from the recording, always in the same way.
- A guitar only gets a gentle tone, at most 3 dB away from yours, and the same loudness.
- Choose a saved one for each voice and guitar in Setup. YOU is your own approved sound: tunings are laid over it and never change it.
- Saved tunings and their recordings are in `config/tunes/`, on this laptop only. ADJUST opens one again without the singer. Each take keeps the settings it was made with.

## The page with six windows

It is in `ui_v2/`, plain HTML, CSS and JavaScript without a build step. `adapters/` holds all talk with the studio, one file each for sound, camera, light and chat; `BACKEND_INTEGRATION.md` explains it.
Try it without any device: http://127.0.0.1:8770/?mock=1. Test the server side: `docker compose exec -T ui python3 /work/scripts/test_ui.py`

## Lights

With a light hub (project `studio_light_hub`) on your home network, the control page shows a card for the key light, and Hambe can change it from the chat
("light a bit warmer"). Copy `.env.example` to `.env`, enter the hub's address, then run `docker compose up -d --no-deps ui`. Without a hub, skip this: the card stays hidden.
**Background lights:** name lamp groups of the hub in `MUSE_BG_LIGHTS` in `.env`. Each gets its own switch and sliders (brightness, warm to cold) and Hambe understands "dim the background lights". No other lamp can be changed from here.
Test without touching the light: `docker compose exec -T ui python3 /work/scripts/test_light.py`

## Camera with LUTs

With an Elgato Cam Link 4K (tested with a Sony a7C), the control page has a Camera card with a live picture, also at http://127.0.0.1:8771. Put 3D LUTs (`.cube`) for your
camera's S-Log2 / S-Gamut3.Cine picture in `luts/`; git ignores them. A name ending in `Leg` or `Legacy` counts as the version for older Sony cameras. Sliders for exposure, contrast, highlights, shadows, faded blacks, saturation and warmth work with or without a LUT.
Fujifilm's film simulations (Provia, Velvia, Astia, Classic Chrome, Classic Neg, Reala Ace, Pro Neg Std, Eterna, Eterna Bleach, Acros): download the GFX ETERNA 55 package from
https://www.fujifilm-x.com/en-us/support/download/lut/ into an empty folder, then turn it into S-Log2 looks:
`docker run --rm -u $(id -u):$(id -g) --network none -v "$PWD/scripts:/work/scripts:ro" -v "$PWD/luts:/luts" -v /path/to/folder:/in:ro --entrypoint python3 muse-room-audio:local -B /work/scripts/film_luts.py /in/gfx-eterna-55-3d-lut-v110.zip /luts`
They expect Color Mode S-Gamut3.Cine on the camera; for S-Gamut add `S-Gamut` at the end. Files starting with `Fuji ` or `Kodak ` get their own row on the page.
Kodak looks (Portra 160/400/800, Gold 200, Ultramax 400, Ektar 100, Kodachrome 64, Ektachrome 100, Vision3 50D/250D/500T): `./scripts/kodak_luts.sh`. Film modeling powered by [spektrafilm](https://github.com/andreavolpato/spektrafilm); its LUTs are CC BY-SA 4.0.
Hambe can change all of this from the chat, and looks at the picture when you ask for a style (only measurements go to Claude or agy, the picture itself stays here) ("give me the joseph solomon look", described in `config/agents/style.md`). Only the view changes: nothing is recorded yet.
Test: `docker compose exec -T camera python3 /work/scripts/test_camera.py --live` (without `--live` when no camera is connected).

## What is where
| Path | Contents |
|---|---|
| `PROGRESS.md` | Decisions, verified facts, wiring, open questions, log |
| `compose.yaml`, `docker/` | Containers |
| `app/`, `widget/` | Start menu entry of the app; top bar and desktop widget |
| `.env` | Settings of this laptop, from `.env.example`. Not in git |
| `luts/` | Your LUTs. Not in git |
| `config/` | Sound settings. Edits to `vocal.json` and `guitar.json` apply live |
| `scripts/` | Code that runs inside the containers |
| `carla/` | Carla mixer projects |
| `systemd/` | Templates for dock auto-start |
| `recordings/` | Takes. **Not in git: back these up separately** |

## Not in this repo
Recordings, the design document (Google Docs), the Hambe assistant (separate project), passwords and API tokens,
and settings stored on the X8, Quad Cortex, camera and light.

## Talk mode

TALK MODE in the record window takes the reverb off both voices, in the headphones, the takes and the calls. It can be switched during a take. A take keeps what was heard: the reverb cannot be added later. Your voice settings are not changed.

## Video of a take

While the camera is on, every take also gets its picture: the camera's own pictures in 1080p, without a look, about 1.6 GB a minute. In the export window you see it in step with the sound. **MP4** is a finished video with the look and the framing of that
moment (also upright, 1080x1920), **MOV** has the untouched pictures and sound for an editing program. Trims and cuts apply to the picture too. If the lips move after the voice, move PICTURE EARLIER to the right; new takes use the same value.

To delete a take, right-click it in the export window, or choose it and press the Delete key. After one question its sound, picture and exported copies are gone from `recordings/` for good. Mixes saved from it stay, but cannot be mixed again.

Clap once in every take, with both hands in the picture; the record window reminds you. All microphones and instruments run on one clock, so this one correction fits them all. The camera's own microphone is recorded too (`camera.wav`, never in the mix). Once you
have set PICTURE EARLIER on one take that has it, later takes find their delay from that sound by themselves, also without a clap, as long as the camera could hear a voice or an instrument in the room.

## Bluetooth remote

An Ulanzi AS006 camera remote works as a remote control of the studio, also when no page is open:

| Button | What it does |
|---|---|
| Rec | Starts a take, stops it. A press in the first 1.5 seconds of a take is ignored, so a double press cannot end it |
| Shutter | Marks this moment of the take |
| AF | Plays or pauses the open take, or the last one |
| T, W | Key light up and down, hold to go on. W switches it off at the end, T on again. Never another lamp |

To pair it: Setup, "Bluetooth remote", PAIR, then hold the pairing button on the remote until its light changes. Do not use the laptop's Bluetooth settings: there it is only a phone remote with one button.
Do not forget it there either: that deletes the pairing. After sleeping or switching it on, press a button and give it a few seconds.
The laptop looks like a Sony camera to it (`scripts/remote.py`), so other remotes for Sony cameras may work too (untested). It needs the laptop's Bluetooth and `./muse_room.sh build` once.
Its container runs without Docker's AppArmor profile, which forbids talking to Bluetooth; it has no other rights and runs as your user.

## iPhone as the camera
An iPhone can be the camera instead of the Cam Link, with its USB cable and the free app **Blackmagic Camera** on the phone. The app streams to the laptop (SRT, 1080p, 30 pictures a second in our test).

Once: `./muse_room.sh iphone setup`. It makes a network for the cable that is never used for the internet, and offers the settings file for the app:
1. On the iPhone switch on Personal Hotspot, connect the cable, and open http://172.20.10.14:9711 in Safari. It downloads `muse-room.xml`.
2. In Blackmagic Camera: Settings, Live Stream, Platform, Import Stream Settings. Choose the file, then the platform "Muse Room".

After that: Personal Hotspot on, cable in, start the live stream in the app. The phone goes before the Cam Link while it streams. Stop the stream, and the Cam Link is used again.

- The delay between picture and sound is set apart from the Cam Link's: set it once with a clap in the export window. Until then it is a guess of 200 ms.
- The film looks and the EXPOSURE and WARMTH controls are made for S-Log2 of a Sony camera. On a normal picture of the iPhone they look too strong.
- The stream is not encrypted. The laptop only accepts it from the iPhone at the other end of the cable (`scripts/phone.py`).

## Call mode

CALL in the record window makes the studio a microphone and a camera called **Muse Room**, for Zoom, Meet, OBS and other apps on this laptop. VOICE ONLY sends the clean voice, FULL MIX everything. The sound is held back (SOUND LATER) so that it fits the picture.
Without the studio camera, use the laptop's webcam in the app together with the Muse Room microphone.

The camera needs the driver `v4l2loopback` (Ubuntu brings it along), once:

```
echo 'options v4l2loopback video_nr=20 card_label="Muse Room" exclusive_caps=1' | sudo tee /etc/modprobe.d/muse-room.conf
echo v4l2loopback | sudo tee /etc/modules-load.d/muse-room.conf
sudo modprobe v4l2loopback
```

To hear only the call, press MUTE MONITOR in the bottom row of any window: your own live sound leaves the headphones, the others still hear you.

The camera appears in the apps while call mode is on and the studio camera gives a picture.
