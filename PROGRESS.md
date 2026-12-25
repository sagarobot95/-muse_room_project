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
Current stage: Phase 1 nearly done. Built and working: vocal chain, guitar mix, USB drums, recorder, control page with player.
Phase 1, left to do:
1. Real auto-start test: plug the dock back in, and a login with the dock connected. (Real undocking 2026-12-24 23:21: clean stop.)
2. TODO, postponed by the user: recheck the electric mix through the Marshall with the Hologram on. Waiting for the Hologram's power supply.
   Record a take with electric, drums and singing then: the only take left (222806) has no real electric guitar on it.
3. Adaptive guitar low cut from the plan (100 -> 115 Hz while drums play): not built. Ask the user whether they want it.
4. DONE: block size 512 against the rare dropouts (see log).
5. By hand: unplug the headphones during playback; 10+ minutes with +48 V on inputs 3 and 4; one full-length song (the user
   counts the 222806 take, 1:47).

| Phase | Scope | Status |
|---|---|---|
| 1 | X8 inputs, PipeWire, Carla channel strips, headphones | In progress |
| 2 | IEM 3D audio, Qwen3 MCP bridge | In progress: 3D mix of recorded takes built, not yet judged by ear. Agent control not started |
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
- X8 gain on inputs 3 and 4 stays as set: both reach about 0 dB on the loudest singing and hardest strum.
- Headphones: X8 jack for a signal check before recording (usually not worn while recording), laptop jack for mixing.
- X8 inputs 5/6 come from the QC and carry the acoustic guitar.
- EP-133 splitter cable not owned yet; expected 2026-12-24.
- Task handoff goes to Google Antigravity (user's subscription).
- The studio agent will be Hambe, the user's own local assistant in `~/hambe` (Qwen4 through Colibri), not Qwen3/llama-server.
- Everything is installed in Docker only. Never apt/pip install on the laptop itself for this project.

## How to run it
- `./muse_room.sh start|stop|status|logs|levels|guitar|drums|record|play|test|carla|build`. `levels` shows every X8 input for 10 s.
  `guitar acoustic|marshall|both` mutes the guitar not in use. `test` measures both chains with test signals (cuts the live
  sound for about 20 s, so never during a take). `carla` opens an empty Carla window from the container; the vocal chain does not appear in it.
- New laptop: follow `README.md`, then run `./setup.sh`.
- `docker/audio/Dockerfile` is the audio image (Carla, LSP/x42/ZAM/Dragonfly plugins, IEM, ffmpeg). `compose.yaml` runs it.
- `scripts/audio_boot.py` keeps the X8 on its 8-channel Pro Audio profile. Takes go in `recordings/`, Carla projects in `carla/`.
- `config/vocal.json` holds all vocal chain settings. Saved changes apply live; a broken file is ignored and logged.
- `scripts/vocal_chain.py` hosts the chain with Carla's engine: X8 input 3 -> gate -> EQ -> compressor -> `muse_vocal_bus`, with
  ducked plate reverb and filtered delay added. `scripts/pw.py` has shared PipeWire helpers.
- The vocal bus plays in the laptop headphone jack only while headphones are detected there (`"headphones": "laptop"`), checked
  every second. Never send it to the laptop speakers (feedback).
- `trim` in `config/vocal.json` is -12 dB because the user keeps the X8 gain peaking near 0 dBFS. Do not ask to change that gain.
- Host footprint: Docker images, plus `muse-room.service`, `muse-room-login.service` and their enable links in `~/.config/systemd/user`, both written by
  `setup.sh` from the templates in `systemd/`, and the top bar widget (`~/.local/share/gnome-shell/extensions/muse-room@local`, source in `widget/`). No sudo, no udev rules.
- Auto-start: the user service follows the dock's Ethernet adapter, which `setup.sh` detects. It runs only while the user is logged in.
- `muse-room-login.service` covers logging in with the dock already connected, which systemd's device trigger misses.
- Remove auto-start: `systemctl --user disable --now muse-room.service muse-room-login.service`.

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

SUPERSEDED: the EP-133 now comes in over USB, so inputs 1/2 are free. Inputs 1/2 are UNBALANCED per the X8 manual, so a stereo plug should
give the left channel only, not cancel. Prefer a cable that sums left and right. Remove the XY mics, plug-in power off.

Inputs 1/2 are mic-level (max +1 dBV). Start with the EP-133 volume low and check for clipping.

- Guitar tone is baked in at the source: acoustic on the QC; Marshall with the Hologram pedal and the amp's own overdrive.
  The laptop only mixes guitars. Do not add amp sims, drive, compression or effects to them.
- Vocal sound approved by the user: `config/presets/vocal-crisp-approved-2026-12-24.json`. Do not change it without asking.
- Guitar mix approved by the user, both guitars: `config/presets/guitar-approved-2026-12-24.json`. Do not change it without asking.
- `config/guitar.json` holds the guitar mix, applied live: `scripts/guitar_mix.py` does low cut and mud cut per guitar, level,
  pan, on/off, then a dip of about 2 dB around 2.8 kHz while the voice sings (keyed from the vocal EQ) -> `muse_guitar_bus`.
- `scripts/carla_host.py` is the engine both chains share. `scripts/measure.py` has the test helpers. The audio container
  releases the locked block size when it stops, so stop it last.

- `./muse_room.sh record [name]`, `record stop`, `play [take]`. Each take is a folder in `recordings/` with the dry inputs, the vocal and
  guitar mix, `mix.wav`, the settings used and `summary.txt`. It warns at the start about inputs that are off on the X8
  (switching an input off on the X8 also silences its USB channel). 30 minute limit. `stop` and undocking save a running take first.
- Control page: http://127.0.0.1:8770 or `./muse_room.sh ui` (container `muse-room-ui`, `scripts/ui_server.py`, `ui.html`). Record/stop, takes
  with playback, live meters with "OFF on X8", guitar and drum controls. It runs the recorder; the `record`, `play`, `guitar` and `drums`
  commands go through it (`ui_client.py`). Only this laptop can reach it. Phone access is not built.
- Remix a finished take on the control page: `scripts/remix.py` rebuilds voice, acoustic, Marshall and drums from the dry tracks with the take's own
  settings, plays them while `settings.json` in a temporary folder is changed, and saves the result as `<take>-mixN`. The take is never changed.
  `scripts/lift.py` raises the guitars while the voice is silent: 5 dB, approved by the user. Remixes only, never live.
- 3D mix for headphones, part of the remix panel: `scripts/spatial.py` places each track with ear filters measured from the IEM BinauralDecoder
  (7th order, through `scripts/vst2.py`, no Carla). Below 150 Hz stays mono. No room or reverb is added. Starting scene: `SCENE`.
  A 3D remix saves `mix.wav` (headphones) and `mix_speakers.wav` (the same mix in plain stereo, for speakers and social video).
- Trim, cuts and fades: part of the remix panel, `scripts/edit.py`. The take is never changed; positions are always those of the original take.
- **Video alignment** (for Phase 3): a saved mix has `timeline.json` with `keep`, the parts of the original take it uses, in samples at 48 kHz. Build the
  picture from the same list: frame i of the result shows moment `Timeline.source(i / fps * 48000)` of the take. Takes recorded from now on also have
  `timeline.json` with `started_unix` and `started_monotonic` (when sample 0 was made, about 0.05 s accurate); store the same clocks with the video, then
  fine-tune by matching the camera's sound to the take. Takes from before have no start time: match those by sound only.
- Share button per take: `scripts/share.py` makes WAV, FLAC, Apple Lossless and AIFF (exactly the mix, 24-bit) or `<name>.mp3` (and `<name>-speakers.mp3` for a 3D mix) in the take's folder, volume raised by one fixed
  amount only. The page downloads it and opens WhatsApp Web; the user drops it into a chat, because WhatsApp Web accepts no file from another page.
- Without the dock: `./muse_room.sh ui` starts the page alone. Listening and remixing work, recording does not.
- Record with ffmpeg's JACK input, NOT `pw-record`: at the 256 block size used then, pw-record lost 2 to 4 blocks in 50 s, ffmpeg none.
- `./muse_room.sh drums on|off`: EP-133 stereo over USB (`epL`, `epR`), with a bass cut and `drums up|down` in 2 dB steps.

## Open questions
1. Is the acoustic guitar on QC input 2? (X8 5/6 is confirmed as its destination.)
2. Which cable is available to connect the EP-133 to the QC returns?
3. Does the X8 stay out of POWER SAVE MODE for 10+ minutes with +48 V on inputs 3 and 4?

## PROPOSED temporary EP-133 route, until the 3.5 mm splitter arrives (not tested)
EP-133 -> QC Return 1 -> QC Out 2 -> X8 input 6, with the acoustic on QC Out 1 -> X8 input 5. Both mono, on separate channels.
Turn X8 STEREO LINK off for 5/6. The QC manual lists returns as grid input blocks (1/4" TRS, 1 megohm).

## Design gaps to settle later
- Audio and video of a take: prepared, see "Video alignment" above; the camera side is not built. Starting a take from the phone.
- Where tempo comes from for synced delays (EP-133 MIDI clock is a candidate).
- True-peak limiter before the -14 LUFS export.
- Hambe alongside audio and video: measured with stand-ins on 2026-12-25, see the log. PROPOSED, not built: unload its model when a filmed take starts, load it after.
- PipeWire's buffer is 1024 samples (about 21 ms). Lower it if live effects are monitored through the laptop.
- Capture card must do 4K30 in NV12 (about 3.0 Gb/s). YUY2 needs about 4.0 Gb/s, too much for a 5 Gb/s USB port.

## Log
- 2026-12-23: Plan reviewed, X8 input conflict found, dock identified as WD19, this file created.
- 2026-12-23: X8 connected through the dock; 8-channel float capture passed. QC/Marshall routing and power choice recorded.
- 2026-12-23: Built `muse-room-audio:local`. Service start to healthy in about 6 s; container has realtime priority; 10 s 8-channel
  float recording inside the container worked; Carla window opened and connected to PipeWire. It logs one `newFrames > 0`
  assertion at startup, effect unknown. Physical dock unplug/replug NOT yet tested.
- 2026-12-23: Added README.md and setup.sh so the project can move to another laptop. Repo published on GitHub.
- 2026-12-24: Real dock test FAILED: dock connected before login, studio did not start. Added `muse-room-login.service`.
  Started the studio through it by hand: healthy in 7 s. Plug, unplug and replug passed using a simulated network device.
  A real login and a real replug with the fix are still to be tested.
- 2026-12-24: Built the SM7dB vocal chain from the plan's values. `./muse_room.sh test`: all 13 checks passed (EQ within 0.5 dB
  of the textbook curve, gate -40 dB, compressor as configured, slapback 110 ms). Compressor threshold, makeup, reverb and
  delay levels are starting guesses, not in the plan: tune with the real voice. Not yet heard by a person.
- 2026-12-24: X8 at first allowed phantom power on only one of inputs 3 and 4. User switched phantom off and on, and now both
  can be on. Cause not confirmed. No USB dropout since. No mic signal on inputs 3 or 4 yet (peaks -79 and -77 dBFS in
  `levels`). The 10-minute check for POWER SAVE MODE is still to do.
- 2026-12-24: SM7dB on input 3 and AT2020 on input 4 connected, phantom on for both. Both give signal: over 19 s, in3 peaked
  -21 dBFS and in4 -4.8 dBFS (sound source not controlled). Vocal gain still to be set to about -12 dBFS on the loudest singing.
- 2026-12-24: Fixed `pw-dump` parsing in `scripts/pw.py`: it can print two JSON lists if the graph changes mid-dump.
- 2026-12-24: Added input trim and jack-detected laptop headphone output. The jack output with real headphones is untested.
- 2026-12-24: Headphone output did not connect: this laptop reports a plugged-in jack as "unknown" (and the speakers as "no").
  Detection in `scripts/pw.py` now accepts that pair only. Links to the jack confirmed; unplugging not yet tested.
- 2026-12-24: First feedback on the vocal by ear: phrase starts cut off; high notes robotic and thin; lows and lower mids are
  liked, so leave those alone. Changed in response, NOT yet judged by the user: gate -56 dB / -20 dB reduction / 300 ms release,
  compressor -20 dB, 2.5:1, 20/140 ms, 15 ms level window, makeup 3; +1.5 dB at 900 Hz; delay off. The cause of the robotic
  sound is not measured: the 30 s diagnostic recording caught almost no singing. Earlier settings:
  `config/presets/vocal-original-plan.json` (the 5 ms level window was in `scripts/vocal_chain.py`, not in that file).
- 2026-12-24: Carla crashed (exit 139) when the PipeWire block size changed while it ran. `vocal_chain.py` now locks it to
  256 (about 5 ms) while running and releases it on stop. The vocal container restarts itself after a crash (max 5 times).
- 2026-12-24: User approved the vocal chain by ear after the retune.
- 2026-12-24: Built the guitar mixer (container `muse-room-guitar`) and moved shared code out of `vocal_chain.py`. `./muse_room.sh
  test`: all vocal and guitar checks passed. Tests now disconnect mics and headphones. Signal seen on in5/in6 (peaks -28/-29 dBFS,
  playing not controlled). Levels (Marshall -14 dB, acoustic 0 dB) are starting guesses, not yet judged by ear.
  Not built: the plan's 100 to 115 Hz low-cut shift while drums play, which needs the EP-133 connected.
- 2026-12-24: User approved the acoustic mix by ear: do not change it without asking. Electric mix liked too, but high strings
  muffled, upper mids low and Strat thump missing (Hologram off). Marshall EQ changed in response, NOT yet judged: low cut 100 -> 80 Hz,
  mud cut -2.5 -> -1 dB, +2 dB at 2 kHz, +2.5 dB shelf from 5 kHz. Previous: `config/presets/guitar-before-strat-tweak-2026-12-24.json`.
- 2026-12-24: `test_guitar.py` misread the quieter guitar by 1.2 dB once the levels differed; it now solves for both gains together.
- 2026-12-24: User approved the electric mix by ear, also together with the vocal. Hologram was off.
- 2026-12-24: Built the take recorder and drum channel. A 59 s take was bit-exact against a separate recording on both mics. A
  chain restart mid-take was reported in the summary, and stopping the studio mid-take still saved it. All chain tests pass.
  Not tested: a real performance, a take near 30 minutes, undocking during a take.
- 2026-12-24: PROPOSED, preferred EP-133 route: USB-C to the dock or laptop. Its firmware 2.5 and later sends stereo audio over USB
  (class compliant, per Teenage Engineering). Not connected or tested yet. It has its own clock, so measure delay and drift against
  the X8, and give the mixer and recorder a USB source for the drums. The WD19's 3.5 mm jack is a headset mic input: do not use it.
- 2026-12-24: EP-133 connected by USB through the dock (ALSA card `EP133`, USB ID `2367:0020`). It shows up as MIDI only, no audio
  device yet, so firmware older than 2.5 is likely (version not read). Next: user checks the version, backs up, updates, reconnects.
- 2026-12-24: User updated the EP-133. It now has 2-in/2-out USB audio, 16-bit 48 kHz (USB ID `2367:8020`, new since the update).
  Drum channel and recorder switched to it, tested through a temporary PipeWire node on the real device. PipeWire itself still shows
  no EP-133 device: WirePlumber probably remembers it as MIDI-only; needs `systemctl --user restart wireplumber` or a new login.
  Still to do: hear real drums, set the level, measure their delay against the X8.
- 2026-12-24: The user's WirePlumber was never restarted and still had no EP-133, so `audio_boot.py` now creates a stand-in source
  (`muse_EP-133`) in PipeWire when the desktop offers none, and removes it when the desktop's own appears (that switch is not tested).
  Real beat received: stereo, peak -6 dBFS, drum channel -16 dBFS, 18 of 20 s active; also saved in a trial take as `dry_drums.wav`.
  Still to do: user judges the drum level by ear; measure the drums' delay against the X8.
- 2026-12-24: User: the drum loop overpowered everything. It was 5.7 LU louder than the vocal, with 82% of its energy below 60 Hz.
  Added a drum EQ (low cut 40 Hz, -6 dB shelf at 90 Hz) and lowered the level -10 -> -16 dB. Now, with voice and guitar playing:
  vocal -28.4, guitar -36.6, drums -38.6 LUFS. All chain tests pass. NOT yet judged by the user.
- 2026-12-24: User asked for slightly more drums: level -16 -> -13 dB. The EP-133's own speaker had been at full volume and bled into the mics,
  so the earlier vocal and guitar loudness readings include some drum bleed.
- 2026-12-24: User approved the drum balance (-13 dB): `config/presets/guitar-drums-approved-2026-12-24.json`.
- 2026-12-24: Drum timing check INCONCLUSIVE: the EP-133's speaker was barely present in the vocal mic (correlation 0.02). Hint only:
  the mic is about 15 ms behind USB. No correction applied. Repeat with the speaker at full volume a few cm from the SM7dB.
- 2026-12-24: User had expected a UI, so built the control page now instead of in Phase 5. Checked by clicking in Chrome: record, stop,
  play, guitar and drum buttons. Stopping the studio mid-take saved it. Requests from other sites are refused. All chain tests pass.
- 2026-12-24: Second timing check failed: inputs 3 and 4 were off on the X8 (exact zeros). The USB side gave 25 clean hits. Repeat it.
- 2026-12-24: OPEN: rare audio dropouts (xruns on the X8 driver at the 256 block size), roughly one in 1 to 2 minutes, also with the control page
  stopped. The recorder reports them as "possible click". Not yet known whether they are audible. Candidate fix: block size 512,
  which adds about 5 ms per stage of headphone delay; ask the user first, since they approved the current sound.
- 2026-12-24: Tested the user's idea of using the X8 stereo mic (in1/in2) as a noise reference for in3/in4. In 35 s it could remove at most
  0.5 dB (vocal) and 1.1 dB (amp) above 90 Hz: the mics share almost no noise. The room was not confirmed silent. Not built.
- 2026-12-24: Added a player with waveform to the control page: click or drag to scrub, -10/+10 s, pause. Checked in Chrome; the sound matched the
  shown position within 0.25 s and went only to the headphone output. Playback pauses when the headphones are unplugged (NOT tested by hand).
- 2026-12-24: The drum level in `config/guitar.json` is now -21 dB, set by the user on the page (approved preset: -13). Keep the user's value.
- 2026-12-24: With the user's OK, vocal gate reduction -20 -> -10 dB for more natural word starts and endings. Nothing else in the vocal chain
  changed. Not yet judged by ear; the previous sound is `config/presets/vocal-approved-2026-12-24.json`.
- 2026-12-24: Fixed `test_guitar.py`: it failed a correctly muted guitar. All vocal and guitar tests pass.
- 2026-12-24: Control page: delete a take (second click within 4 s confirms, removal is permanent). Checked in Chrome; bad names are refused.
- 2026-12-24: User heard NO click at 28 s in the 214731 take although the recorder reported one, so those reports can be harmless.
- 2026-12-24: User: recorded vocal is a bit robotic, like a chorus always on. The dry track has no second copy of the voice. The plate reverb is the
  only added copy: 20 dB under the singing, but as loud as the rest between words. Made comparison takes `voice-A` to `voice-D`
  (raw, no reverb, reverb -10 dB, as recorded). Waiting for the user's choice; vocal settings NOT changed yet.
- 2026-12-24: Drum timing measured with the EP-133 speaker at the SM7dB: USB drums arrive 2.15 ms AFTER the mic (25 of 25 hits, 40 s, no growing
  drift). Five reconnects gave 1.65 to 2.1 ms. No correction needed. The earlier 15 ms hint was wrong.
- 2026-12-24: User compared voice-A to voice-D and prefers D, the current sound, so the reverb stays. The robotic impression is not explained yet.
- 2026-12-24: User is happy with the mix and wants to hear the voice crisper and less boomy. Rendered two versions of the 222806 take with only the
  voice EQ changed, at matched voice loudness: `222806_crisp` and `222806_crisper` (EQ in each folder's `settings_vocal.json`; the reverb is the
  recorded one). Live vocal settings unchanged until the user picks one.
- 2026-12-24: User picked `crisp`; it is now the live vocal sound (EQ as in that take, makeup 3 -> 3.7 dB to keep the loudness). All chain tests
  pass. The sound before it: `config/presets/vocal-before-crisp-2026-12-24.json`.
- 2026-12-24: The user set the drum level to -17 dB on the page. Keep the user's value. Status section above updated with what is left in Phase 1.
- 2026-12-24: User asked for the guitar to rise while the voice is silent, only after recording, not live. Built `scripts/lift.py <take> [dB]` (run it in
  the `muse-room-ui` container). It writes a copy; the original take and the live mix are untouched. Checked on the 222806 take: identical to the original
  while singing, only the guitar changes, drums not. Pauses under 1 s get no lift, from 2.5 s the full lift. Made `lift5` and `lift8`; the user has not
  chosen an amount yet. Next: the remix feature on the control page, with this lift as one of its controls.
- 2026-12-24: The takes 214322, 214731, 215933, 220717 and the comparison versions are gone from `recordings/` (folder changed 22:42), presumably
  deleted by the user on the page. Only the 222806 take and its lift copies remain.
- 2026-12-24: User chose the 5 dB guitar lift. Built the remix panel; `lift.py` is now a module of it (its copy command is gone). Checks: an unchanged
  remix equals the take except at 3 dropouts; the saved file equals a separate calculation; changes are heard after about 0.2 s, in the headphones only;
  clicked through in Chrome without errors. Not tested: a take near 30 minutes, a take with both guitars on, a take without singing.
- 2026-12-24: The guitar/drum bus of the 222806 take has 3 real dropouts (0:34, 1:19, 1:25; one block, about 5 ms, each). The dry tracks do not show
  them at those moments, so a remix repairs them. Dropouts in the voice chain are NOT repaired: the remix uses the recorded `mix_vocal.wav`.
- 2026-12-24: The user may pack the instruments away to clear space. Phase 2 can be built from recorded takes. The Marshall and Hologram check is
  postponed until the user finds the Hologram's power supply; it does not block Phase 2.
- 2026-12-24: With the user's OK, block size 256 -> 512 (`BLOCK` in `scripts/pw.py`). Recording 12 tracks for 4 minutes each: at 256 the error counters
  rose by 16 (X8) and 10 (recorder), at 512 by 0. All chain tests pass and a 17 s trial take reported no clicks. About 5 ms more delay per stage in the
  laptop headphones; the X8's own jack is not affected. To go back: set 256, then restart vocal, guitar and ui together, never while they run.
- 2026-12-24: Fixed the recorder's click report: ffmpeg shortened repeated xrun messages, so only the first was counted. The 222806 take had 4, not 1.
- 2026-12-24: The user switched the page from acoustic to Marshall. The trial take `231224_buffer-trial` contains some of their electric playing.
- 2026-12-24: X8 stayed connected 45+ minutes with both phantom-powered mics on. Dock unplugged for real: the studio stopped cleanly.
- 2026-12-24: Built the 3D mix in the remix panel. Checks: output equals the IEM plugins within -128 dB in 7 directions; every instrument stays within
  about 1 dB of its loudness; with 3D off the remix is unchanged; clicked, dragged and saved in Chrome without errors. NOT tested: listening on
  headphones (none plugged in), 3D during live playing (not built), a take near 30 minutes.
- 2026-12-24: User likes the 3D mix most and saved their own version as `take-mix2`. Pushed the 3D work (`3ea2397`). The block size change and the
  click-report fix followed in the next commit.
- 2026-12-24: Built the Share button. Checked in Chrome up to opening WhatsApp Web; sending a file in WhatsApp itself is not tested.
- 2026-12-24: User asked for high quality export and for trim and cut that a video can follow later. Built both. Checks: kept parts equal the uncut mix,
  lengths exact to the sample, FLAC/M4A/AIFF bit-identical to the WAV, pictures at 24 to 30 fps stay within half a frame of the sound without drift.
  The start time was tested with a made-up capture only (20 ms off): check it on the first real recording with the X8.
- 2026-12-25: User heard the mix on a (bass-heavy) Bluetooth speaker: guitar too quiet, while singing and overall. Measured in the files: the acoustic is
  15 dB under the voice while singing. Made from their `take-mix2`, for them to compare: `take-mix3` (acoustic +6 dB) and `take-mix4` (also today's voice
  sound). Not chosen yet. The live guitar level is NOT changed. Listening through the laptop's microphone does not work: it distorts.
- 2026-12-25: Remix panel: "Use today's voice sound" rebuilds the voice of an older take with the current `config/vocal.json`; the reverb stays as recorded.
  The 222806 take was recorded before the crisp sound was chosen, so its mixes had the old voice until now.
- 2026-12-25: User prefers `take-mix3` in the speaker (stereo) version: acoustic +6 dB, voice as recorded. Heard on a small Bluetooth speaker, bone conduction
  headphones and normal headphones: very clear, 3D mostly lost on headphones. Standard for Phase 3 videos: use
  `mix_speakers.wav`, with the 3D mix only as an extra version labelled for headphones.
- 2026-12-25: Live acoustic level 0 -> +6 dB, as in `take-mix3`. Not tested live yet (dock unplugged). Before: `config/presets/guitar-before-louder-acoustic-2026-12-25.json`.
  TODO with the user: the same for the Marshall, once there is a take with real electric guitar.
- 2026-12-25: Chat with Hambe on the control page (Phase 2, plain-language control). `scripts/hambe.py` runs in its own container `muse-room-hambe` (host network,
  read-only, no audio), collects messages from the page, asks colibri on 127.0.0.1:8000 (thinking off, about 4 s per answer), and uses the same page requests as the
  buttons. The page enforces the limits: Hambe cannot record, delete or overwrite; every remix change can be undone; live level changes are only proposed
  and need a click. What changed is worked out by the page, not taken from the model's words.
- "Training" Hambe is not fine-tuning: it is the guide `config/hambe_mixing.md` (what words mean, what the user likes, limits, examples), measurements given with
  every message (`remix.py measure`), and an exam, `scripts/test_hambe.py`. To teach something new: add a line to the guide and a question to the exam, run it.
- Remix panel: Tone (low, middle, high per instrument, up to 9 dB either way), also used by Hambe.
- `muse_room.sh start` and `ui` start Hambe's model when it is not running (systemd user unit `muse-hambe-model`, 12 s from cold). It is NOT stopped with the studio, since
  other Hambe sessions may use it. Stop it with `python3 ~/colibri/c/coli stop`. It holds about 10 GB of GPU memory and 17 GB of RAM.
  Not tested: starting it through the real dock event, and Hambe's effect on live sound while recording (the chat refuses messages during a take).
- 2026-12-25: Exam 33 of 33, including follow-ups ("a bit more"), Hinglish and refusals. Found and fixed on the way: Hambe sometimes said it changed the mix without
  doing so. Now it sees its real earlier actions, and an English claim without an action is caught and, if it persists, marked "Nothing was changed". The green
  list under an answer is always what really changed. NEXT with the user: Marshall level, dock start, and whether they like Hambe's judgement by ear.
- 2026-12-25: Top bar widget `widget/` (GNOME 46 extension, cannot run in Docker) and `muse_room.sh quit`, `hambe on|off`. Tested in a separate headless GNOME
  with a pretend studio: all states, second click during a take, error message, off/on. `quit` was tested with stand-in commands only, `hambe off/on` for real
  (back in 12 s). Not tested: on the user's own desktop, quitting the real studio with the dock connected.
- 2026-12-25: COMPUTE CHECK for Phase 3, no camera or X8: 25 s runs of raw 4K30 NV12 from memory -> HEVC NVENC 120 Mb/s + 720p LUT preview (CPU) in Docker, a realtime
  stand-in for the audio (deadline 10.67 ms at block 512), and Hambe answering non-stop.
  | Run | Audio worst, missed | Video worst delay | CPU of 24 cores | GPU memory of 12.2 GB | Free RAM |
  |---|---|---|---|---|---|
  | Hambe unloaded + video | 5.8 ms, 0 | 0.01 s | 17% | 0.5 GB | 25 GB |
  | Hambe loaded, quiet + video | 10.2 ms, 0 | 0.01 s | 14% | 10.5 GB | 7.8 GB |
  | Hambe answering, no video | 13.4 ms, 30 of 2344 | - | 22% | 10.0 GB | 8.9 GB |
  | Hambe answering + video | 14.5 ms, 114 of 2344 | 0.19 s | 54% | 10.5 GB | 8.0 GB |
  Cause: while Hambe answers (GPU about 62 W) the laptop holds all CPU cores at 400-800 MHz, about 10 times slower, at 67 C, so not heat. Probably a firmware
  or power limit. This also threatens live sound WITHOUT video. The video encoder itself is no problem (NVENC 35% busy, 18 W).
  Film size at 120 Mb/s: 0.9 GB a minute. Export of 20 s (4K with LUT + 1080x1920) took 22 s. Not covered: the USB capture itself, real audio chains, long takes, heat.
  MEMORY: a faulty first test (no end on one output) used 28 GB, and Linux killed Hambe's model. Give the video container a memory limit (2 GB was enough).
