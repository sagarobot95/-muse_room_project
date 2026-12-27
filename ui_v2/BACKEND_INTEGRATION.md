# `ui_v2` Backend Integration Guide (Modular 4-Domain Architecture)

This document tells a developer or coding LLM how to wire the interactive 5-window studio UI in [`ui_v2/`](./) to the real `muse_room_project` backend **without coupling domains together**.

Every backend integration flows through **four isolated modules** with strict ownership boundaries:

1. **Sound** — X8 interface, PipeWire/Carla chains, EP-133 drums, recorder, takes, remix/stems, 3D binaural panner, audio export/share
2. **Camera** — Cam Link 4K / Sony a7C live stream, `.cube` LUTs & picture grading (`look.py`), `16:9` / `9:16` crop metadata, A/V render
3. **Light** — Zhiyun Molus G60 key light (and optional future background light) through `MUSE_LIGHT_HUB`
4. **Studio Agent (Chat)** — Hambe local LLM worker (`scripts/hambe.py`), message stream, undo stack, and **explicit tool calls into Sound / Camera / Light**

> **State on 2026-12-26: all steps of section 9 are built; the user made this the default page before the check with the X8. The old page is the legacy one, on `/legacy`.** Where the text below differs, this list wins:
> - Background lights work, at the user's request: `MUSE_BG_LIGHTS` in `.env` names the lamp groups of the hub that may be changed, no other lamp can be. `light.getState()` is
>   `{ configured, key, bg: [ { id, name, connected, on, brightness, kelvin, mixed } ] }`, `POST /api/light/bg` takes `{ id | "all", on?, brightness?, kelvin? }`. Hambe changes them only when the user asks, never when one expert asks another.
> - The picture is the camera's own page in a frame (`:8771/?view`), so the colour maths exists once. The five presets are real LUTs, with tabs for Fujifilm, Kodak, cinema and the picture sliders.
> - Spatial: the closer a puck is to the head, the wider the sound; the studio has no distance. There is no head tracking and no master puck. The direction is turned round in `adapters/sound.js` (studio: 90 = left).
> - No voice mute, no arming (everything is always recorded), no phantom, gain or X-Y from the page: these are on the X8. Pads and beat of the BEATS box are only for practising.
> - Bars and BPM are a time ruler: the takes have no tempo. Marks are in `markers.json` and the framing in `framing.json`, in the folder of the take.
> - Microphones: `sound.getState().mics` is `{ voice, second, secondDb, dji, mono, matched, note, matching, error, db: { sm7db, dji1, dji2 } }`, with `sm7db | dji1 | dji2` as names and `off` for no second
>   voice. `sound.useMic('voice' | 'second', mic)` and `sound.matchMic()`; `POST /api/sound/mics` and `/api/sound/mics/match`. The second voice is the track `vocal2` in remixes. The Voices card is in Setup; pictures of the microphones are still to come.
> - Design v7 (wireless microphones, right-click menu, tuning badge) is built. `mics.gear` in the same state has for each of `sm7db, dji1, dji2`: `{ role: 'vocal' | 'vocal2' | null, plugged, online, levelDb, muted, solo, why }`.
>   On the stage: click a microphone to use it as the main voice, click it again to mute it; the menu has main voice, second voice, Mute, Solo, Tune. `assets/wireless_tx.png` and `wireless_rx.png` are cut from the v7 mockup.
> - Design v8 (6-window architecture) is built: Window 1 is renamed **`SETUP VIEW`** (`#recording`), and the new **Window 3 — `RECORD VIEW` (`RECORD | A/V CAPTURE`, `#record`)** is a zoomed-in distraction-free recorder console (`assets/recorder_closeup.png`) wired to the exact same `sound` transport/marker/meter adapter and camera sync indicator (`REC // A/V` vs `REC // AUDIO`). Mixing, Spatial, and Export shift to Windows 4, 5, and 6.
> - **Talk mode** (switch in Window 3): `sound.getState().talk` (`boolean`), action `sound.setTalkMode(on)` → `POST /api/sound/talk` `{ "on": true | false }`. Built 2026-12-26: `"talk"` in `mics.json`, read by both voice chains (`vocal_chain.load`), which then leave the reverb out. `vocal.json`, the tunings and the approved preset are never written. It may be switched during a take; a take keeps what was heard.
> - `REC // A/V` and `STBY // A/V` are true statements: `camera.getState().connected` (the Cam Link is plugged in) before a take, `take.picture` (pictures have arrived) during one.
> - **Mute monitor** (`#nav-monitor`, bottom row, every window): `sound.getState().monitor` (`boolean`), action `sound.setMonitor(on)` → `POST /api/sound/monitor` `{ "on": true | false }`. Only the live sound in the headphones; takes, the call's microphone and played takes go on.
> - The call switch (`#call-bar`: RECORD | CALL, VOICE ONLY | FULL MIX) is in Window 3. In the API these are still `talk` and `perform`; `talk` in call mode is not talk mode.
>   Every singer is one mono track. The receiver must be set to S (its own channel for each transmitter) only when two singers wear one each.
>   Tune sends the event `muse:tune` on `document`, with `{ action: 'tune', target }`, and opens tune mode; for the beats it asks Hambe. Faint always means not connected or switched off; with several microphones on, `VOICE` and `VOICE 2` mark the ones in use. `.is-tuning` on the part shows `TUNING` and `tunePulse`.
>   `sound.mute('vocal' | 'vocal2', on)`: out of the headphones and the live mix; the voice's own track is still recorded.
> - Tune mode: `sound.getState().tune` is `{ stage: idle | listening | working | ready | failed, slot, phase, phase_left, notes, sliders, playing, busy, name, error, saved, used }`; actions in `sound.tune`:
>   `start, again, cancel, hear, adjust, save, use, remove` (`POST /api/sound/tune/…`). The page only shows the steps; `scripts/tune.py` works out the sound.
> - Trim, cuts and fades: `sound.setEdit({ cuts: [[from, to]], fade_in, fade_out })`, in seconds of the take. They apply to the picture of a take too.
> - Picture of a take: `take.video`, `take.delay`, shown by `camera.takeUrl(name)` in an iframe that is told `{ clock: { at, playing, delay } }`; `camera.setDelay(take, ms)`. Formats `mp4` and `mov` in `sound.prepare`, progress in `state.making` (0 to 1). `GET /api/sound/prepare/…` answers within about 4 seconds: `{ making }` while the file is being made (ask again), then `{ file, size }`.
> - Reminder to clap: `#clap-box` in Window 3, only in record mode and with the camera connected; `CLAP NOW` during the first 15 seconds of a take with picture.
> - Call mode: `adapters/call.js` (`MUSE.callMode`), `GET /api/call/state`, `POST /api/call/set { on, sound: "talk" | "perform", delay }`.
> - Not built: posting to Instagram, TikTok and YouTube.
> - Extra files: `studio.css` (additions), `fonts.css` with local fonts, `adapters/mock.js` (the pretend studio of `?mock=1`), `scripts/routes/`, `scripts/test_ui.py`.

> **Repo rules (from `PROGRESS.md`)**
> - Everything runs in Docker. Do **not** `apt`/`pip` install on the host.
> - This repo is **public**. Never commit recordings, tokens, `.env` files, private Drive links, or hardware serials/IP addresses.
> - Keep [`scripts/ui.html`](../scripts/ui.html) working until `ui_v2` is verified end-to-end.
> - Respect `config/presets/vocal-crisp-approved-2026-12-24.json` and `config/presets/guitar-approved-2026-12-24.json`. Do not alter them automatically.

---

## 1. Architecture & Dependency Boundaries

```mermaid
flowchart LR
    UI["ui_v2 Views (W1-W5 + Chat Drawer)"]

    subgraph Adapters["ui_v2/adapters/ (Single Integration Layer)"]
        SA["sound.js"]
        CA["camera.js"]
        LA["light.js"]
        HA["chat.js"]
    end

    subgraph Backend["Docker Backend Services (Strictly Separated)"]
        S["Sound Domain<br/>audio_boot / vocal_chain / guitar_mix<br/>recorder / remix / spatial / edit / share"]
        C["Camera Domain<br/>camera.py (:8771) / look.py<br/>(Cam Link 4K + .cube LUTs)"]
        L["Light Domain<br/>light.py<br/>(MUSE_LIGHT_HUB -> Molus G60)"]
        H["Chat Domain<br/>hambe.py + experts.py<br/>(Local LLM worker)"]
    end

    UI --> SA & CA & LA & HA
    SA -->|"/api/sound/* (or legacy :8770)"| S
    CA -->|":8771 + /api/camera/*"| C
    LA -->|"/api/light/*"| L
    HA -->|"/api/chat/*"| H

    H -.->|"validated tool calls"| S
    H -.->|"validated tool calls"| C
    H -.->|"validated tool calls"| L
```

### Hard Rules for Keeping Modules Separated
- **No cross-imports between domain adapters** on the frontend (`sound.js` must not import `camera.js` or `light.js`, etc.). Only `app.js` (the view orchestrator) reads combined snapshots from all four.
- **No hardware assumptions inside UI rendering**: Each adapter exposes a `subscribe(fn)` / `getState()` / `commands` interface and can run in **mock mode** (`?mock=1` or when a service is offline) so any single module failing never breaks the other three.
- **Chat never mutates hardware state directly**: `hambe.py` sends structured requests to the Sound, Camera, and Light module handlers (the same functions HTTP routes call). Live audio changes continue to require explicit user confirmation (`chat_apply`), and all reversible actions return an `undo` token.
- **Camera runs on its own process/port (`:8771`)** so video frame drops or USB unplugs never block audio metering or recording.

---

## 2. Recommended File Layout

### Frontend (`ui_v2/`)
Keep `app.js` focused on UI rendering/interactions and isolate I/O under `ui_v2/adapters/`:

```text
ui_v2/
├── index.html
├── styles.css
├── assets/
├── adapters/
│   ├── transport.js     # shared fetch/POST helper, timeout, error normalization, ?mock=1 switch
│   ├── sound.js         # Sound state + actions (real API or mock fallback)
│   ├── camera.js        # Camera stream URL, LUT/look state, crop state, video export
│   ├── light.js         # Key light (and optional BG light) state + throttled dimmer writes
│   └── chat.js          # Hambe polling/SSE, ask/undo/apply, status indicator
├── app.js               # Pure view logic bound to adapters
└── BACKEND_INTEGRATION.md
```

### Backend (Modularizing `scripts/ui_server.py`)
`scripts/ui_server.py` currently combines HTTP routing with audio, light, look, and chat calls. For clean LLM maintenance, extract thin domain routers behind the existing server (keeping legacy endpoints working):

```text
scripts/
├── routes/                  # PROPOSED: thin HTTP adapter modules
│   ├── sound_api.py         # wraps recorder, remix, spatial, edit, share, guitar_mix, meters
│   ├── camera_api.py        # proxies/exposes camera.py (:8771), look.py, crop/render jobs
│   ├── light_api.py         # wraps light.py (Molus G60 ONLY)
│   └── chat_api.py          # wraps Chat queue, hambe.py status, undo/apply dispatch
├── ui_server.py             # mounts /api/sound/*, /api/camera/*, /api/light/*, /api/chat/* + legacy aliases
├── camera.py                # existing (:8771) — Cam Link 4K MJPEG + WebGL LUTs
├── look.py                  # existing — shared look.json + .cube LUT loader
├── light.py                 # existing — MUSE_LIGHT_HUB HTTP client (key light only)
├── hambe.py                 # existing — local LLM chat worker
├── recorder.py              # existing — ffmpeg JACK 8-ch capture + timeline.json
├── remix.py                 # existing — offline dry-track remixing + lift + tone
├── spatial.py               # existing — 7th-order IEM binaural rendering
├── edit.py                  # existing — trim/cuts/fades + Timeline mapping
└── share.py                 # existing — wav/flac/m4a/aiff/mp3 export
```

> **Static serving note**: `ui_server.py` currently serves `PAGE = "/work/scripts/ui.html"`. To preview `ui_v2` from `:8770` without replacing `ui.html`, serve `ui_v2/` under `/v2/` (with strict path allow-listing against `..` traversal) and preserve `HOSTS = {"127.0.0.1:8770", "localhost:8770"}` + `X-Frame-Options: DENY`.

---

## 3. Unified Adapter Contract Pattern

Every frontend adapter implements the same small interface:

```js
/**
 * @template S
 * @typedef {Object} ModuleAdapter
 * @property {string} name                     // "sound" | "camera" | "light" | "chat"
 * @property {() => S} getState                // last snapshot
 * @property {() => boolean} isAvailable       // false when service offline/unconfigured
 * @property {(cb: (s: S) => void) => () => void} subscribe
 * @property {() => void} start                // begin polling / SSE
 * @property {() => void} stop                 // cleanup timers/streams
 */
```

- **Polling cadence** (matching the existing `ui_server.py` model, zero extra deps):
  - `sound`: `100–150 ms` for live meters when Window 1/3/4/5 visible; `1000 ms` otherwise (or split `/api/sound/meters` fast vs `/api/sound/state` slow).
  - `camera`: health/look every `1500 ms`; video stream direct from `:8771/live` (only opened while Window 2 or Window 5 is visible so Cam Link reads zero frames when hidden).
  - `light`: `2000 ms` (plus optimistic local update while dragging a dial; throttle POSTs to `120–150 ms`).
  - `chat`: `1000 ms` when idle or `500 ms` while `status === "thinking"`.

- **Error envelope** (consistent across all 4 domains):
  ```json
  { "error": "Human-readable message shown in UI toast or status bar", "code": "refused" }
  ```

---

## 4. Module 1 — Sound Module

### Owns
- Hardware connectivity (`x8`, `ep133`, `vocal_chain`, `band_chain`, `headphones`)
- Live input/bus peak levels (`voice`, `marshall`, `acousticL`, `acousticR`, `drumsL`, `drumsR`, `vocalL`, `vocalR`, `bandL`, `bandR`, `mix`)
- Per-channel online/offline, mute, solo, arm, level, tone EQ
- Recording transport (`start`, `stop`, elapsed seconds, markers)
- Takes list, playback (`play`, `pause`, `seek`, `stop_play`), waveform data (`/api/wave/<take>`)
- Remix sessions (stems, lift, tone, edit cuts/fades, save as new take)
- 3D Binaural spatial scene (`on`, per-stem `az`, `el`, `width` / `dist`)
- Audio bounce/export (`wav`, `flac`, `m4a`, `aiff`, `mp3`)

### State Shape (`sound.getState()`)
```json
{
  "available": true,
  "testing": false,
  "sampleRate": 48000,
  "bitDepth": 32,
  "blockSize": 512,
  "devices": {
    "x8": true,
    "ep133": true,
    "vocal_chain": true,
    "band_chain": true,
    "headphones": true
  },
  "channels": {
    "vocal":    { "online": true, "armed": true,  "muted": false, "solo": false, "db": 0,  "levelDb": -14.2 },
    "electric": { "online": true, "armed": false, "muted": false, "solo": false, "db": -2, "levelDb": -18.5 },
    "acoustic": { "online": true, "armed": true,  "muted": false, "solo": false, "db": -1, "levelDb": -16.0 },
    "beats":    { "online": true, "armed": false, "muted": false, "solo": false, "db": -3, "levelDb": -22.1 }
  },
  "take": { "state": "idle", "name": "", "seconds": 0, "notes": [] },
  "takes": [],
  "player": { "name": "", "playing": false, "position": 0, "length": 0, "remix": null }
}
```

### Mapping to Existing Backend (`scripts/ui_server.py`, `:8770`)

| `ui_v2` Action | Proposed Clean Endpoint | Existing Backend Endpoint | Notes / Gaps |
|---|---|---|---|
| Poll state & meters | `GET /api/sound/state` | `GET /api/state` | Return only sound keys (split from `light`/`look`/`chat`). |
| Start recording | `POST /api/sound/record` `{ name }` | `POST /api/record` `{ name }` | Existing. |
| Stop recording | `POST /api/sound/stop` | `POST /api/stop` | Existing. |
| Context-menu **Mute / Solo** (W1) | `POST /api/sound/channel` `{ id, muted?, solo?, armed?, db? }` | `POST /api/guitar`, `POST /api/drums` | **Gap**: existing API toggles guitar (`acoustic`/`marshall`/`both`) and `drums` (`on`/`off`/`up`/`down`), not per-channel `vocal` mute or solo. Add handler in `sound_api.py` (or route solo/mute to open remix while in W3/W4). |
| Load take waveform (W3/W5) | `GET /api/sound/wave/:name` | `GET /api/wave/:name` | Existing. Return array of normalized floats. |
| Play / pause / seek / stop | `POST /api/sound/play` / `pause` / `seek` / `stop_play` | `POST /api/play` / `pause` / `seek` / `stop_play` | Existing. |
| Open remix (W3/W4) | `POST /api/sound/remix` `{ name }` | `POST /api/remix` `{ name }` | Existing. |
| Stem mute / solo / fader / tone / edit | `POST /api/sound/remix/set` `{ settings }` | `POST /api/remix_set` `{ settings }` | Existing. **Note**: backend keys are `voice`, `acoustic`, `marshall`, `drums` (UI label `electric` maps to `marshall`; `beats` maps to `drums`). |
| Spatial 3D puck move (W4) | `POST /api/sound/remix/set` `{ settings: { space: ... } }` | `POST /api/remix_set` | Existing `spatial.py` uses `az` (`-180..180`), `width` (`0..180`), `el` (`-40..90`). **Gap**: `ui_v2` shows `dist` (`0.6..3.0M`); either map `dist` → `width`/gain attenuation in the adapter or add `dist` support to `spatial.py`. |
| Save remix as new take | `POST /api/sound/remix/save` | `POST /api/remix_save` | Existing. |
| Delete take | `POST /api/sound/delete` `{ name }` | `POST /api/delete` `{ name }` | Existing. Removes the whole folder of the take. Refused (409) while it is recorded, saved or exported. In the page: takes drawer, and in W5 right click or the Delete key. |
| Export audio (`wav`/`mp3`/etc.) | `GET /api/sound/prepare/:take/:ver/:fmt` + `/file/...` | `GET /api/prepare/...` + `GET /api/file/...` | Existing (`share.py`). `ver` is `mix` or `mix_speakers`. |
| Drop live marker (`MARK`) | `POST /api/sound/marker` | *Not implemented* | **Gap**: append `{ sample, timeSec }` to `timeline.json`. |
| Hardware offline `0.5` opacity | Derived from `devices` + `levels < -160` | `GET /api/state` | Existing (`OFF on X8` detection already in `ui.html`). |

### Critical Naming Map (`ui_v2` ↔ Backend)
| `ui_v2` ID | Backend key (`ui_server.py` / `remix.py` / `spatial.py`) |
|---|---|
| `vocal` | `voice` |
| `electric` | `marshall` |
| `acoustic` | `acoustic` |
| `beats` | `drums` |

Keep this mapping **exclusively inside `ui_v2/adapters/sound.js`** so neither the UI nor other modules know about backend naming quirks.

---

## 5. Module 2 — Camera Module

### Owns
- Capture device readiness (Cam Link 4K / Sony a7C — **never** open the laptop webcam in backend Docker)
- Live preview stream (`http://127.0.0.1:8771/live` via `camera.py`)
- Color look / `.cube` LUT selection and sliders (`look.py`, saved in `/work/config/look/look.json`)
- Framing crop settings for vertical export (`aspect`: `"16:9"` | `"9:16"`, `cropX`: `0..100` center percent)
- Future Phase 3 video capture & A/V muxed export (`MP4 4K`, `MOV PRORES`) aligned using `timeline.json` (`started_unix` / `started_monotonic`)

### State Shape (`camera.getState()`)
```json
{
  "available": true,
  "ready": false,
  "device": "Cam Link 4K",
  "streamUrl": "http://127.0.0.1:8771",
  "format": { "width": 1920, "height": 1080, "fps": 30 },
  "look": { "lut": "", "strength": 100, "exposure": 0, "contrast": 0, "highlights": 0, "shadows": 0, "fade": 0, "saturation": 0, "warmth": 0 },
  "availableLuts": [],
  "activePreset": "warm",
  "framing": { "aspect": "16:9", "cropX": 50 },
  "recordingVideo": false,
  "renderJob": { "status": "idle", "progress": 0, "format": "mp4_4k", "etaSec": 12 }
}
```

### Mapping to Existing Backend (`scripts/camera.py` `:8771` & `scripts/look.py`)

| `ui_v2` Feature | Proposed Clean Endpoint | Existing Backend Endpoint | Notes / Gaps |
|---|---|---|---|
| Camera readiness | `GET /api/camera/ready` | `GET http://127.0.0.1:8771/ready` | Existing. Only opens capture device while watched. |
| Live video feed (W2) | Embed/fetch `:8771/live` (or `<iframe>` `:8771/`) | `GET :8771/live` | Existing MJPEG/length-prefixed stream. Fall back to `assets/cam_performer.jpg` or browser `getUserMedia` only when `?mock=1` or Cam Link offline. |
| List `.cube` LUTs | `GET /api/camera/luts` | `GET :8771/luts` & `/lut/:name` | Existing (`look.lut_files()`). |
| Apply LUT / look (W2) | `POST /api/camera/look` `{ lut?, strength?, exposure?, contrast?, warmth?, saturation?, ... }` | `POST /api/look` (on `:8770`) | Existing. Both `camera.py` (GPU WebGL) and `look.py` (CPU export) share `config/look/look.json`. |
| UI 5-switch filter strip | Map presets (`natural`, `warm`, `noir`, `teal-orange`, `vintage16`) → `look` recipes | `POST /api/look` | Define preset map inside `camera.js`: e.g., match `.cube` filename if present, else set numeric `look.py` parameters (`contrast`, `warmth`, `saturation`, `fade`). |
| Draggable `9:16` crop (`cropX`) (W5) | `POST /api/camera/framing` `{ aspect, cropX }` | *Not implemented* | **Gap**: persist `{ aspect, cropX }` per take (e.g. `export.json` in take folder). ffmpeg crop formula for `1920×1080` → `9:16`: `cropW = 608`, `x = clamp(round(cropX/100 * srcW - cropW/2), 0, srcW - cropW)`. |
| Video export (`MP4 4K`, `MOV PRORES`) (W5) | `POST /api/camera/export` `{ take, format, aspect, cropX }` | *Not implemented* | **Gap**: Phase 3. Mux take's mixed audio + aligned video (`Timeline.source(...)` from `edit.py`) + `look.develop` + horizontal crop. |
| Direct Share (`INSTAGRAM`, `TIKTOK`, `YOUTUBE`) | `POST /api/camera/share` `{ take, platform, file }` | Manual fallback (`share.py`) | **Gap**: Phase 6. Keep WhatsApp Web download fallback until platform drafts are verified. |

> **CSP / CORS note**: If `ui_v2` on `:8770` reads `:8771/live` directly via `fetch`, either proxy `/api/camera/live` through `ui_server.py` (preferred — single origin, no CORS needed) or explicitly allow `Origin: http://127.0.0.1:8770` on `camera.py`.

---

## 6. Module 3 — Light Module

### Owns
- Key light state (`on`, `brightness` `0–100`, `kelvin` `2700–6500` in steps of `100 K`) via `scripts/light.py` → `MUSE_LIGHT_HUB`
- Optional future `bg_light` channel if added to `studio_light_hub`

### Safety Constraint (from `scripts/light.py`)
> Only control the studio key light (Zhiyun Molus G60) and the lamp groups named in `MUSE_BG_LIGHTS`. The light hub also controls other home lamps — **never expose or send commands for those**.

### State Shape (`light.getState()`)
```json
{
  "available": true,
  "configured": true,
  "key": { "on": true, "brightness": 80, "kelvin": 4300, "reachable": true },
  "bg":  { "available": false, "on": false, "brightness": 45, "kelvin": null }
}
```

### Mapping to Existing Backend (`scripts/light.py`)

| `ui_v2` Control | Proposed Clean Endpoint | Existing Backend Endpoint | Notes / Gaps |
|---|---|---|---|
| Read light state | `GET /api/light/state` | `GET /api/state` → `.light` | Returns `null` when `MUSE_LIGHT_HUB` is unset in `.env`. |
| `KEY LIGHT` rotary dial (W2) | `POST /api/light/key` `{ on?, brightness?, kelvin?, wait? }` | `POST /api/light` `{ on?, brightness?, kelvin?, wait? }` | Existing. `brightness: 0` sets `on: false`. Throttle drag updates to `120–150 ms`; send final value with `wait: false` (or `true` on pointerup). |
| `BG LIGHT` rotary dial (W2) | `POST /api/light/bg` `{ id, on?, brightness?, kelvin? }` | `POST /api/light_bg` | Built 2026-12-26 (`light.Group`): two upright sliders for each group in `MUSE_BG_LIGHTS`. Empty: "NOT CONFIGURED". |

---

## 7. Module 4 — Chat Assistant Module (Hambe)

### Owns
- Conversation message list (`id`, `who`, `text`, `did[]`, `undo`, `proposal`)
- Worker status (`"ready"` | `"starting"` | `"thinking"` | `"off"`)
- Sending user prompts and cancelling/queuing while a take records
- Undo tokens for reversible changes (remix, light, look)
- Explicit user confirmation gate (`chat_apply`) for **live sound** changes

### State Shape (`chat.getState()`)
```json
{
  "available": true,
  "status": "ready",
  "messages": [
    { "id": 1, "who": "you", "text": "Route vocal & acoustic to Mixer ch 1-2" },
    { "id": 2, "who": "hambe", "text": "Done. Levels armed at -12 dB.", "did": ["Key light 80%"], "undo": true, "proposal": null }
  ]
}
```

### Mapping to Existing Backend (`scripts/hambe.py` & `ui_server.py`)

| `ui_v2` Action | Proposed Clean Endpoint | Existing Backend Endpoint | Notes |
|---|---|---|---|
| Poll messages & status | `GET /api/chat/state` | `GET /api/state` → `.chat` | Existing. |
| Send message (`SEND` button) | `POST /api/chat/ask` `{ text }` | `POST /api/chat` `{ text }` | Existing. Refused while recording a take. |
| Undo action | `POST /api/chat/undo` `{ id }` | `POST /api/chat_undo` `{ id }` | Existing. Restores `before` remix settings and/or `light` snapshot. |
| Approve live sound change | `POST /api/chat/apply` `{ id }` | `POST /api/chat_apply` `{ id }` | Existing. Never auto-apply live audio changes. |
| Worker protocol (internal) | `/api/chat/{ready,starting,off}`, `/api/chat/say`, `/api/chat/busy` | Same | Existing (called only by `hambe.py`, never by the browser). |

### How Hambe Calls the Other 3 Modules (Tool Boundary)
When expanding `hambe.py` to control the new `ui_v2` features, expose **domain-scoped tools** that call the exact same backend handlers as HTTP routes:

| Tool Group | Allowed Actions | Auto-apply or Confirm? |
|---|---|---|
| `sound.*` | `open_remix`, `set_remix`, `set_spatial`, `list_takes` | Auto-apply (with `undo` snapshot) |
| `sound.live.*` | `set_guitar`, `set_drums`, `set_channel_mute`, `set_gain` | **Propose + user click (`chat_apply`)** |
| `camera.*` | `set_look`, `set_preset`, `set_framing` (`aspect`, `cropX`) | Auto-apply (with `undo` snapshot) |
| `light.*` | `set_key_light` (`on`, `brightness`, `kelvin`) | Auto-apply (with `undo` snapshot) |

This keeps `hambe.py` free of direct PipeWire, V4L2, or HTTP-hub code, and guarantees the UI always displays the exact diff in `message.did`.

---

## 8. Window-by-Window Binding Matrix

| Window | UI Element / Action | Adapter | Backend Call |
|---|---|---|---|
| **W1 Recording** | Gear online/offline (`opacity: 0.5`) | `sound` | `devices` + `levels < -160` |
| **W1 Recording** | Right-click / long-press Mute, Solo, Arm | `sound` | `POST /api/sound/channel` *(to add)* |
| **W1 Recording** | Mixer screen waveform, 6-ch + L/R meters | `sound` | `levels` polling (`100–150 ms`) |
| **W1 Recording** | `REC` / `STOP` / `MARK` | `sound` | `POST /api/sound/record` / `stop` / `marker` *(to add)* |
| **W1 Recording** | `BEATS` pads / fader | `sound` | UI Web Audio preview or `POST /api/drums` level |
| **W2 Film** | Live video monitor (`CAM 01`) | `camera` | `http://127.0.0.1:8771/live` (proxied or iframe) |
| **W2 Film** | 5 LUT filter switches (`NATURAL`..`VINTAGE 16MM`) | `camera` | `POST /api/camera/look` → `/api/look` |
| **W2 Film** | `KEY LIGHT` rotary dial | `light` | `POST /api/light/key` → `/api/light` |
| **W2 Film** | `BG LIGHT` rotary dial | `light` | `POST /api/light/bg` *(future / show offline if unset)* |
| **W3 Mixing** | `TAKES` scrollable list | `sound` | `takes` + `POST /api/sound/remix` |
| **W3 Mixing** | Scrubber bar, `PLAY`, `STOP`, `LOOP`, `RECORD` | `sound` | `play`, `pause`, `seek`, `record`, `stop` |
| **W3 Mixing** | 5 stem waveforms, `M`/`S`, fader, live meters | `sound` | `GET /api/wave/:name` + `POST /api/remix_set` |
| **W4 Spatial** | `BINAURAL ON` toggle | `sound` | `POST /api/remix_set` `{ space: { on } }` |
| **W4 Spatial** | Draggable 3D pucks (`AZ`, `DIST`, `EL`) | `sound` | `POST /api/remix_set` `{ space: { <stem>: { az, el, width } } }` |
| **W5 Export** | Video preview + LUT + light state | `camera` + `light` | Read-only composition in `app.js` |
| **W5 Export** | `16:9` / `9:16` switch + draggable `cropX` | `camera` | `POST /api/camera/framing` *(to add)* |
| **W5 Export** | `WAV` / `MP3` export | `sound` | `GET /api/prepare/:take/:ver/:fmt` + `/file/...` |
| **W5 Export** | `MP4 4K` / `MOV PRORES` export | `camera` (+ `sound` mix file) | `POST /api/camera/export` *(Phase 3)* |
| **W5 Export** | `INSTAGRAM` / `TIKTOK` / `YOUTUBE` share | `camera` | `POST /api/camera/share` *(Phase 6; manual fallback now)* |
| **All Views** | `CHAT` sidebar + mobile `CHAT ✦` drawer | `chat` | `GET /api/state` → `.chat`, `POST /api/chat`, `chat_undo`, `chat_apply` |

---

## 9. Recommended Implementation Order (for an LLM)

Work in small, independently testable PRs/commits:

1. **Create `ui_v2/adapters/` in mock mode first** (`transport.js`, `sound.js`, `camera.js`, `light.js`, `chat.js`). Refactor `app.js` to talk only to adapters with zero visual changes. Verify `?mock=1` matches current behavior across all 5 windows.
2. **Add `/v2/` static hosting in `scripts/ui_server.py`** (keep `/` serving `scripts/ui.html`). Add clean `/api/sound/*`, `/api/camera/*`, `/api/light/*`, `/api/chat/*` route wrappers delegating to the existing functions. Do not break legacy `/api/*` paths.
3. **Connect `chat.js` and `light.js` first** (smallest surface area: `chat` ask/undo/apply + Molus G60 `KEY LIGHT`; keep `BG LIGHT` explicitly offline/dimmed when not configured).
4. **Connect `sound.js`** (meters, device online/offline `0.5` ghosting, record/stop, takes list, W3 stem remix/waveform/scrubber, W4 spatial pucks, W5 audio export). Add missing `POST /api/sound/channel` (per-channel live mute/solo) and `POST /api/sound/marker`.
5. **Connect `camera.js`** (proxy or embed `:8771/live`, map the 5 LUT switches to `look.py` presets, persist `{ aspect, cropX }` framing JSON). Defer ffmpeg muxed video export (`MP4`/`MOV`) and social drafts until Cam Link 4K is active.
6. **Update `hambe.py` tool registry** to expose domain-scoped `sound.*`, `camera.*`, and `light.*` calls returning structured `did` diffs + `undo` snapshots.
7. **Cut over** `/` in `ui_server.py` from `ui.html` to `ui_v2/index.html` only after manual studio checks pass.

---

## 10. Verification Checklist

- [x] **Isolation test**: Stop `camera.py` (or unplug Cam Link) → Recording, Mixing, Spatial, Light, and Chat keep working; Film View falls back cleanly to offline state.
- [x] (answer of the hub replaced in the browser) **Isolation test**: Unset `MUSE_LIGHT_HUB` in `.env` → Light module reports `configured: false`; no errors in console; other 3 domains unaffected.
- [x] (shown after 18 s) **Isolation test**: Stop `hambe.py` → Chat shows `off`; Sound, Camera, and Light remain fully responsive.
- [ ] **Existing backend test suite** still passes inside Docker:
  - `docker compose exec -T ui python3 /work/scripts/test_light.py`
  - `docker compose exec -T ui python3 /work/scripts/test_camera.py` (when camera container/device present)
  - `docker compose exec -T hambe python3 /work/scripts/test_hambe.py`
- [ ] **Security check**: `ui_server.py` only binds `127.0.0.1`, refuses unknown `Host` headers, blocks path traversal under `/v2/`, and never exposes home lamps on `MUSE_LIGHT_HUB`.
- [x] (in the pretend studio, not on a real phone) **Responsive check**: Desktop (`1440×680` & `1440×810`), tablet (`768×1024`), and phone (`390×844`) — no overlapping bars, draggable `9:16` crop and 3D pucks work with touch.

## Bluetooth remote (`adapters/remote.js`, `scripts/routes/remote_api.py`)

| Action | Address | Notes |
|---|---|---|
| State | `GET /api/remote/state` | `{ running, connected, paired, pairing, battery, trouble, name, said: { id, text, ok } }`. `said` is what the last button did; the page shows it when `id` changes. |
| Pair | `POST /api/remote/pair` `{ on }` | Open for 2 minutes. The old remote is forgotten. |
| Name of the next take | `POST /api/remote/name` `{ name }` | The page sends it, REC on the remote uses it. |
| For `remote.py` only | `POST /api/remote/button` `{ button, down }`, `POST /api/remote/status` | |

## Status for the widget, light and dark (`theme.js`, `scripts/routes/status_api.py`)
| What | Request | Notes |
|---|---|---|
| Status in short words | `GET /api/status/state` | `{ look: page\|on\|recording\|saving, text, seconds, marks, foot, dark, tiles: [{ id, name, text, lamp: on\|idle\|off, art }] }`. Read by the desktop widget every 3 s. |
| Light or dark | `GET /api/status/theme`, `POST /api/status/theme` `{ dark }` | Kept in `config/look/page.json`. The page also keeps a copy in the browser. |

Dark mode is `<html data-theme="dark">`. Colours: words on the casing use `--ink` and `--ink-soft`, never `--stroke-black` (that is for lines and black plates); the raised side of a panel is `--edge`.
