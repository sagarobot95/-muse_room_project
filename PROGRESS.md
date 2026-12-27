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
| 3 | 4K S-Log2 capture, LUT preview, exports | Live view with LUTs works (2026-12-26). Recorder and exports not built. Delay between picture and sound: later, the user's choice |
| 4 | Molus G60 control | Built 2026-12-26 through the user's light hub, background lights too: both pages and Hambe's chat |
| 5 | Dashboard, dock auto-start | Page with five windows built 2026-12-26 on /v2/ (`ui_v2/`). UNVERIFIED with the X8: recording from it. Default page since 2026-12-26; the old one is /legacy |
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
- Molus G60: controlled by the user's own project `studio_light_hub` (outside this repo, on this laptop in `~/agentic_ws/studio_phone_hub`): a phone holds the Bluetooth
  link and answers on the home network. This repo only uses its `GET /g60/state` and `POST /g60/set`. Its MCP server exists but is not used here.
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
- Capture 4K30 as MJPEG, not NV12: raw NV12 (3.0 Gb/s) loses frames on this laptop, see the log for 2026-12-26.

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
- "Training" Hambe is not fine-tuning: it is the guide `config/agents/sound.md` (until 2026-12-26 `config/hambe_mixing.md`) (what words mean, what the user likes, limits, examples), measurements given with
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
- 2026-12-25: Hambe's own orchestrator (in `~/hambe`, outside this repo) is now Pi 1.11.0 in Docker instead of Claude Code, with the same rules; `hambe --claude` starts the old one.
  Details, limits and tests: `~/hambe/HAMBE.md` section 3.1. The studio is NOT changed: its chat (`scripts/hambe.py`) still asks colibri directly.
  NEXT, when the user says so: make Pi-Hambe the orchestrator here too. Keep the page's limits (no recording, deleting or overwriting by Hambe).
- 2026-12-25: Hambe writes 29-31 tokens/s, against 84-97 on 2026-12-16. Cause: the CPU falls to 400-800 MHz as soon as the graphics card draws more than about 50 W. Power
  profile and fewer threads did not help. The user says the charger and the dock were both connected earlier; the dock is unplugged now, so too little power is the first
  thing to check: measure again with both connected. Not proven.
- 2026-12-25: Hambe also has a desktop app now (`hambe --app`, or "Hambe" in the apps menu): pi-gui in Docker with the same rules, projects and threads. Outside this repo;
  details, limits and tests: `~/hambe/HAMBE.md` section 3.1a. The studio is not a project in it yet and is not changed.
- 2026-12-25: iPhone app for Hambe (`~/hambe/ios`, outside this repo): SwiftUI, built and tested in the simulator on GitHub's Macs, reaches the laptop through Tailscale in
  Docker. Setup, build and limits: `~/hambe/ios/README.md`. NOT done yet: Tailscale sign-in, pairing, and installing on the real iPhone (free Apple ID, 7 days per signing).
- 2026-12-25: Hambe's apps (outside this repo, pushed to its own repo) got two tabs: Chats (web search and planning, no files or commands; web search works there without
  `/delulu` by the user's own request) and Projects (real work, rules unchanged). Yellow and rust theme on desktop and phone. A fix for the window stuck on "Starting Hambe..."
  is in; its cause is likely (noVNC's video test), not proven. The iPhone app is built and all simulator tests passed (pairing on its second try, GitHub's Mac was slow).
  Built app with the user's icon: `~/.local/share/hambe-app/ios/Hambe.ipa`.
  NEXT, the user tests this on 2026-12-26: (1) reopen Hambe on the desktop, then a first real web question in Chats; (2) Tailscale on the iPhone and `hambe --phone-setup`;
  (3) install the app on the iPhone: Sideloop in Docker with a spare Apple ID was proposed, the user has NOT decided, so do not install it yet; (4) start Hambe, `hambe --pair`.
- 2026-12-26: Built Phase 4. `scripts/light.py` in the page's container asks the light hub every 2 s and sends changes; its address is `MUSE_LIGHT_HUB` in `.env` (never committed,
  see `.env.example`). Without it the card is hidden and Hambe says there is no light. Only the key light is controlled, never the home's other lamps. Hambe changes it
  directly, without a remix, with Undo; like all chat it waits during a take. The card also works during a take (not tested with a real one).
  Hub rules to know: it joins quick changes and an "off" among them wins, so brightness is always sent with "on"; a colour sent together with "off" is ignored.
  Checks: `test_light.py` 15 of 15 (pretend hub); in Chrome on the real light: slider, Daylight, chat "a bit warmer" (5600 -> 5100 K), Undo, off, no page errors.
- 2026-12-26: The new light text made Hambe claim changes it had not made, for "more" after a restart of its worker (question 30: 6 of 6 before, 1 of 6 after). Fixed: `hambe.py` says that
  earlier changes are finished, and the false-claim check knows more phrasings. Then 12 of 12. Last full exam 41 of 42: question 1 also raised the lift once, then passed 5 of 5
  with the old and the new version, so chance. Exam parts do not run faster in parallel: the model answers one at a time. Use `test_hambe.py <first> <last>` for a part.
- OPEN, for the hub: no password, so everyone in the Wi-Fi can use it; its phone's address is not fixed in the router, so it can change (then edit `.env` and run `./muse_room.sh ui`
  after `docker compose up -d --no-deps ui`).
- 2026-12-26: The user is waiting for an Elgato Cam Link 4K and will film with a Sony a7C. NEXT when it arrives, all UNVERIFIED: which formats it offers on Linux at 4K30 (NV12 is needed, see
  Design gaps), that it runs through the dock next to the X8, clean HDMI output on the a7C, and the real delay between picture and sound. Keep Hambe unloaded while filming (compute check, 2026-12-25).
- 2026-12-26: CAM LINK 4K + SONY A7C TEST, direct laptop USB port (5 Gb/s), no dock or X8, Hambe loaded but quiet, everything in Docker. Picture has no menus or icons and real 4K detail.
  Formats: 4K up to 30 fps in NV12/YU12, 4K up to 60 in MJPEG, YUYV only up to 1080p. The camera sends about 29.97 new pictures a second.
  | 4K30 mode | Length | Frames missing |
  |---|---|---|
  | NV12, nothing else running | 35 s | about 37 (28.86 a second) |
  | NV12, 4 busy CPU cores | 9 s | 30 |
  | NV12 + HEVC encoding | 45 s | 56 |
  | MJPEG, 4 busy CPU cores | 25 s | 0 |
  | MJPEG saved as is + HEVC NVENC 120 Mb/s | 15 s | 0 |
  The driver reports no skipped or damaged frames, so they are lost before it; the exact cause is not known. Short NV12 runs can look perfect. MJPEG is about 110 Mb/s
  (0.83 GB a minute), 8-bit 4:2:2, and looks slightly smoother in the noise than NV12. Its colours differ slightly in a plain conversion: set the colour matrix when building the LUT step.
  Sound from the camera arrives on ALSA card `C4K` (48 kHz stereo). The first 4K run also stopped receiving frames after 9 s and had a black picture; not seen again, cause unknown, so the recorder must notice both.
  NOT TESTED: through the dock with the X8, takes longer than 45 s, camera heat, delay between picture and sound, S-Log2 setting on the camera, other USB ports.
- 2026-12-26: LIVE VIEW WITH LUTS built: container `muse-room-camera` (`scripts/camera.py`, `camera.html`, http://127.0.0.1:8771, this laptop only), shown as the Camera card on the control page.
  It reads the Cam Link (1080p30 MJPEG) only while somebody watches, and the browser applies the LUT on the GPU. Strength, before/after line, all looks side by side, full screen.
  LEVELS, measured by comparing NV12 with MJPEG: MJPEG is the same picture stretched from video levels (16-235) to 0-255, with BT.601 colours. The LUTs' black point (about 0.09) fits S-Log2's own
  code values, so `x = (c * 219 + 16) / 255` must come before the LUT. The export must do the same. Brightness above 235 is lost in MJPEG (the top of S-Log2, where the LUTs are almost white).
  LUTs: 22 files copied into `luts/` (not in git) from a set already on this laptop (folder `h6_sd_clean`): 11 looks for S-Log2 / S-Gamut3.Cine, each in a normal and a "Legacy" version. Legacy is the start value for the a7C: ASSUMED from the names, the user judges.
  Tests: `docker compose exec -T camera python3 /work/scripts/test_camera.py --live`; in headless Chrome with the real camera, 30 pictures a second, and 64 colours through 3 LUTs within 0.52 of 255 of a separate calculation.
  NOT TESTED: pulling the Cam Link out for real (only simulated), viewing during a take, the camera's picture profile (S-Log2 not confirmed by the user). The recorder needs the Cam Link too, and only one program can read it: record inside this container.
- 2026-12-26: LIGHTING TRIAL for the user's reference, Joseph Solomon's videos (one soft key from the side, warm lamp glow on a cream wall, room lights off). Lights set through the light hub, judged on the live picture.
  Fan bulbs flatten the scene: off. The hall passage bulbs give the warm glow on the wall from the right. The G60 is on the camera's right. Left at: hall 70% 2700 K, G60 35% 4200 K, fan off. The last mix was NOT judged on the user's face.
  The a7C is on AUTO WHITE BALANCE: a hall change from 6500 to 2700 K moved the wall's red-blue difference to +39, and the camera took it back to +7 in 10 s. Exposure stayed fixed. Fix the white balance before choosing a mix or LUT.
  The hub's readings for hall bulbs 5 and 7 were implausible before the trial (brightness 1, 25600 K): do not rely on them to restore a state. The fan bulbs were at 100% 3300 K, the G60 off (50%, 5500 K remembered).
- 2026-12-26: PICTURE CONTROLS AND HAMBE'S EYES. `scripts/look.py` keeps one setting (LUT, strength, exposure, contrast, highlights, shadows, fade, saturation, warmth) in `config/look/look.json` (not in git) for the camera view,
  the page (`/api/look`) and Hambe. Its `develop()` is the exact recipe and the one to use for the export; the shader in `camera.html` is the same (8 settings x 64 colours: at most 0.52 of 255 apart). Change both together.
  Hambe has two new tools: `set_picture` and `look_at_picture` (the model takes images, one per request, all on this laptop). Undo covers the picture. Its guide is now `config/agents/video.md` and `style.md`: no training of the model itself, but written
  knowledge with targets measured in 27 stills of Joseph Solomon's videos (middle 60%): average brightness 24-35, darkest 5-9, brightest 53-64, colourfulness 8-12, warmth +8 to +12, one side 1.1-1.6 times brighter.
  Exam: 55 questions, 13 new, on a pretend room that reacts to the lamp. Every question passed in its latest run, in parts, not in one go. "make the acoustic warmer" had failed 2 of 6 times (volume raised too); after a new rule 7 of 7.
  On the real picture Hambe was only asked whether it looks like the style: average 41, colourfulness 3, warmth +1, "too bright, too flat, too cool", a fair answer. NOT TESTED: Hambe setting the real lamp and picture for the style.
  NEXT, the user's plan: move the setup into the studio room, bring the G60 closer, fix the white balance on the a7C (about 4000 K), then ask Hambe for the look and judge it.
- 2026-12-26: THREE EXPERTS BEHIND HAMBE. The user's decision: Hambe orchestrates; sound engineer, lighting assistant and videographer are separate agents; for now they run on Claude and agy because the laptop is too weak,
  and later, on a stronger computer, on local models trained with what was learned here. Built inside `scripts/hambe.py` (not with the Pi framework).
  Hambe (local Qwen, only decides: about 3 s) -> expert (own guide in `config/agents/`, own tools, own memory of its jobs). Light works before video, and video can ask light for one change. One Undo covers the whole team.
  `scripts/experts.py` runs on the laptop as user unit `muse-experts` and reuses `~/hambe/delegate` (runners, secret scanner) and `hambe-doctor` (billing): subscription only, no tools, text only. Socket: `$XDG_RUNTIME_DIR/muse-experts`.
  Models in `config/team.json`: sound Claude Sonnet, light and video Sonnet through agy, each with the other as backup, local last. Timed on one small job: Claude Sonnet 2.8 s, agy Sonnet 5 s, agy Gemini 10-13 s.
  PRIVACY: camera pictures and sound do not leave the laptop, so the cloud videographer judges by the measurements. Sending pictures would need the user's yes.
  LEARNING: `memory/<expert>.md` = lasting preferences (tools `remember`, `forget`); `memory/journal.jsonl` = every job with system prompt, messages, tool calls, report, and the user's verdict (undone, applied). Both private. No training script yet.
  Exam: 66 questions, 11 new; who gets the job is now checked too. Every question passed in its latest run on 2026-12-26, in parts (two failed first, "from now on record the guitar 2 db louder" and "forget what i said ...", and passed after a
  guide change; most others ran before that change). `test_light.py` 19 of 19, `test_camera.py` (simulated) all passed. One real question through the page: 9 s. When Claude and agy were unreachable, the local model took over (seen by accident).
  NOT TESTED: the team changing the real lamp or picture, start by the dock. (A reached limit: seen later that day, agy's Claude pool ran out during the exam and Claude took over.)
- 2026-12-26: FUJIFILM FILM SIMULATIONS for S-Log2, ten looks in `luts/` (not in git), own row on the camera page, usable by Hambe's videographer. `scripts/film_luts.py` converts S-Log2 / S-Gamut3.Cine to F-Log2 C / F-Gamut C by the
  published formulas and looks up Fujifilm's own LUT (package GFX ETERNA 55 v1.10, 65 grid). Checked: middle grey becomes F-Log2 C code 400, as in Fujifilm's data sheet; every look shows it at 115-120 of 255 without a tint;
  the saved 33-grid files are on average under 0.8 of 255 away from the direct calculation (99% under 7.3). `test_camera.py` all passed, 32 LUTs load. Look questions of the exam: 11 of 11 (2 new).
  Limits: the look is Fujifilm's, the sensor colours stay Sony's, no grain. It only fits when the a7C is on S-Log2 with Color Mode S-Gamut3.Cine (NOT confirmed by the user; picture profile 7 starts with S-Gamut). Not judged by the user yet.
  KODAK: see the next entry.
- 2026-12-26: KODAK FILM LOOKS, eleven, baked with spektrafilm 0.3.4 in a container without network (`scripts/kodak_luts.sh` repeats it; the script as a whole has NOT been run, its steps were run one by one), then S-Log3 -> S-Log2 in
  `film_luts.py`. Photo films on Portra Endura paper, Vision3 on 2383 print film. The first Kodachrome and Ektachrome came out as negatives (slide film on printing paper): now scanned directly. Middle grey 122-124 of 255 in all.
  They are simulations from data sheets, not made by Kodak; no grain or halation. Portra, Gold and Ultramax are close to each other. Not judged by the user yet.
- 2026-12-26: agy PAUSED until 2026-12-27 08:00 at the user's request (`_pause` in `config/team.json`): all experts on Claude. A reached limit is now remembered until its own reset time.
- 2026-12-26: LAYA HELPS HAMBE CHOOSE, the user's wish. Alone it was wrong in 7 of 30 answers with a confidence of 0.6 or more, so it only decides when it is sure AND the words name one expert's subject; otherwise Hambe decides.
  Clear messages: about 0.5 s instead of 3 s. Checked on all earlier exam phrases (choice only) and a small set in full on Claude, to spare the user's limit. Laya does not choose between Claude and agy: that is the order in `team.json`, pauses and limits.
- 2026-12-26: NEW PAGE CONNECTED (`ui_v2/`, http://127.0.0.1:8770/v2/), after the user's `ui_v2/BACKEND_INTEGRATION.md`: recording, film, mixing, spatial, export and Hambe work on the real studio. Differences from the document are listed at its top.
  `./muse_room.sh ui` opens it; / is still the classic page. Checked: `test_ui.py` 28 of 28, `test_light.py` 28 of 28, `test_camera.py`; 76 clicks in the pretend studio (`?mock=1`) and four screen sizes; on the real studio by reading the page:
  takes, tracks and 3D places of the open remix, live view 1080p at 24 pictures/s, compare and all looks; with the camera page, Hambe or the light hub missing, the rest goes on.
  UNVERIFIED: recording, marks and live levels with the X8 (not connected), play and export pressed on a real take, the page on a real phone. NOT BUILT: MP4/MOV, posting, trim and cuts on the new page (link to the classic one).
- 2026-12-26: BACKGROUND LIGHTS, on both pages and in Hambe's chat. `MUSE_BG_LIGHTS` in `.env` names the hub's lamp groups that may be changed, now hall_passage and fan_lights. Undo gives every lamp its own value back.
  Checked on the real lamps only with the value they already had (fan lights 100 %). Exam 71-75 right, nine older questions right after one fix: the videographer had the lighting assistant switch the fan lights off by itself.
  Now blocked in code: background lights change only when the user asks. Question 40 (hall lamps) has a new expected answer. Two hall lamps report an impossible colour (25600 K): their colour shows as the third lamp's until it is set once.
- 2026-12-26: BLACK STRIP NEXT TO THE PICTURE in the export window, seen by the user, fixed: the box was wider than 16:9 and the camera page held its picture at the left. The boxes in the film and export windows are now exactly 16:9,
  so the 9:16 crop is also measured on the picture. The pretend picture filled any box, which hid it: the check now measures the shape of the box at six window sizes.
- 2026-12-26: THE NEW PAGE IS THE DEFAULT, the user's decision: http://127.0.0.1:8770 leads to /v2/, the old page (`scripts/ui.html`) is the legacy one on /legacy. Keep it: it is the only one with trim, cuts and fades. Recording from the new page with the X8 is still UNVERIFIED.
- 2026-12-26: LIGHTS HAVE UPRIGHT SLIDERS instead of dials in the film window, brightness and warmth for each light, the user's wish. Drag, scroll or arrow keys; 0 is off. Checked in the pretend studio with a real mouse drag, 20 of 20 clicks; the real page shows the real values.
- 2026-12-26: DJI WIRELESS MICROPHONES, the user's wish: as the voice instead of the SM7dB, or for a second singer, with the same sound. `scripts/mics.py` (choice, `config/mics.json`), `scripts/mic_match.py` (20 s matching EQ and level before the chain),
  `vocal_chain.py 2` in the new container `vocal2` (same settings, own bus), more recorder tracks only when used, `voice2` in remix, 3D, Hambe and both pages, Voices card in Setup. The approved vocal settings are unchanged.
  Checked in a private PipeWire with pretend devices, never the laptop's own sound: the SM7dB path gives the same sound as before (difference 122 dB below it), two DJI voices recorded without the X8, DJI with SM7dB, switching while running, match, record, remix and save
  over the page's server. `test_mics.py` all ok, `test_ui.py` 39 of 39, `test_vocal.py` and `test_guitar.py` all ok, clicks all right. Matching a made-up dull lapel microphone: 4.8 dB average tone difference became 1.4 dB. The second chain takes about 13 % of one CPU core, also when unused.
  The real receiver (USB 2ca3, "Wireless Microphone RX"): recognised, 2 channels, 48 kHz, 24 bit, audio only: no status of the transmitters over USB found. It was in MONO, both channels the same, so which microphone is on cannot be told until it is set to stereo.
  UNVERIFIED: a take, matching and the delay with the real microphones; whether a transmitter that is off gives exact silence in stereo (the ON / OFF signs on the page rely on it).
- 2026-12-26: TUNE MODE, the user's wish: `scripts/tune.py` (listening, arithmetic, before and after), `scripts/tunes.py` (saved tunings, laid over the user's settings), `scripts/tuning.py` (steps for the page). DECIDED by the user: a singer is tuned to their
  own voice with the user's reverb and loudness, and the tuning recording is kept, on this laptop only (`config/tunes/`, not in git). Approved vocal and guitar files are never written. The user's own take is the example for loudness and broad brightness.
  Before and after use a copy of the reverb, set to the loudness of the real one on a take, because the reverb plugin does not run on files. Live it is the real one.
  Checked: `test_tune.py` with made-up singers; the user's own voice comes out as the approved sound, changed voices within 0.1 dB of the user's loudness. In the lab with pretend devices, over the page's server: all steps for a singer and an acoustic guitar,
  saved, used live, recorded 1 dB from the user's loudness, remix the same as live, opened again, deleted. Clicks 20 of 20.
  UNVERIFIED: with a real singer, a real second guitar, and by ear; before and after in the headphones; Hambe's adjust_tune in a real conversation.
- 2026-12-26: PROPOSED, asked for by the user: CALL MODE, picture and sound of the studio as camera and microphone for video calls, in step. Found: Ubuntu's signed v4l2loopback 0.15.3 for this kernel is installed but not loaded, loading it needs sudo once.
  Measured in a container: MJPEG 1080p30 with a LUT takes about 2.2 processor cores, 720p 1.4.
- 2026-12-26: The user's design v7: wireless microphones on the stage of `ui_v2` (pictures cut from the user's mockup), menu with Mute, Solo and Tune on every part, TUNING badge. Microphones are chosen by clicking them.
  DECIDED by the user: one singer has one microphone and one mono track. Fixed: a single singer on DJI 2 was refused while the receiver was in M. Now only two singers with one DJI each need S (each transmitter on its own channel, split into two mono tracks).
  New: mute and solo for the voices (`muted` in `config/mics.json`). A muted voice leaves the headphones and `mix.wav`; `mix_vocal.wav` and the dry track go on. A new microphone is never muted, and a voice muted by a solo comes back when the solo ends.
  Live since 22:45: the real page lists both real transmitters.
  Checked in the lab with pretend devices: DJI 2 alone in M records and tunes; muted in the middle of a take -30.1 dB on its own track, -149 dB in the mix, 1 ms after the click; two singers in S the same; remix right. `test_mics.py`, `test_ui.py`, `test_tune.py`, clicks.
  UNVERIFIED: with the real microphones; mute heard in the headphones.
- 2026-12-26: Found by the user with a real DJI microphone: it was heard, but the page showed it as off. Cause: the page's level meter (ffmpeg on JACK) hears only silence after the block size changes, which happens when the studio starts or stops
  while the page is already running. This hit all levels, not only the DJI. Now the meter starts again then. Lab, meter running first, then the vocal chain: before -180 dB, now -26 dB, also after the studio stops.
  Also: on the stage faint now means only "not connected or off", as in the design. A microphone that is on but not in use is opaque, and `VOICE` / `VOICE 2` mark the ones in use.
- 2026-12-26: TRIM, CUTS AND FADES in the mixing window of `ui_v2` (they were only on the legacy page). Drag over the tracks to choose a part: cut out or keep only this; start or end at the red line; exact times; put back; fades. The recording is never changed.
  DECIDED by the user: trimming the sound trims the picture too, see the next entry.
- 2026-12-26: DECIDED by the user: the experts' jobs are easy, so they run on Claude Sonnet and on agy's light model, to spend few tokens. `config/team.json`: all three Sonnet first, then agy `gemini-4-hydrogen-low` (the light one in Hambe's own list), then local.
  One lighting job on Sonnet: about 2200 tokens in, 430 out, 4.5 s. A lower effort setting saved nothing worth it (396 out).
  UNVERIFIED: `gemini-4-hydrogen-low` as an expert. agy is paused until 2026-12-27 08:00 as the user asked, so nothing was sent to it.
- 2026-12-26: THE CAMERA IS RECORDED WITH EVERY TAKE (the user's yes). `scripts/video.py`, written by `camera.py`: the Cam Link's own JPEG pictures, unchanged and without a look, in `video.mjpeg`, and the time of each in `video.times`. The recorder and the
  camera program meet through the file `recordings/.camera`. Without a camera the take is recorded as before and says "no picture". A trimmed mix gets its own list of pictures and shares the camera's file (hard link): nothing is copied or encoded again.
  Export window: shows the recorded picture in step with the sound, MP4 (1080p with the look and the framing of that moment, or upright 1080x1920; AAC, as loud as the MP3) and MOV (untouched pictures and 24-bit sound, to edit). PICTURE EARLIER: how much later the
  picture arrives than the sound; kept per take and used for new ones. NOT MEASURED yet on the real camera, starts at 0.
  SIZE: about 0.9 MB a picture, 1.6 GB a minute. The recorder stops when less than 8 GB are free.
  Checked: `test_trim.py` ALL OK (trimmed pictures within one picture of the sound, look of the file at most 4.4 of 255 beside the recipe); whole recordings in the lab with a pretend camera that turns white when the voice is muted: 12-32 ms beside the sound (one
  picture is 33 ms); real Cam Link, 12 s: 357 pictures, 29.97 a second, none lost, first one after 0.15 s; playback on the real page with numbered pictures: right to one picture. `test_ui.py` 44 of 44, clicks of all windows.
  UNVERIFIED: a real take with the user, the MOV in an editing program, what the Cam Link sends when the camera is off (a black picture is not kept).
- 2026-12-26: CALL MODE (the user's yes). RECORD | CALL above the mixer in the recording window. Microphone "Muse Room": `scripts/call.py`, new container `call`. TALK: voices after the compressor, no reverb, no instruments. PERFORM: the buses of the headphones. A muted
  voice or instrument is not heard in the call. SOUND LATER holds the sound back, one value for the studio camera and one for a webcam (start values 150 and 50 ms are GUESSES, to be set with a clap). While call mode is off the microphone stays, but silent.
  Camera "Muse Room": `scripts/webcam.py` in the camera program, 1280x720 with the look, through the driver v4l2loopback (on the laptop, NOT LOADED yet: needs the user's password, commands in README.md). Settings in `config/look/call.json`, not in git.
  Checked in the lab: delay asked 50 and 300 ms, measured 50.0 and 300.0; TALK is the voice before the reverb; muted voice gone; off is silent. Picture with a file in place of the driver: 30.0 a second, 60 ms on the way, look changed with a gap of 178 ms and without
  closing the camera, Cam Link pulled out: last picture, then grey, then back by itself. Live: the desktop shows the microphone, the laptop's own one stays the default. Clicks 8 of 8.
  UNVERIFIED: the driver itself, a real app (Zoom, Meet, OBS), colours in the app, the two delays, a real voice through the microphone (the receiver and the X8 were not connected).
- 2026-12-26: SIX WINDOWS (design v8 by the user): setup, film, record, mixing, spatial, export. The page part of the record window was there; built for it: TALK MODE, `"talk"` in `config/mics.json`, `POST /api/sound/talk`, no reverb on both voices, also during a take. The approved preset and `vocal.json` are not written.
  Lab, two singers: reverb (left minus right) -43 dB, in talk mode -240 dB (nothing), afterwards -42 dB again; the voice stays; a take that starts in talk mode is dry after 0.1 s; a remix of a take with a switch in it equals the mix. `test_ui` 47 of 47, `test_mics`, `test_tune`, `test_trim`, `test_camera` ok, clicks 78 of 78.
  Also: REC // A/V only when pictures of the camera really arrive, STBY // A/V only with the Cam Link plugged in; the meters are named after what they show; RECORD | CALL moved from the setup window to the record window, its TALK and PERFORM are now VOICE ONLY and FULL MIX.
  Social media buttons stay placeholders until the user has set up the connection. UNVERIFIED: talk mode with a real voice; the first real take with picture and its export, which is the next step with the user.
- 2026-12-26: SYNC. The user saw the picture behind the sound. Two causes. (1) The recording: 40 ms, measured on two claps of a real take (hands meet 32-65 and 17-48 ms after the sound); set for that take and as the default. (2) The preview of the page, about 300 ms: it assumed that the sound starts 0.4 s after PLAY,
  on the headphones it is 0.1 s. The players now tell when their sound really begins (`pw.play`), within 3 ms in the lab, and the picture allows for its own loading time.
  MP4/MOV: with a shift, about 200 of 1053 pictures were shown twice and as many left out; now none (`Film.steady`).
  Without a clap: every take also records the camera's own microphone (`camera.wav`). `video.lateness` finds how much later it has the same sound; after PICTURE EARLIER was set once on such a take, later takes set themselves. Lab: 60 ms given, 60.0 found; works with an acoustic guitar alone; says nothing when it is not clear.
  A box in the record window reminds to clap. UNVERIFIED: the camera's sound in a real take (the hub was packed away), and the first setting that teaches it.
- 2026-12-26: Unplugging a USB microphone at 23:45 stopped the clock of the whole laptop's sound, Chrome too (PipeWire 1.0.5). Pausing the headphone output started it again; the studio now does that itself after 6 s (`pw.wake`). The finding of it is tested, a real unplugging is UNVERIFIED.
- 2026-12-27: FIXED: the user's MP4 export did nothing. The page gave up on every answer after 8 s, while a video takes longer (their 35 s take: about 47 s), so the finished file was never fetched. Now the server makes the file on its own and the page asks until it is there; SAVE AGAIN downloads it once more.
  Checked on the real page in a real browser: a made-up 25 s take, 12 s to make, downloaded and identical to the file. `test_ui` 49 of 49, `test_trim` ok, clicks export 12 of 12, lab export with a recording in between ok.
- 2026-12-27: Takes can be deleted in the export window: right click on a take, or the Delete key for the chosen one. One question first (which take, size, whether saved mixes depend on it), then its folder in `recordings/` is removed for good: sound, picture and
  exported copies. Files in the browser's Downloads folder stay. NEW in the server, also for the drawer and the legacy page: a take cannot be deleted while a file of it is being made. Hambe still cannot delete.
  Checks: `test_ui` 53 of 53, clicks delete 13, export 12, record 14, recording 20, desk 26, rest 11, 0 wrong. On the real page with real mouse and key input: two made-up takes deleted, refused during an export, the 9 real takes unchanged (list of files, sizes and times compared).
- 2026-12-27: BLUETOOTH REMOTE (Ulanzi AS006, calls itself "U-Remote"). As a phone remote only its shutter works (volume up). As a Sony camera remote all five buttons have their own code, so the new container `muse-room-remote` looks like a Sony camera
  (`scripts/remote.py`, BlueZ over D-Bus, own small image `docker/remote`). What the buttons do: `scripts/routes/remote_api.py`, mapping agreed with the user. Codes found: Rec 010F/010E, Shutter 0107/0106 (half press only), AF 0115/0114, T 0245/0244, W 0247/0246 (down/up).
  The plan document had press and release swapped. LEARNED: the remote keeps the GATT handle of the service from pairing, and BlueZ gives a new one at every start: the presses were lost. The service now asks for a fixed handle, kept in `config/look/remote.json` (private, not in git).
  DONE with the real remote: pairing, waking up and reconnecting without pairing, all five buttons, the restart of the service, laptop volume not changed by the shutter. W switches the key light off below 1 % (asked for by the user), T on again.
  Checks: `test_remote` 28 of 28, `test_ui` 53 of 53, `test_light` 28 of 28, clicks remote 8, rest 11, voices 13, recording 20, tune 20, delete 13, 0 wrong.
  UNVERIFIED: REC with a real recording (no microphone was connected; it said so), AF with headphones, pairing with the button on the page, after a restart of the laptop, T and W held during a take.
- 2026-12-27: FIXED (confirmed later that day, see below): after switching the remote off and on, no button arrived. Its log showed why: the laptop had connected to it first, as to a phone remote. `remote.py` now forbids the laptop to connect by itself (Disconnect of a device that
  is not trusted) and ends a connection that the laptop started. Seen on the real remote: after hanging up, the laptop did not take it again. `test_remote` 29 of 29. Do NOT forget the remote in the laptop's Bluetooth settings, and do not connect it there.
- 2026-12-27: DONE with the real remote: switching it off and on works. The fix alone was not enough: the remote had last been connected as a phone remote and stayed silent. After one more pairing from the page (PAIR AGAIN) it came back
  by itself 10 s after it had gone, and shutter, T, W and AF arrived; the user confirmed. So pairing with the button on the page works too. LIKELY, not proven: the remote remembers the role of its last connection.
- 2026-12-27: DESKTOP APP, WIDGET, DARK MODE (asked for by the user).
  App: `app/install.sh` (menu entry, icons), `./muse_room.sh app` (Chrome `--app` window with its own profile and window name). DONE on the real desktop: the window opens and has the name `muse-room`, which the icon needs.
  Widget: rebuilt in the look of the page, with its fonts and pictures: panel under the top bar button and a card on the wallpaper, 8 tiles from `/api/status/state`. DONE in a hidden GNOME 46 with a pretend studio: light, dark, recording, off,
  all keys (with a stand-in for `muse_room.sh`), the five places of the card, error message, off and on again. On the user's own desktop the logo and lamp appeared in the top bar. UNVERIFIED there: the panel, the card, "OPEN THE APP" when the window is already open.
  Dark mode: `ui_v2/theme.js`, new colour names in `styles.css`. Light design unchanged (pictures compared before and after); text contrast measured in all six windows, three drawers and call mode, none under 3.2.
  Checks: `test_ui` 57 of 57, `test_remote` 29 of 29, clicks desk 26, recording 20, record 14, delete 13, export 12, rest 11, remote 8, 0 wrong. The legacy page has no dark mode.
- 2026-12-27: LEARNED: reloading the desktop with Alt+F2, r (which I had told the user to do) doubled everything: GNOME 46 on X11 with fractional scaling set `legacy-ui-scaling-factor` to 4 instead of 2 (Xft.dpi 480 instead of 240); the 150 % setting itself was
  untouched. Repaired by switching the display to 100 % and back to 150 % for this session (nothing saved). The instructions now say: log out and in.
- 2026-12-27: DECIDED by the user: an iPhone 17 Pro may take the place of the a7C, one camera at a time, wired: USB-C to HDMI adapter into the same Cam Link. Nothing is built yet.
  EXPECTED, UNVERIFIED: works without changes, since `camera.py` looks for the Cam Link. Phone: Blackmagic Camera app, 1080p30, Rec.709, HDMI Out = Video Feed, Clean Feed on, Limit Monitoring to HD on. In the Film window NO LOOK and RESET SLIDERS.
  The looks and the EXPOSURE and WARMTH sliders are made for S-Log2, so they are wrong for the iPhone. `config/look/delay.json` holds one delay for all cameras (a7C: 40 ms).
  PROPOSED after the first real picture: a switch A7C / IPHONE in the Film window, each with its own delay, look and sliders, and versions of the looks for Apple Log.
- 2026-12-27: ASKED by the user: the iPhone straight into the laptop with a USB-C cable. The iPhone is not a USB webcam. PROPOSED: network over the cable (Personal Hotspot by USB) and SRT from the Blackmagic Camera app to a container.
  CHECKED: `usbmuxd` 1.1.1 and the kernel driver `ipheth` are already on the laptop, and ffmpeg in `muse-room-audio` knows `srt`. UNVERIFIED: whether the phone sends SRT over the cable, the delay, the picture quality. Mind: the laptop may then
  use the phone's mobile data for its internet (set the connection to never be the default route), and `ufw` is active.
- 2026-12-27: CHOSEN by the user for the iPhone: the app Iriun Webcam over the USB cable. BUILT: `docker/iphone` (Iriun 2.9.4 for Linux, only its program, checked by SHA-256, no network), `scripts/cable.py` (relay to the laptop's usbmuxd, whose socket is new
  after every plugging in), services `iphone` and `cable` (profile `iphone`, so `start` does not need them), `./muse_room.sh iphone on|off`. DONE: `test_cable` all right, Iriun starts without a window. UNVERIFIED: a real iPhone, the picture, its size and
  format, watermark, delay. NOT BUILT: `camera.py` still only knows the Cam Link. Needs `v4l2loopback` with two cameras (20 Muse Room, 21 Iriun Webcam), by the user with sudo.
- 2026-12-27: DONE: a real iPhone 17 Pro over USB is the camera in the studio. Iriun sends 1280x720 YU12; `/live` measured 15 s: 30.08 a second, longest gap 50 ms, no message. `camera.py` takes it while the phone is on the cable and Iriun runs, otherwise the Cam Link;
  `Press` makes JPEGs with ffmpeg in about 10 ms (each picture is sent twice, because ffmpeg 6.1 holds the last one back). Takes note `camera: iphone`, own delay in `config/look/delay.json` (`iphone`, 0.1 is a GUESS), mp4 enlarged to 1080p.
  Faults found and fixed: Iriun only looks at /dev/video0 to 9 (the container maps 21 to 0); the relay's always open socket made Iriun leak connections up to its limit of 1024 after unplugging, now the socket is only there while usbmuxd is;
  libusbmuxd only notices a phone that comes later at /run/usbmuxd. Checks: `test_camera` all passed, `test_cable` all right, `test_ui` 57 of 57, `test_trim` ALL OK, pretend takes 720p and 1080p exported wide, upright and as mov.
  UNVERIFIED: a real take, the delay (clap), unplugging the real phone, colours (matrix assumed Rec. 601), a long take, `start`/`stop` with the phone. OPEN: the looks expect S-Log2, the iPhone's picture is not.
- 2026-12-27: ASKED by the user: the Blackmagic Camera app instead of Iriun, and Iriun's parts removed IF it works. BUILT: `scripts/phone.py` in the container `phone` (SRT listener on UDP 9710, encrypted, passphrase in the git-ignored `config/phone/key`), `camera.py` uses its
  pictures first, `./muse_room.sh iphone setup` (network through the cable that is never used for the internet, settings file for the app at http://172.20.10.14:9711). DONE with a pretend phone, `test_phone.py` all passed: H.264 and H.265 1080p 30 a second, 171 and 182 ms late,
  a wrong passphrase is refused, stops and comes back. UNVERIFIED: the real phone, all of it. Iriun (`docker/iphone`, `cable.py`, services `iphone` and `cable`, `Press`) stays until then.
- 2026-12-27: DONE: the real iPhone 17 Pro streams from Blackmagic Camera through its USB cable into the studio: h264 Main, 1080p, bt709, 30.04 a second over 30 s, one gap of 106 ms, no message; the laptop's internet stayed on the Wi-Fi. FOUND: the app does not send the passphrase of the
  settings file, so the encryption was replaced by a gate in `phone.py` that only lets 172.20.10.1 (the iPhone on the cable) in. The app streamed 6.5 Mbit/s, not the 40 of the file: the file now has `fps` in every size, UNVERIFIED whether that helps.
  REMOVED as asked by the user: Iriun (`docker/iphone`, `cable.py`, `test_cable.py`, services `iphone` and `cable`, `Press`, its image and volume). The second virtual camera (/dev/video21) stays until the user changes `/etc/modprobe.d/muse-room.conf`; it does no harm.
  Checks: `test_camera`, `test_phone` all passed, `test_ui` 57 of 57, `test_trim` ALL OK, clicks rest 11, desk 26, record 14, 0 wrong; pretend iPhone and Cam Link takes export wide, upright and as mov.
  UNVERIFIED: a real take with the iPhone, its delay (0.2 is a GUESS), 4K, Apple Log, recording on the phone while it streams, a long take. OPEN: the looks expect S-Log2.
- 2026-12-27: FIRST real call: Zoom in Chrome takes the microphone "Muse Room" (linked, checked with `pw-link`), and the camera "Muse Room" gives 1280x720 at 30 while call mode is on. UNVERIFIED: how it looked and sounded to the others, lip sync.
- 2026-12-27: ASKED by the user: mute the monitoring to listen to a call. DONE: key MUTE MONITOR / MONITOR MUTED in the bottom row of every window, page and app (`POST /api/sound/monitor`), which sets "headphones" in `config/vocal.json` and `config/guitar.json`; the chains follow
  without a restart. Checked during a call: links to the headphones 6 to 0 and back to 6, voice to the call and to Chrome never interrupted, Chrome's own sound stayed. The widget says MONITOR MUTED. `test_ui` 60 of 60, clicks rest 11, record 14, 0 wrong.
  Mind: while muted, git shows both files as changed. Do not commit "off".
