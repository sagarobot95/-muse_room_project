/* ==========================================================================
   THE MUSE ROOM PROJECT: the five windows and the chat.
   Everything shown comes from the four adapters (sound, camera, light, chat) and every control goes back to them. No other file is needed to
   understand what the page does; how it talks to the studio is in adapters/. Try it without any device: /v2/?mock=1
   ========================================================================== */

(() => {
  'use strict';
  const { sound, camera, light, chat, callMode, remote } = MUSE;
  const $ = (id) => document.getElementById(id);
  const VIEWS = ['recording', 'film', 'record', 'mixing', 'spatial', 'export'];
  const STEMS = {
    vocal: { num: '01', name: 'VOCAL', color: '#EB4D28', channel: 'CH 3' },
    vocal2: { num: '1B', name: 'SECOND VOICE', color: '#D9869B', channel: '' },
    electric: { num: '02', name: 'ELECTRIC GUITAR', color: '#E8C170', channel: 'CH 4' },
    acoustic: { num: '03', name: 'ACOUSTIC GUITAR', color: '#C86A2B', channel: 'CH 5/6' },
    beats: { num: '04', name: 'BEATS', color: '#9BA3AD', channel: 'USB' },
  };
  const MASTER = { num: '05', name: 'MASTER', color: '#EB4D28' };

  // What only this page knows. Everything else is asked from the adapters.
  const view = {
    active: VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'recording',
    trim: false, from: null, to: null,                   // trimming: whether its tools are open, and the part chosen on the tracks, in seconds of the take
    drawer: null, stem: 'vocal', tune: 'vocal', tuneName: '', loop: false, scrub: null, rack: 'presets', compare: false, grid: false,
    take: null,                                         // name of the take in the lists; the open one when there is one
    aspect: '16:9', cropX: 50, format: 'mp3', version: 'mix', exporting: false,
    flow: false, clicks: localStorage.museClicks !== 'off', name: localStorage.museName || '', bpm: 100, practice: false, step: 0,
  };
  const S = () => sound.getState();
  const recording = () => S().take.state !== 'idle';
  const player = () => S().player;
  const remix = () => { const p = player(); return p && p.remix && p.remix.ready ? p.remix : null; };

  // ---- Small helpers ----
  const el = (tag, className, text) => { const e = document.createElement(tag); if (className) e.className = className; if (text !== undefined) e.textContent = text; return e; };
  const button = (className, text, click, more = {}) => Object.assign(el('button', className, text), { type: 'button', onclick: click, ...more });
  const pressed = (e, on, className = 'is-active') => { e.classList.toggle(className, !!on); e.setAttribute('aria-pressed', !!on); };
  const text = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  const pad = (n) => String(Math.floor(n)).padStart(2, '0');
  const clock = (s) => `${pad(s / 3600)}:${pad((s % 3600) / 60)}:${pad(s % 60)}`;
  const short = (s) => `${Math.floor(s / 60)}:${pad(s % 60)}`;
  const signed = (v, unit) => `${v > 0 ? '+' : ''}${Math.round(v * 10) / 10}${unit}`;
  const height = (db) => Math.max(0, Math.min(1, (db + 60) / 60));
  const rgba = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16}, ${(n >> 8) & 255}, ${n & 255}, ${a})`; };
  const seen = {};
  /** Runs draw only when what it shows has changed. Without this, a click could land on a button that was just replaced. */
  const once = (key, value, draw) => { const v = JSON.stringify(value); if (seen[key] !== v) { seen[key] = v; draw(); } };

  let toastTimer = 0;
  function toast(message) {
    $('hw-toast').textContent = message;
    $('hw-toast').classList.add('is-visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $('hw-toast').classList.remove('is-visible'), Math.max(2400, message.length * 65));
  }
  MUSE.failed = (e) => toast(e.message);
  /** Does something in the studio and shows why when it is refused. */
  const act = async (what, done) => { try { const r = await what(); if (done) toast(done); return r; } catch (e) { toast(e.message); return null; } };

  // ---- Sounds of the page itself. Never while a take is recorded or something plays. ----
  let audio = null;
  const quiet = () => recording() || !!(player() && player().playing);
  const context = () => { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); if (audio.state === 'suspended') audio.resume().catch(() => {}); return audio; };
  function tone(from, to, seconds, volume, type = 'sine') {
    const c = context(), o = c.createOscillator(), g = c.createGain(), t = c.currentTime;
    o.type = type;
    o.frequency.setValueAtTime(from, t);
    o.frequency.exponentialRampToValueAtTime(to, t + seconds);
    g.gain.setValueAtTime(volume, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + seconds);
    o.connect(g).connect(c.destination);
    o.start(t);
    o.stop(t + seconds);
  }
  function hiss(seconds, volume, type, frequency) {
    const c = context(), b = c.createBuffer(1, c.sampleRate * seconds, c.sampleRate), s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain(), d = b.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    s.buffer = b;
    f.type = type;
    f.frequency.value = frequency;
    g.gain.setValueAtTime(volume, c.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, c.currentTime + seconds);
    s.connect(f).connect(g).connect(c.destination);
    s.start();
  }
  const click = (f = 700) => { if (view.clicks && !quiet()) tone(f, f, 0.03, 0.03); };
  const DRUMS = { kick: () => tone(140, 40, 0.2, 0.3), bass: () => tone(92, 40, 0.2, 0.3, 'triangle'), snare: () => hiss(0.12, 0.18, 'bandpass', 1200), clap: () => hiss(0.12, 0.18, 'bandpass', 1900),
    hat: () => hiss(0.05, 0.1, 'highpass', 6800), oh: () => hiss(0.18, 0.12, 'highpass', 6800), tom: () => tone(190, 105, 0.1, 0.14, 'triangle'), rim: () => tone(620, 340, 0.1, 0.14, 'triangle'), fx: () => tone(520, 290, 0.1, 0.1, 'square') };
  const drum = (name) => { if (!quiet()) DRUMS[name](); };

  let beat = 0;
  function practice(on) {
    if (on && quiet()) return toast('The practice loop is silent while you record or listen.');
    clearInterval(beat);
    view.practice = on;
    view.step = 0;
    const tick = () => {
      if (quiet()) return practice(false);
      if (view.step % 4 === 0 || view.step === 6) drum('kick');
      if (view.step % 4 === 2) drum('snare');
      drum('hat');
      document.querySelectorAll('.beats-step-dot').forEach((d, i) => d.classList.toggle('is-current', i === view.step));
      view.step = (view.step + 1) % 8;
    };
    if (on) { tick(); beat = setInterval(tick, 30000 / view.bpm); } else document.querySelectorAll('.beats-step-dot').forEach((d) => d.classList.remove('is-current'));
    drawRecording();
  }
  let taps = [];
  function tap() {
    const t = performance.now();
    taps = [...taps.filter((x) => t - x < 2500), t];
    drum('rim');
    if (taps.length > 1) { view.bpm = Math.max(50, Math.min(200, Math.round(60000 * (taps.length - 1) / (t - taps[0])))); if (view.practice) practice(true); drawRecording(); }
  }

  // ---- Windows ----
  function show(name) {
    view.active = name;
    history.replaceState(null, '', location.search + '#' + name);
    if (name !== 'film') { view.compare = view.grid = false; }
    closeDrawer();
    draw();
  }
  function drawWindows() {
    const v = view.active;
    VIEWS.forEach((n) => { $('view-' + n).classList.toggle('is-active', n === v); $('header-' + n).classList.toggle('is-hidden', n !== v); });
    const wide = v === 'record' || v === 'mixing' || v === 'spatial' || v === 'export';
    $('nav-setup').classList.toggle('is-hidden', wide);
    $('nav-help').classList.toggle('is-hidden', wide);
    document.querySelectorAll('[data-goto]').forEach((b) => b.classList.toggle('is-hidden', b.dataset.goto === v));
    document.querySelectorAll('[data-open-drawer]').forEach((b) => b.classList.toggle('is-active', b.dataset.openDrawer === view.drawer));
    sound.follow(true);                                 // every window shows levels or a position
    drawCamera();
  }

  // ---- The live picture: loaded only in the window that shows it ----
  function drawCamera() {
    const c = camera.getState();
    for (const [holder, window_] of [['film-view', 'film'], ['export-view', 'export']]) {
      const box = $(holder), want = view.active === window_;
      const t = holder === 'export-view' && chosen(), kind = !want ? '' : MUSE.mock ? 'mock' : !c.running ? 'gone' : t && t.video ? 'take:' + t.name : 'live';
      if (box.dataset.kind !== kind) {
        box.dataset.kind = kind;
        box.textContent = '';
        if (kind === 'live') box.append(Object.assign(el('iframe'), { src: camera.viewUrl, title: 'Live picture from the camera' }));
        if (kind.startsWith('take:')) box.append(Object.assign(el('iframe'), { src: camera.takeUrl(t.name), title: 'Picture of the take' }));
        if (kind === 'mock') box.append(Object.assign(el('img', 'film-live-feed'), { src: 'assets/cam_performer.jpg', alt: 'Pretend picture', draggable: false }));
        if (kind === 'gone') box.append(el('p', 'camera-gone', 'The camera view is not running. Start it with ./muse_room.sh ui'));
      }
      if (kind === 'mock') box.firstChild.className = 'film-live-feed filter-' + (camera.preset() || 'natural');
    }
    tellClock();
    if (!c.running) picture = { trouble: 'not running', pictures: 0 };
  }
  let picture = { trouble: '', pictures: 0 };
  const frames = () => [...document.querySelectorAll('.camera-view iframe')];
  const tellCamera = (m) => frames().forEach((f) => f.contentWindow.postMessage(m, camera.origin));
  /** The recorded picture follows the sound: it is told where that is with every answer of the studio. */
  function tellClock() {
    const t = view.active === 'export' && chosen(), p = player(), f = t && t.video && document.querySelector('#export-view iframe');
    if (f && f.contentWindow) f.contentWindow.postMessage({ clock: { at: position(), playing: !!(p && p.playing && view.scrub === null), delay: $('delay-slider').matches(':active') ? +$('delay-slider').value : t.delay } }, camera.origin);
  }
  window.addEventListener('message', (e) => {
    if (e.origin !== camera.origin || !e.data || !e.data.camera || !frames().some((f) => f.contentWindow === e.source)) return;
    picture = e.data.camera;
    if (view.active === 'film') { view.grid = picture.grid; view.compare = picture.split; }
    drawFilm();
    drawExport();
  });

  // ---- Window 1: recording ----
  const DESK = { sm7db: 'VOCAL', dji1: 'WIRELESS MIC 1', dji2: 'WIRELESS MIC 2' }, ROLE = { vocal: 'MAIN VOICE', vocal2: 'SECOND VOICE' };
  const gear = () => (S().mics ? S().mics.gear : {});
  const micOf = (role) => Object.keys(gear()).find((m) => gear()[m].role === role);
  /** Whether it is on, muted or alone in the live mix: an instrument, or one of the two voices. */
  const liveOf = (id) => (ROLE[id] ? gear()[micOf(id)] : S().channels[id]) || { muted: false, solo: false };
  /** The part that is being tuned, while the studio listens, works or waits for a decision. */
  const tuningOf = () => { const t = S().tune; return t && ['listening', 'working', 'ready'].includes(t.stage) ? t.slot : null; };
  function drawNode(id, c, tuned, hint) {
    const node = $('node-' + id), out = !c.online;
    node.classList.toggle('is-offline', out);
    node.classList.toggle('is-muted', !out && c.muted);
    node.classList.toggle('is-solo', !out && c.solo);
    node.classList.toggle('is-armed', !out);
    node.classList.toggle('is-tuning', tuned);
    text($('pill-' + id), tuned ? 'TUNING' : c.muted ? 'MUTED' : c.solo ? 'SOLO' : c.tag || '');
    node.classList.toggle('is-tagged', !out && !!c.tag);
    text($('hint-' + id), hint);
  }
  function drawMics(s) {
    const m = s.mics, tuned = tuningOf();
    if (!m) return;
    // Opaque: the microphone is on. When the receiver mixes both transmitters into one track, nobody can tell which are on, so only the chosen one is shown.
    const on = Object.fromEntries(Object.entries(m.gear).map(([mic, g]) => [mic, g.online && (mic === 'sm7db' || !!g.role || !m.mono)])), several = Object.values(on).filter(Boolean).length > 1;
    for (const [mic, g] of Object.entries(m.gear)) {
      const id = mic === 'sm7db' ? 'vocal' : mic, tag = several && g.role ? (g.role === 'vocal' ? 'VOICE' : 'VOICE 2') : '';
      drawNode(id, { ...g, online: on[mic], tag }, !!g.role && g.role === tuned, `${mic === 'sm7db' ? '' : DESK[mic] + ' · '}` + (!s.available ? 'STUDIO NOT RUNNING' : !g.plugged ? g.why : !g.role ? 'CLICK TO USE IT AS THE VOICE'
        : `${ROLE[g.role]} · ${!g.online ? g.why : (g.levelDb < -90 ? 'SILENT' : Math.round(g.levelDb) + ' dB') + (g.muted ? ' · MUTED IN THE MIX, STILL RECORDED' : ' · RIGHT-CLICK FOR MORE')}`));
      if (id === 'vocal') continue;
      const live = on[mic];
      $('node-' + id).classList.toggle('is-live', live && !!g.role);
      $('rx-level-' + mic.slice(-1)).style.strokeDasharray = `${live ? Math.round(height(g.levelDb) * 100) : 0} 200`;
    }
    $('node-rx').classList.toggle('is-offline', !m.dji);
    text($('hint-rx'), m.dji ? 'RECEIVER · CLICK TO CHOOSE THE VOICES' : 'RECEIVER · NOT CONNECTED');
    const badge = m.voice === 'sm7db' ? ['DYNAMIC', 'MIC'] : ['WIRELESS', 'MIC ' + m.voice.slice(-1)];
    text($('led-vocal').previousElementSibling, badge[0]);
    text($('arm-led-vocal').previousElementSibling, badge[1]);
  }
  function drawRecording() {
    const s = S(), t = s.take, on = t.state === 'recording', p = s.player;
    for (const [id, c] of Object.entries(s.channels)) {
      if (id !== 'vocal') drawNode(id, c, tuningOf() === id, !s.available ? 'STUDIO NOT RUNNING' : !c.online ? c.why : `${STEMS[id].channel} · ${c.levelDb < -90 ? 'SILENT' : Math.round(c.levelDb) + ' dB'}${c.muted ? ' · MUTED IN THE MIX, STILL RECORDED' : ' · RIGHT-CLICK FOR MORE'}`);
      if ($('led-' + id)) $('led-' + id).classList.toggle('is-lit', c.online);
      if ($('arm-led-' + id)) $('arm-led-' + id).classList.toggle('is-armed', c.online);
      document.querySelectorAll(`.module-badge[data-toggle-node="${id}"]`).forEach((b) => b.classList.toggle('is-offline', !c.online));
    }
    drawMics(s);
    drawCall();
    $('led-mixer').classList.toggle('is-lit', s.devices.x8);
    $('arm-led-mixer').classList.toggle('is-armed', on);
    $('patch-cable').classList.toggle('is-offline', !s.devices.x8);
    text($('patch-tag'), s.devices.x8 ? 'X8 CONNECTED' : 'X8 NOT CONNECTED');
    $('node-mixer').classList.toggle('is-offline', !s.devices.x8 && !p);
    $('app').classList.toggle('is-recording', on);

    text($('screen-format'), '48 kHz / 32-BIT FLOAT');
    text($('screen-timer'), clock(on ? t.seconds || 0 : position()));
    $('screen-timer').classList.toggle('is-rec', on);
    text($('screen-markers'), `MK ${on ? t.marks || 0 : chosen() ? chosen().markers.length : 0}`);
    text($('screen-status'), !s.available ? 'STUDIO NOT RUNNING' : s.testing ? 'TEST RUNNING' : on ? (t.notes && t.notes.length ? t.notes.join(' · ') : t.picture ? '● RECORDING + PICTURE' : '● RECORDING') : t.state !== 'idle' ? t.state.toUpperCase() + '…'
      : p ? `${p.playing ? '▶' : '❚❚'} ${title(p.name)}` : s.devices.x8 ? (s.talk ? 'STANDBY · NO REVERB' : 'STANDBY') : 'NO X8: LISTENING ONLY');
    $('mixer-rec-led').classList.toggle('is-orange', on);
    $('mixer-pwr-led').classList.toggle('is-green', !!s.devices.headphones);
    $('btn-rec').classList.toggle('is-rec-live', on);
    $('btn-play').classList.toggle('is-active', !!(p && p.playing));
    pressed($('mixer-flow-btn'), view.flow, 'is-on');
    $('signal-flow-layer').classList.toggle('is-visible', view.flow);

    const b = s.channels.beats;
    text($('beats-bpm-pill'), view.practice ? `${view.bpm} BPM` : b.db === null ? '' : `${b.db} dB`);
    text($('beats-state-txt'), view.practice ? 'PRACTICE' : !s.devices.ep133 ? 'NO EP-133' : b.muted ? 'OFF' : 'ON');
    $('beats-play-btn').classList.toggle('is-active', view.practice);
    $('beats-fader-cap').style.bottom = `${Math.round(((b.db ?? -40) + 40) / 40 * 88)}%`;
    $('beats-fader').setAttribute('aria-valuenow', b.db ?? -40);
  }
  /** Call mode: what the apps get, and how much later the sound is sent. */
  function drawCall() {
    const c = callMode.getState(), cam = c.camera, muted = ['vocal', 'vocal2'].filter((r) => micOf(r) && liveOf(r).muted), lamp = (id, words, state) => { text($(id), words); $(id).dataset.state = state; };
    pressed($('mode-record'), !c.on);
    pressed($('mode-call'), c.on);
    $('call-tools').classList.toggle('is-hidden', !c.on);
    $('app').classList.toggle('is-calling', c.on);
    pressed($('call-talk'), c.sound === 'talk');
    pressed($('call-perform'), c.sound === 'perform');
    lamp('call-mic', !c.mic ? 'NO MIC: STUDIO SOUND IS OFF' : muted.length ? (muted.length > 1 ? 'VOICES ARE MUTED' : ROLE[muted[0]] + ' IS MUTED') : 'MIC ON', c.mic && !muted.length ? 'on' : 'warn');
    lamp('call-cam', cam.picture ? (cam.problem ? 'PICTURE LOST' : 'CAMERA ON') : cam.driver ? (cam.problem ? 'NO CAMERA: USE YOUR WEBCAM' : 'CAMERA STARTING…') : cam.running ? 'CAMERA DRIVER MISSING: USE YOUR WEBCAM' : 'CAMERA VIEW IS OFF: USE YOUR WEBCAM', cam.picture && !cam.problem ? 'on' : 'warn');
    $('call-cam').title = cam.problem || (cam.driver ? 'The apps see it as "Muse Room".' : 'How to load the driver is in the README of the project, under "Call mode".');
    if (!$('call-delay').matches(':active')) $('call-delay').value = c.delay;
    text($('call-delay-out'), `${$('call-delay').value} ms`);
  }
  const nameOf = (id) => (ROLE[id] ? ROLE[id] : STEMS[id].name);
  const mute = (id) => {
    const c = liveOf(id);
    act(() => sound.mute(id, !c.muted), `${nameOf(id)}: ${c.muted ? 'on in the live mix' : 'muted in the live mix, still recorded on its own track'}`);
  };
  /** A click on a microphone: mutes the voice it carries, or makes it the main voice. */
  const clickMic = (mic) => (gear()[mic].role ? mute(gear()[mic].role) : act(() => sound.useMic('voice', mic), `${DESK[mic] === 'VOCAL' ? 'The SM7dB' : DESK[mic]} is the main voice now`));
  function toggleRecord() {
    const state = S().take.state;
    if (state === 'recording') return act(() => sound.stopRecording(), 'Saving the take');
    if (state !== 'idle') return toast('One moment, the last take is still being saved.');
    practice(false);
    toast('Checking the inputs…');
    act(() => sound.record(view.name), ['vocal', 'vocal2'].some((id) => liveOf(id).muted) ? 'Recording. A VOICE IS MUTED: it gets its own track, but is not in the mix.' : 'Recording. Every channel gets its own track.');
  }
  const mark = () => act(() => sound.mark(), `Mark at ${short(S().take.seconds || 0)}`);

  // ---- Takes and playing ----
  const title = (name) => (S().takes.find((t) => t.name === name) || { title: name }).title;
  const chosen = () => { const n = player() ? player().name : view.take; return S().takes.find((t) => t.name === n) || null; };
  const position = () => { const p = player(); return !p ? 0 : view.scrub !== null ? view.scrub * p.length : Math.min(p.length, p.position + (p.playing ? (performance.now() - p.at) / 1000 : 0)); };
  const share = () => { const p = player(); return p && p.length ? position() / p.length : 0; };
  function choose(t) {
    if (recording()) return toast('Stop the recording first.');
    if (!t.playable) return toast('This take was not saved properly, so it cannot be played.');
    view.take = t.name;
    const f = t.framing || { aspect: '16:9', cropX: 50 };
    view.aspect = f.aspect;
    view.cropX = f.cropX;
    if (!t.in3d) view.version = 'mix';
    click(680);
    if (view.active === 'export' && player() && player().name !== t.name) act(() => sound.close());        // export needs no remix
    else if (view.active !== 'export' && !(player() && player().name === t.name)) act(() => (t.remixable ? sound.open(t) : Promise.resolve()));
    draw();
  }
  async function play() {
    const p = player(), t = chosen();
    if (recording()) return toast('Stop the recording first.');
    if (p) return act(() => (p.playing ? sound.pause() : sound.play()));
    if (!t) return toast('Choose a take first, in the mixing window.');
    if (t.remixable && view.active !== 'export') { await act(() => sound.open(t)); return toast('Preparing the separate tracks. Then press play.'); }
    act(() => sound.open({ ...t, remixable: false }));
  }
  async function stop() {
    if (S().take.state === 'recording') return toggleRecord();
    practice(false);
    if (player()) { if (player().playing) await act(() => sound.pause()); act(() => sound.seek(0)); }
  }
  let wasPlaying = false;
  function loop() {                                     // the studio stops at the end: start again when LOOP is on
    const p = player();
    if (view.loop && wasPlaying && p && !p.playing && p.position === 0 && !recording()) act(() => sound.play(0));
    wasPlaying = !!(p && p.playing);
  }
  function drawTakes() {
    const now = player() ? player().name : view.take, list = S().takes;
    ['mixing-takes-list', 'spatial-takes-list', 'export-takes-list'].forEach((id) => once(id, [list, now], () => {
      const box = $(id), at = box.scrollTop;
      box.textContent = '';
      if (!list.length) box.append(el('div', 'take-row-btn__meta', S().available ? 'No takes yet.' : 'Studio not running.'));
      for (const t of list) {
        const b = button('take-row-btn' + (t.name === now ? ' is-active' : ''), undefined, () => choose(t));
        b.append(el('span', 'take-row-btn__title', t.title), el('span', 'take-row-btn__meta', `${short(t.seconds)} — ${t.when}${t.in3d ? ' · 3D' : ''}`));
        if (t.problems.length) { b.append(el('span', 'take-row-btn__problem', '! ' + t.problems[0])); b.title = t.problems.join('\n'); }
        if (t.name === now) b.setAttribute('aria-current', 'true');
        b.dataset.take = t.name;
        box.append(b);
      }
      box.scrollTop = at;
    }));
  }
  /** Asks once more, then removes a take from this laptop for good. Two takes often have the same title, so it says which one it is. */
  function askDelete(t) {
    if (!t) return toast('Choose a take first.');
    if (recording()) return toast('Stop the recording first.');
    const box = $('delete-box'), mixes = S().takes.filter((x) => x.name.startsWith(t.name + '-mix')).length;
    const size = t.bytes >= 1e9 ? (t.bytes / 1e9).toFixed(1) + ' GB' : Math.max(1, Math.round(t.bytes / 1e6)) + ' MB';
    text($('delete-which'), `${t.title} — ${short(t.seconds)} — ${t.when}`);
    text($('delete-what'), `${t.video ? 'Its sound, its video' : 'Its sound'} and its exported copies in the studio (${size}) are removed from this laptop. This cannot be undone. Files in your Downloads folder stay.`);
    text($('delete-mixes'), mixes ? `${mixes === 1 ? 'The mix' : `The ${mixes} mixes`} you saved from this take will stay and can be played and exported, but not mixed again.` : '');
    $('delete-yes').onclick = () => {
      box.close();
      act(async () => {
        await sound.remove(t.name);
        if (view.take === t.name) view.take = null;
        draw();
      }, `Deleted: ${t.title}, ${t.when}`);
    };
    box.showModal();
    $('delete-no').focus();
  }
  /** The text over an empty stage, or '' when there is something to work on. */
  function note() {
    const p = player(), t = chosen();
    if (!S().available) return 'The studio is not running. Start it with ./muse_room.sh ui';
    if (recording()) return 'A take is being recorded.';
    if (!t) return 'Choose a take on the left.';
    if (!t.remixable) return 'This take has no separate tracks. You can play it, but not mix it.';
    if (!p || !p.remix) return 'Click the take to open its separate tracks.';
    return p.remix.failed ? 'This take could not be prepared for mixing.' : !p.remix.ready ? 'Preparing the separate tracks…' : '';
  }

  // ---- Window 3: distraction-free Record View ----
  function drawRecordView() {
    const s = S(), t = s.take, on = t.state === 'recording', p = s.player;
    const c = camera.getState(), ready = c.running && c.connected, taped = on && t.picture;       // taped: the recorder says so once pictures of the camera have arrived
    const pill = $('rv-pill');
    pill.classList.toggle('is-live', on);
    text($('rv-pill-text'), on ? (taped ? 'REC // A/V' : 'REC // AUDIO') : ready ? 'STBY // A/V' : 'STBY // AUDIO');
    text($('rv-clock'), on ? `${clock(t.seconds || 0)}.0` : `${clock(position())}.${Math.floor(position() * 10 % 10)}`);
    text($('rv-format'), (on ? taped : ready) ? `48 kHz / 32-BIT FLOAT // ${c.lines}P SYNC` : '48 kHz / 32-BIT FLOAT // AUDIO ONLY');
    text($('rv-footbar'), !s.available ? 'STUDIO NOT RUNNING' : on
      ? `${view.name || 'NEW TAKE'} // RECORDING // MK ${t.marks || 0}${t.notes && t.notes.length ? ' // ' + t.notes.join(' · ') : ''}`
      : t.state !== 'idle' ? `${t.state.toUpperCase()}…`
      : p ? `${p.playing ? 'PLAYING' : 'PAUSED'} // ${title(p.name)}`
      : s.devices.x8 || s.devices.dji ? `STANDBY // ${s.talk ? 'TALK MODE: NO REVERB' : 'ALL CHANNELS RECORD SEPARATELY'}${c.running && !c.connected ? ' // NO CAMERA' : ''}` : 'NO X8: LISTENING ONLY');
    $('rv-deck-led').classList.toggle('is-live', on);
    $('rv-btn-rec').classList.toggle('is-rec-live', on);
    $('rv-btn-play').classList.toggle('is-active', !!(p && p.playing));
    const soon = taped && (t.seconds || 0) < 15;
    $('clap-box').classList.toggle('is-hidden', callMode.getState().on || !(on ? taped : ready));
    $('clap-box').classList.toggle('is-now', soon);
    text($('clap-title'), soon ? 'CLAP NOW' : on ? 'NO CLAP YET?' : 'CLAP ONCE');
    text($('clap-sub'), soon ? 'BOTH HANDS IN THE PICTURE' : on ? 'ANY MOMENT WILL DO' : 'AFTER REC, HANDS IN THE PICTURE');
    const talkOn = !!s.talk;
    pressed($('btn-talk-mode'), talkOn);
    text($('talk-mode-status'), talkOn ? 'REVERB OFF' : 'REVERB ON');
    $('talk-mode-status').classList.toggle('is-dry', talkOn);
  }

  // ---- Window 4: mixing ----
  const lanes = () => { const r = remix(); return r ? sound.ids.filter((i) => r.stems[i]) : []; };
  function drawMixing() {
    const r = remix(), t = chosen(), p = player();
    text($('mix-title'), t ? t.title.toUpperCase() : 'NO TAKE');
    text($('mix-when'), t ? t.when : '');
    pressed($('mix-loop'), view.loop);
    for (const k of ['mix', 'sp', 'exp']) $(k + '-play').classList.toggle('is-active', !!(p && p.playing));
    ['mix', 'sp', 'exp'].forEach((k) => text($(k + '-play'), p && p.playing ? '❚❚ PAUSE' : '▶ PLAY'));
    const total = p ? p.length : t ? t.seconds : 0;
    text($('scrubber-end-mix'), clock(total));
    text($('scrubber-end-sp'), clock(total));
    text($('exp-end-time'), clock(total));
    const n = note();
    $('mix-note').classList.toggle('is-hidden', !n);
    text($('mix-note'), n);
    if (view.active !== 'mixing') return;
    const ids = lanes();
    once('lanes', [ids, r && r.work], buildLanes);
    if (r) for (const id of ids) {
      const row = $('lane-' + id), s = r.stems[id], fader = row.querySelector('.lane-fader');
      row.classList.toggle('is-muted', !s.on);
      row.classList.toggle('is-selected', id === view.stem);
      pressed(row.querySelector('[data-mute]'), !s.on && !r.solo, 'is-mute');
      pressed(row.querySelector('[data-solo]'), r.solo === id, 'is-solo');
      if (document.activeElement !== fader || !fader.matches(':active')) fader.value = s.db;
      text(row.querySelector('.lane-db'), signed(s.db, ''));
      for (const c of row.querySelectorAll('button, input')) c.disabled = r.hearOriginal;
    }
    once('ruler', [total, t && t.markers], () => {
      $('daw-ruler').textContent = '';
      for (let i = 0; i < 8; i++) $('daw-ruler').append(el('span', '', total ? short(total * i / 8) : ''));
      for (const m of (total && t && t.markers) || []) $('daw-ruler').append(Object.assign(button('ruler-mark', '', (e) => { e.stopPropagation(); if (player()) act(() => sound.seek(m)); }, { title: `Mark at ${short(m)}` }), { style: `left:${m / total * 100}%` }));
    });
    drawStrip();
    once('waves', [r && r.work, r && r.cuts, r && Object.values(r.stems), innerWidth, innerHeight, Object.keys(shapes).length], drawWaves);
  }
  function buildLanes() {
    const box = $('daw-lanes');
    box.querySelectorAll('.daw-lane').forEach((n) => n.remove());
    const ids = lanes();
    box.style.gridTemplateRows = ids.length ? `repeat(${ids.length + 1}, 1fr)` : '';
    for (const id of [...ids, ...(ids.length ? ['master'] : [])]) {
      const d = STEMS[id] || MASTER, row = el('div', 'daw-lane'), controls = el('div', 'lane-controls'), line = el('div', 'lane-ctrl-row'), head = el('div', 'daw-lane-header');
      row.id = 'lane-' + id;
      controls.append(id === 'master' ? el('span', 'lane-name', `${d.num} ${d.name}`) : button('lane-name', `${d.num} ${d.name}`, () => { view.stem = id; draw(); }, { title: 'Show the tone of this track below' }), line);
      if (id === 'master') line.append(el('span', 'lane-what', 'THE TAKE AS RECORDED'));
      else {
        const f = Object.assign(el('input', 'lane-fader'), { type: 'range', min: -20, max: 12, step: 1, title: 'Double-click: as recorded' });
        f.setAttribute('aria-label', d.name + ' volume in dB');
        f.oninput = () => { view.stem = id; sound.setStem(id, { db: +f.value }); };
        f.ondblclick = () => sound.setStem(id, { db: 0 });
        line.append(Object.assign(button('ms-btn', 'M', () => sound.setStem(id, { on: !remix().stems[id].on }), { title: 'Mute ' + d.name })), Object.assign(button('ms-btn', 'S', () => sound.solo(id), { title: 'Solo ' + d.name })), f, el('span', 'lane-db'));
        line.children[0].dataset.mute = line.children[1].dataset.solo = id;
      }
      const bar = el('div', 'lane-color-bar'), meters = el('div', 'lane-meter-pair'), time = el('div', 'daw-lane-timeline'), canvas = el('canvas', 'daw-lane-canvas');
      bar.style.background = d.color;
      for (const side of 'LR') { const m = el('div', 'lane-meter-bar'), fill = el('div', 'lane-meter-fill'); fill.id = `lm${side}-${id}`; m.append(fill); meters.append(m); }
      canvas.id = 'lcanvas-' + id;
      time.append(canvas);
      head.append(bar, controls, meters);
      row.append(head, time);
      box.insertBefore(row, $('daw-selection'));
    }
    const r = remix(), name = player() && player().name;
    if (r) for (const id of ids) sound.stemWave(r.work, id).then((w) => { shapes[r.work + id] = w; draw(); });
    if (r) sound.wave(name).then((w) => { shapes[name] = w; draw(); });
  }
  const shapes = {};                                    // heights of the waves, by take or by remix and instrument
  function fit(canvas) {
    const d = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return null;
    canvas.width = Math.round(w * d);
    canvas.height = Math.round(h * d);
    const c = canvas.getContext('2d');
    c.setTransform(d, 0, 0, d, 0, 0);
    return { c, w, h };
  }
  function drawWaves() {
    const r = remix(), p = player();
    if (!r) return;
    const loudest = Math.max(0.05, ...lanes().flatMap((i) => shapes[r.work + i] || []));
    for (const id of [...lanes(), 'master']) {
      const f = fit($('lcanvas-' + id)), wave = shapes[id === 'master' ? p.name : r.work + id];
      if (!f) continue;
      const { c, w, h } = f, color = (STEMS[id] || MASTER).color, gain = id === 'master' ? 1 / Math.max(0.05, ...(wave || [])) : 10 ** (r.stems[id].db / 20) / loudest;
      c.fillStyle = rgba(color, 0.16);
      c.strokeStyle = rgba(color, 0.8);
      c.beginPath();
      c.roundRect(1, 5, w - 2, h - 10, 3);
      c.fill();
      c.stroke();
      const bars = Math.max(8, Math.floor(w / 3.2));
      c.fillStyle = color;
      if (wave && wave.length) for (let b = 0; b < bars; b++) {
        const part = wave.slice(Math.floor(b / bars * wave.length), Math.max(Math.floor(b / bars * wave.length) + 1, Math.floor((b + 1) / bars * wave.length)));
        const a = Math.max(0.6, Math.min(1, Math.max(...part) * gain) * (h - 16) / 2);
        c.fillRect(3 + b / bars * (w - 6), h / 2 - a, 2, a * 2);
      }
      c.fillStyle = 'rgba(14, 16, 18, 0.8)';
      for (const [a, b] of r.cuts) c.fillRect(a / p.length * w, 0, (b - a) / p.length * w, h);
    }
  }
  // ---- Trimming. Cuts are times of the take, so sound and picture can be cut the same way. ----
  const exact = (s) => `${short(s)}.${Math.floor(s * 10 + 1e-6) % 10}`;
  const setEdit = (edit, done) => act(() => sound.setEdit(edit), done);
  const chosenPart = () => (view.from === null || Math.abs(view.to - view.from) < 0.05 ? null : [Math.min(view.from, view.to), Math.max(view.from, view.to)]);
  function removePart() {
    const part = chosenPart();
    view.from = view.to = null;
    if (part) setEdit({ cuts: [...remix().cuts, part] });
  }
  function drawTrim(r) {
    const box = $('trim-strip'), L = player().length, part = chosenPart(), left = L - r.cuts.reduce((n, [a, b]) => n + b - a, 0);
    box.classList.toggle('is-hidden', !view.trim);
    $('daw-lanes').classList.toggle('is-trimming', view.trim);
    $('daw-selection').hidden = !view.trim || !part;
    if (part) {
      const head = innerWidth <= 680 ? 118 : 186;
      $('daw-selection').style.left = `calc(${head}px + (100% - ${head}px) * ${part[0] / L})`;
      $('daw-selection').style.width = `calc((100% - ${head}px) * ${(part[1] - part[0]) / L})`;
    }
    if (!view.trim) return;
    once('trim', [r.work, L], () => {
      const tools = el('div', 'strip-part'), fade = (id, label) => {
        const l = el('label', 'strip-slider'), i = Object.assign(el('input', 'hw-slider'), { id: 'trim-' + id, type: 'range', min: 0, max: 10, step: 0.5 });
        i.oninput = () => text(i.nextElementSibling, +i.value ? i.value + ' s' : 'OFF');
        i.onchange = () => setEdit({ [id]: +i.value });
        l.append(el('span', '', label), i, el('output'));
        return l;
      };
      tools.append(button('daw-btn', 'START HERE', () => setEdit({ cuts: [...remix().cuts.filter((c) => c[0] > 0), [0, position()]] }), { id: 'trim-start', title: 'Remove everything before the red line' }),
        button('daw-btn', 'END HERE', () => setEdit({ cuts: [...remix().cuts.filter((c) => c[1] < L - 0.06), [position(), L]] }), { id: 'trim-end', title: 'Remove everything after the red line' }),
        button('daw-btn daw-btn--go', 'CUT OUT', removePart, { id: 'trim-cut', title: 'Remove the chosen part (Delete key)' }),
        button('daw-btn', 'KEEP ONLY THIS', () => { const [a, b] = chosenPart(); view.from = view.to = null; setEdit({ cuts: [...remix().cuts, [0, a], [b, L]] }); }, { id: 'trim-keep', title: 'Remove everything outside the chosen part' }),
        button('daw-btn', 'PUT ALL BACK', () => setEdit({ cuts: [] }, 'The whole take is back'), { id: 'trim-back' }), fade('fade_in', 'FADE IN'), fade('fade_out', 'FADE OUT'));
      box.replaceChildren(tools, Object.assign(el('div', 'trim-say'), { id: 'trim-say' }), Object.assign(el('div', 'trim-list'), { id: 'trim-list' }));
    });
    $('trim-cut').disabled = $('trim-keep').disabled = !part;
    $('trim-back').disabled = !r.cuts.length;
    for (const f of ['fade_in', 'fade_out']) { const i = $('trim-' + f); if (!i.matches(':active')) { i.value = r[f]; text(i.nextElementSibling, r[f] ? r[f] + ' s' : 'OFF'); } }
    text($('trim-say'), part ? `CHOSEN ${exact(part[0])} – ${exact(part[1])}` : r.cuts.length ? `${exact(L)} BECOMES ${exact(left)}` : 'DRAG OVER THE TRACKS TO CHOOSE A PART, OR MOVE THE RED LINE');
    once('trim-list', [r.work, r.cuts], () => {
      $('trim-list').replaceChildren(...r.cuts.map(([a, b], n) => {
        const item = el('div', 'trim-item'), first = a === 0, last = b >= L - 0.06, box = (which, v) => {
          const i = Object.assign(el('input', 'trim-time'), { type: 'number', min: 0, max: L, step: 0.05, value: v.toFixed(2) });
          i.setAttribute('aria-label', which ? 'Cut to, in seconds' : 'Cut from, in seconds');
          i.onchange = () => { if (i.value === '') { i.value = v.toFixed(2); return; } const cuts = remix().cuts.map((c) => [...c]); cuts[n][which] = +i.value; setEdit({ cuts }); };
          return i;
        };
        item.append(el('b', '', first ? 'START' : last ? 'END' : 'CUT'), ...(first ? [] : [box(0, a)]), ...(first || last ? [] : ['–']), ...(last ? [] : [box(1, b)]), el('span', '', 's'),
          button('daw-btn', '▶', () => act(async () => { await sound.seek(first ? b : Math.max(0, a - 2)); await sound.play(); }), { title: 'Listen to how it sounds now' }),
          button('daw-btn', '✕', () => setEdit({ cuts: remix().cuts.filter((_, i) => i !== n) }), { title: 'Put this part back' }));
        item.lastChild.setAttribute('aria-label', 'Put this part back');
        return item;
      }));
    });
  }
  /** Below the tracks: the whole mix on the left, the tone of the chosen track on the right. */
  function drawStrip() {
    const r = remix(), box = $('remix-strip');
    box.classList.toggle('is-hidden', !r);
    if (!r) return;
    if (!r.stems[view.stem]) view.stem = lanes()[0];
    const has = r.stems[view.stem].tone;
    drawTrim(r);
    once('strip', [r.work, view.stem, r.canLift, r.voiceNow === undefined, !!has], () => {
      box.textContent = '';
      const slider = (id, label, min, max, set) => {
        const l = el('label', 'strip-slider'), i = Object.assign(el('input', 'hw-slider'), { id, type: 'range', min, max, step: 0.5 });
        i.oninput = () => set(+i.value);
        i.ondblclick = () => set(0);
        l.append(el('span', '', label), i, el('output'));
        return l;
      };
      const whole = el('div', 'strip-part'), part = el('div', 'strip-part');
      if (r.canLift) whole.append(slider('mix-lift', 'GUITAR LIFT', 0, 10, (v) => sound.setLift(v)));
      whole.lastChild && (whole.lastChild.title = 'How much the guitar rises while you do not sing');
      if (r.voiceNow !== undefined) whole.append(button('daw-btn', "TODAY'S VOICE", () => sound.useVoiceNow(!remix().voiceNow), { id: 'mix-voice', title: 'Use the voice sound of today for this older take' }));
      whole.append(button('daw-btn', 'HEAR ORIGINAL', () => sound.hearOriginal(!remix().hearOriginal), { id: 'mix-original' }), button('daw-btn', 'RESET', () => act(() => sound.resetRemix(), 'Back to the start of this mix')),
        button('daw-btn', 'TRIM & CUT', () => { view.trim = !view.trim; view.from = view.to = null; draw(); }, { id: 'mix-trim', title: 'Remove parts of the take, and fade in or out. The recording itself is never changed.' }),
        button('daw-btn daw-btn--go', 'SAVE AS NEW TAKE', async (e) => { const b = e.target; b.disabled = true; toast('Saving the mix. This takes a moment.'); if (await act(() => sound.saveRemix())) toast(`Saved as ${title(remix().saved)}. The original take is unchanged.`); b.disabled = false; }));
      part.append(el('span', 'strip-title', 'TONE · ' + STEMS[view.stem].name));
      if (has) for (const [k, label] of [['low', 'LOW'], ['mid', 'MID'], ['high', 'HIGH']]) part.append(slider('tone-' + k, label, -9, 9, (v) => sound.setTone(view.stem, { [k]: v })));
      box.append(whole, part);
    });
    const put = (id, v) => { const i = $(id); if (i) { if (!i.matches(':active')) i.value = v; text(i.nextElementSibling, signed(v, ' dB')); i.disabled = r.hearOriginal; } };
    put('mix-lift', r.lift);
    if (has) for (const k in has) put('tone-' + k, has[k]);
    pressed($('mix-original'), r.hearOriginal);
    pressed($('mix-trim'), view.trim);
    box.children[1].classList.toggle('is-hidden', view.trim);               // the tone makes room for the trimming tools
    if ($('mix-voice')) pressed($('mix-voice'), r.voiceNow);
  }

  // ---- Window 4: 3D for headphones. The angle on the stage is the direction; the closer to the head, the wider the sound. ----
  const radius = (width) => 1 - width / 180 * 0.68;
  const stage = (w, h) => ({ cx: w * 0.5, cy: h * 0.54, rx: w * 0.37, ry: h * 0.33 });
  function where(place, w, h) {
    const g = stage(w, h), a = (place.az - 90) * Math.PI / 180, q = radius(place.width), fx = g.cx + Math.cos(a) * g.rx * q, fy = g.cy + Math.sin(a) * g.ry * q;
    return { ...g, fx, fy, px: fx, py: fy - place.el / 90 * h * 0.2 };
  }
  function drawSpatial() {
    const r = remix(), t = chosen(), space = r && r.space, on = !!(space && space.on);
    text($('sp-title'), t ? t.title.toUpperCase() : 'NO TAKE');
    text($('sp-when'), t ? t.when : '');
    pressed($('sp-binaural'), on);
    $('sp-binaural').disabled = !space || r.hearOriginal;
    text($('sp-binaural').querySelector('span'), on ? '🎧 3D ON' : '🎧 3D OFF');
    const n = note() || (!space ? '3D is not available for this take.' : r.hearOriginal ? 'You are hearing the original. Switch HEAR ORIGINAL off in the mixing window.' : '');
    $('sp-note').classList.toggle('is-hidden', !n);
    text($('sp-note'), n);
    $('spatial-readout').classList.toggle('is-hidden', !space);
    $('spatial-viewport').classList.toggle('is-flat', !on);
    if (view.active !== 'spatial') return;
    const ids = space ? sound.ids.filter((i) => space[i]) : [];
    once('pucks', ids, () => buildPucks(ids));
    if (space && ids.length) {
      if (!space[view.stem]) view.stem = ids[0];
      const w = $('spatial-viewport').clientWidth, h = $('spatial-viewport').clientHeight, z = space[view.stem];
      for (const id of ids) {
        const { px, py } = where(space[id], w, h), p = $('puck-' + id);
        p.style.left = px + 'px';
        p.style.top = py + 'px';
        p.classList.toggle('is-selected', id === view.stem);
        p.classList.toggle('is-muted', !r.stems[id].on);
        p.querySelector('.sp-puck__tag').classList.toggle('is-left', space[id].az < -15);
        text(p.querySelector('.sp-puck__coords'), `${side(space[id].az)} · ${Math.round(space[id].width)}° WIDE`);
      }
      text($('sp-sel-title'), `${STEMS[view.stem].num} ${STEMS[view.stem].name}`);
      text($('sp-sel-coords'), `${side(z.az)} · ${Math.round(z.width)}° WIDE · ${z.el ? Math.abs(Math.round(z.el)) + '° ' + (z.el > 0 ? 'UP' : 'DOWN') : 'EAR LEVEL'}`);
      if (!$('sp-el-slider').matches(':active')) $('sp-el-slider').value = z.el;
      if (!$('sp-width-slider').matches(':active')) $('sp-width-slider').value = z.width;
    }
    once('stage', [space, view.stem, r && r.stems, innerWidth, innerHeight], () => drawStage(ids, space, on, r));
  }
  const side = (az) => { const a = Math.round(az); return a === 0 ? 'FRONT' : Math.abs(a) === 180 ? 'BEHIND' : `${Math.abs(a)}° ${a > 0 ? 'RIGHT' : 'LEFT'}`; };
  function buildPucks(ids) {
    const box = $('spatial-pucks');
    box.textContent = '';
    for (const id of ids) {
      const d = STEMS[id], p = el('div', 'sp-puck'), orb = el('div', 'sp-puck__orb'), tag = el('div', 'sp-puck__tag');
      p.id = 'puck-' + id;
      p.tabIndex = 0;
      p.setAttribute('role', 'button');
      p.setAttribute('aria-label', `${d.name}: drag around the head, arrow keys turn it`);
      orb.style.background = orb.style.color = d.color;
      orb.append(el('span', '', d.num));
      tag.append(el('div', 'sp-puck__name', `${d.num} ${d.name}`), el('div', 'sp-puck__coords'));
      p.append(orb, tag);
      let drag = false;
      p.onpointerdown = (e) => { drag = true; view.stem = id; p.setPointerCapture(e.pointerId); draw(); };
      p.onpointermove = (e) => {
        if (!drag) return;
        const b = $('spatial-viewport').getBoundingClientRect(), g = stage(b.width, b.height), z = remix().space[id];
        const dx = (e.clientX - b.left - g.cx) / g.rx, dy = (e.clientY - b.top + z.el / 90 * b.height * 0.2 - g.cy) / g.ry;
        let az = Math.round((Math.atan2(dy, dx) * 180 / Math.PI + 90) / 5) * 5;
        if (az > 180) az -= 360;
        sound.setPlace(id, { az: az === -180 ? 180 : az, width: Math.max(0, Math.min(180, Math.round((1 - Math.hypot(dx, dy)) / 0.68 * 36) * 5)) });
      };
      p.onpointerup = p.onpointercancel = () => { drag = false; };
      p.addEventListener('wheel', (e) => { e.preventDefault(); view.stem = id; sound.setPlace(id, { el: Math.max(-40, Math.min(90, remix().space[id].el + (e.deltaY < 0 ? 5 : -5))) }); }, { passive: false });
      p.onkeydown = (e) => {
        const step = { ArrowLeft: -5, ArrowRight: 5 }[e.key];
        if (!step) return;
        e.preventDefault();
        view.stem = id;
        const az = remix().space[id].az + step;
        sound.setPlace(id, { az: az > 180 ? az - 360 : az <= -180 ? az + 360 : az });
      };
      box.append(p);
    }
  }
  function drawStage(ids, space, on, r) {
    const f = fit($('spatial-canvas'));
    if (!f) return;
    const { c, w, h } = f, { cx, cy, rx, ry } = stage(w, h);
    c.strokeStyle = 'rgba(255,255,255,0.05)';
    for (let i = -4; i <= 4; i++) for (const s of [1, -1]) { c.beginPath(); c.moveTo(cx + i * rx * 0.25 - s * rx * 0.6, cy - ry * 1.15); c.lineTo(cx + i * rx * 0.25 + s * rx * 0.6, cy + ry * 1.15); c.stroke(); }
    [0.32, 0.55, 0.78, 1].forEach((q) => { c.strokeStyle = q === 1 ? 'rgba(255,255,255,0.34)' : 'rgba(255,255,255,0.18)'; c.lineWidth = q === 1 ? 1.4 : 1; c.beginPath(); c.ellipse(cx, cy, rx * q, ry * q, 0, 0, Math.PI * 2); c.stroke(); });
    c.font = '600 11px "Space Mono", monospace';
    c.textAlign = 'center';
    c.textBaseline = 'middle';
    c.lineWidth = 1;
    for (const [deg, label] of [[0, 'FRONT'], [45, '45°'], [90, 'RIGHT'], [135, '135°'], [180, 'BEHIND'], [-135, '135°'], [-90, 'LEFT'], [-45, '45°']]) {
      const a = (deg - 90) * Math.PI / 180;
      c.strokeStyle = 'rgba(255,255,255,0.14)';
      c.beginPath();
      c.moveTo(cx, cy);
      c.lineTo(cx + Math.cos(a) * rx, cy + Math.sin(a) * ry);
      c.stroke();
      c.fillStyle = '#9EA6AF';
      c.fillText(label, cx + Math.cos(a) * (rx + 28), cy + Math.sin(a) * (ry + 18));
    }
    for (const id of ids) {
      const z = space[id], color = STEMS[id].color, { fx, fy, px, py } = where(z, w, h);
      c.save();
      c.setLineDash([4, 3]);
      c.strokeStyle = rgba(color, 0.8);
      c.beginPath();
      c.moveTo(px, py);
      c.lineTo(fx, fy);
      c.stroke();
      c.restore();
      c.fillStyle = color;
      c.beginPath();
      c.ellipse(fx, fy, 4, 2.4, 0, 0, Math.PI * 2);
      c.fill();
      if (!on || !r.stems[id].on) continue;             // the arc shows how much of the circle the sound fills
      const from = (z.az - z.width / 2 - 90) * Math.PI / 180, to = (z.az + z.width / 2 - 90) * Math.PI / 180;
      c.fillStyle = rgba(color, id === view.stem ? 0.3 : 0.16);
      c.beginPath();
      c.moveTo(cx, cy);
      c.ellipse(cx, cy, rx, ry, 0, z.width ? from : from - 0.02, z.width ? to : to + 0.02);
      c.closePath();
      c.fill();
    }
  }

  // ---- Window 2: film and light ----
  function drawFilm() {
    const c = camera.getState(), s = S(), on = s.take.state === 'recording', ok = c.running && !picture.trouble;
    $('film-live-pill').classList.toggle('is-off', !ok && !MUSE.mock);
    text($('film-live-txt'), MUSE.mock ? 'PRETEND' : ok ? 'LIVE' : 'NO PICTURE');
    text($('film-format-readout'), MUSE.mock ? '' : (c.source === 'iphone' ? 'IPHONE · ' : '') + `${c.lines}P` + (ok && picture.pictures ? ` · ${picture.pictures} FPS` : ''));
    text($('film-cam-label'), c.look ? (c.look.lut ? 'LOOK: ' + camera.nice(c.look.lut).toUpperCase() : 'NO LOOK') : '');
    text($('film-rec-clock'), on ? `${clock(s.take.seconds || 0)} SOUND REC` : s.take.state === 'idle' ? 'STBY' : s.take.state.toUpperCase());
    $('film-rec-clock').classList.toggle('is-rec', on);
    pressed($('view-compare'), view.compare);
    pressed($('view-grid'), view.grid);
    for (const b of ['view-compare', 'view-grid', 'view-full']) $(b).disabled = !c.running || MUSE.mock;
    if (view.active !== 'film') return;
    drawRack(c);
    drawLights();
  }
  const setLook = (patch) => { camera.setLook(patch); tellCamera({ look: patch, ...('lut' in patch ? { grid: false } : {}) }); };
  function drawRack(c) {
    const groups = camera.groups(), tabs = [...groups.map((g) => [g.id, g.label]), ['controls', 'PICTURE']];
    if (groups.length && !tabs.some(([id]) => id === view.rack)) view.rack = tabs[0][0];
    const lit = groups.filter((g) => c.look && g.looks.some((l) => camera.same(l.lut, c.look.lut))).map((g) => g.id);
    once('tabs', [tabs, view.rack, lit], () => {
      $('rack-tabs').textContent = '';
      for (const [id, label] of tabs) {
        const b = button('rack-tab' + (lit.includes(id) ? ' has-look' : ''), label, () => { view.rack = id; draw(); });
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', id === view.rack);
        $('rack-tabs').append(b);
      }
      if (c.look) $('rack-tabs').append(button('rack-tab rack-tab--none', 'NO LOOK', () => setLook({ lut: '' }), { title: 'Show the picture as the camera sends it' }));
    });
    const rack = $('filter-rack'), group = groups.find((g) => g.id === view.rack);
    if (!c.look) { once('rack', 'none', () => { rack.className = 'filter-rack is-empty'; rack.textContent = c.available ? '' : 'The studio is not running.'; }); return; }
    once('rack', [view.rack, group], () => {
      rack.textContent = '';
      rack.className = 'filter-rack ' + (group ? 'filter-rack--looks' : 'filter-rack--controls');
      if (group) for (const l of group.looks) {
        const b = button('filter-switch', undefined, () => { setLook({ lut: l.lut }); click(740); });
        b.dataset.lut = l.lut;
        b.append(el('span', 'filter-switch__led'), el('span', 'filter-switch__label', l.label));
        if (l.note) b.append(el('span', 'filter-switch__note', l.note));
        rack.append(b);
      } else {
        for (const [k, [label, min, max, step]] of Object.entries(camera.controls)) {
          const row = el('label', 'picture-control'), i = Object.assign(el('input', 'hw-slider'), { type: 'range', min, max, step, id: 'pic-' + k, title: 'Double-click: back to normal' });
          i.oninput = () => setLook({ [k]: +i.value });
          i.ondblclick = () => setLook({ [k]: k === 'strength' ? 100 : 0 });
          row.append(el('span', '', label), i, el('output'));
          rack.append(row);
        }
        rack.append(button('hw-btn', 'RESET SLIDERS', () => { camera.resetControls(); tellCamera({ look: camera.getState().look }); }));
      }
    });
    if (group) rack.querySelectorAll('.filter-switch').forEach((b) => pressed(b, camera.same(b.dataset.lut, c.look.lut)));
    else for (const k in camera.controls) { const i = $('pic-' + k); if (!i.matches(':active')) i.value = c.look[k]; text(i.nextElementSibling, k === 'exposure' ? signed(c.look[k], '') : k === 'strength' || k === 'fade' ? String(c.look[k]) : signed(c.look[k], '')); }
  }

  /** Two upright sliders for each light, brightness and warmth: the key light, then the background lights. */
  function drawLights() {
    const l = light.getState(), all = light.all(), box = $('lighting-knobs');
    once('lights', [all.map((z) => [z.id, z.name]), l.available, l.configured], () => {
      box.textContent = '';
      if (!all.length) box.append(el('p', 'light-none', l.available ? 'No light hub is set up. See .env.example.' : 'The studio is not running.'));
      for (const z of all) box.append(lamp(z));
      if (all.length === 1) box.append(el('p', 'light-none', 'BACKGROUND LIGHT: NOT CONFIGURED. Name the lamps in MUSE_BG_LIGHTS in the file .env.'));
    });
    for (const z of all) {
      const k = $('light-' + z.id), [bright, warm] = k.querySelectorAll('input'), [percent, kelvin] = k.querySelectorAll('.light-readout'), level = z.on ? z.brightness : 0;
      k.classList.toggle('is-off', !z.on);
      k.classList.toggle('is-gone', !z.connected);
      pressed(k.querySelector('.light-power'), z.on, 'is-on');
      if (!bright.matches(':active')) bright.value = level;
      if (!warm.matches(':active')) warm.value = z.kelvin;
      bright.style.setProperty('--level', level + '%');
      bright.setAttribute('aria-valuetext', z.on ? level + ' percent' : 'off');
      warm.setAttribute('aria-valuetext', z.kelvin + ' kelvin');
      text(percent, !z.connected ? '–' : z.on ? level + '%' : 'OFF');
      text(kelvin, !z.connected ? '–' : z.kelvin + 'K');
      k.title = !z.connected ? 'The hub cannot reach this light.' : z.mixed ? 'The lamps of this group are set differently. Moving a slider sets them all alike.' : '';
    }
  }
  function lamp(z) {
    const name = z.id === 'key' ? 'KEY LIGHT' : z.name.toUpperCase().replace(/^LIVING /, ''), get = () => light.all().find((x) => x.id === z.id);
    const box = el('div', 'light-group'), power = button('light-power', undefined, () => light.set(z.id, { on: !get().on })), sliders = el('div', 'light-sliders');
    box.id = 'light-' + z.id;
    power.append(el('i'), el('span', '', name));
    power.setAttribute('aria-label', name + ' on or off');
    const slider = (kind, what, min, max, step, notch, send) => {
      const col = el('div', 'light-col'), i = Object.assign(el('input', 'light-slider light-slider--' + kind), { type: 'range', min, max, step, title: what + ': drag up or down, or scroll' });
      i.setAttribute('aria-label', `${name}, ${what.toLowerCase()}`);
      i.setAttribute('aria-orientation', 'vertical');
      i.oninput = () => send(+i.value);
      i.addEventListener('wheel', (e) => { e.preventDefault(); if (e.deltaY) { i.value = +i.value + (e.deltaY < 0 ? notch : -notch); send(+i.value); } }, { passive: false });
      col.append(i, el('span', 'light-readout'));
      sliders.append(col);
    };
    slider('bright', 'Brightness', 0, 100, 1, 5, (v) => light.set(z.id, { brightness: v }));
    slider('warm', 'Warmth, warm at the bottom', 2700, 6500, 100, 100, (v) => light.set(z.id, { kelvin: v }));
    box.append(power, sliders);
    return box;
  }

  // ---- Window 5: export ----
  const FILMS = ['mp4', 'mov'];
  const CROP = 608 / 1920 * 100;                        // width of the upright picture in percent
  function drawExport() {
    const t = chosen(), up = view.aspect === '9:16', x = Math.max(CROP / 2, Math.min(100 - CROP / 2, view.cropX)), p = player();
    $('export-preview-box').classList.toggle('is-vertical', up);
    $('crop-mask-l').style.width = up ? x - CROP / 2 + '%' : '0%';
    $('crop-mask-r').style.width = up ? 100 - x - CROP / 2 + '%' : '0%';
    $('crop-guide-frame').style.left = x + '%';
    text($('crop-pos-chip'), `↔ ${Math.round(x)}%`);
    text($('export-preview-meta'), (up ? '9:16 // FROM 608×1080' : '16:9 // 1920×1080') + (t ? '' : ' // NO TAKE CHOSEN'));
    document.querySelectorAll('.aspect-btn').forEach((b) => pressed(b, b.dataset.aspect === view.aspect));
    const film = !!(t && t.video);
    if (!film && FILMS.includes(view.format)) view.format = 'mp3';
    text($('export-pill'), film ? 'RECORDED PICTURE' : 'LIVE FRAMING');
    document.querySelectorAll('[data-fmt]').forEach((b) => {
      const no = FILMS.includes(b.dataset.fmt) && !film;
      pressed(b, b.dataset.fmt === view.format);
      b.classList.toggle('is-later', no);
      b.setAttribute('aria-disabled', no);
    });
    $('picture-delay').classList.toggle('is-hidden', !film);
    if (film && !$('delay-slider').matches(':active')) { $('delay-slider').value = t.delay; text($('delay-out'), t.delay + ' ms'); }
    if (view.exporting && S().making !== null) { $('bounce-progress').parentElement.classList.remove('is-busy'); $('bounce-progress').style.width = S().making * 100 + '%'; text($('export-status-line'), `MAKING THE VIDEO… ${Math.round(S().making * 100)}%`); }
    $('export-version').classList.toggle('is-hidden', !(t && t.in3d));
    document.querySelectorAll('[data-ver]').forEach((b) => pressed(b, b.dataset.ver === view.version));
    $('btn-run-bounce').disabled = view.exporting || !t || !t.playable || recording();
    if (!view.exporting) once('export-line', [t && t.name, view.format, view.version, !!(p && p.remix), recording()], () => text($('export-status-line'), !t ? 'CHOOSE A TAKE ON THE LEFT'
      : p && p.remix ? 'EXPORTS THE SAVED TAKE. SAVE YOUR MIX FIRST TO INCLUDE IT.' : `READY: ${t.title}.${view.format}`));
    if (view.active !== 'export') return;
    if (t && !shapes[t.name] && t.playable) sound.wave(t.name).then((w) => { if (!shapes[t.name]) { shapes[t.name] = w; draw(); } });
    once('export-wave', [t && t.name, !!(t && shapes[t.name]), innerWidth, innerHeight], () => {
      const f = fit($('export-wave-canvas')), wave = t && shapes[t.name];
      if (!f || !wave || !wave.length) return;
      const top = Math.max(0.05, ...wave), bars = Math.min(300, Math.floor(f.w / 3.4));
      f.c.fillStyle = '#EB4D28';
      for (let i = 0; i < bars; i++) { const a = Math.max(1, wave[Math.floor(i / bars * wave.length)] / top * f.h * 0.44); f.c.fillRect(4 + i / bars * (f.w - 8), f.h / 2 - a, 2, a * 2); }
    });
  }
  const saveFraming = () => { const t = chosen(); if (t) act(() => camera.setFraming(t.name, view.aspect, view.cropX)); };
  async function exportFile() {
    const t = chosen(), line = $('export-status-line');
    if (!t) return;
    view.exporting = true;
    drawExport();
    line.textContent = 'MAKING THE FILE…';
    $('bounce-progress').parentElement.classList.add('is-busy');
    try {
      const f = await sound.prepare(t.name, view.version, view.format);
      const get = () => Object.assign(el('a', 'export-again', 'SAVE AGAIN'), { href: f.url, download: f.file });
      get().click();
      line.replaceChildren(`DONE // ${f.file}, ${(f.size / 1e6).toFixed(1)} MB, IN YOUR DOWNLOADS // `, get());        // the browser may have refused a download so long after the click
    } catch (e) {
      line.textContent = e.message;
    }
    $('bounce-progress').parentElement.classList.remove('is-busy');
    $('bounce-progress').style.width = '';
    view.exporting = false;
    $('btn-run-bounce').disabled = false;
  }

  // ---- Chat ----
  const STATUS = { ready: '', starting: 'WAITING FOR ITS LANGUAGE MODEL…', off: 'HAMBE IS NOT RUNNING' };
  function drawChat() {
    const c = chat.getState(), open = c.available && c.status === 'ready' && !recording();
    text($('chat-status'), !c.available ? 'STUDIO NOT RUNNING' : recording() ? 'HAMBE WAITS WHILE YOU RECORD' : c.status === 'thinking' ? (c.busy ? c.busy.toUpperCase() + ' IS WORKING…' : 'CHOOSING WHO DOES THIS…') : STATUS[c.status] ?? '');
    $('chat-send').disabled = !open;
    once('chat', [c.messages, (player() && player().remix || {}).work], () => {
      const box = $('chat-messages');
      box.textContent = '';
      if (!c.messages.length) box.append(assistant(el('span', '', 'Say what you want in your own words. I give it to the sound engineer, the lighting assistant or the videographer. You can undo every change.')));
      for (const m of c.messages) {
        if (m.who === 'you') { box.append(el('div', 'chat-msg--user', m.text)); continue; }
        const body = [];
        if (m.parts && m.parts.length) for (const p of m.parts) body.push(el('span', 'chat-msg__by', p.by), el('span', '', p.text));
        else body.push(el('span', '', m.text));
        for (const d of m.did || []) body.push(el('span', 'chat-msg__meta', d));
        if (m.proposal) {
          body.push(el('span', 'chat-msg__meta', m.proposal));
          if (!m.proposal.endsWith('(done)')) body.push(button('hw-btn hw-btn--orange', 'APPLY TO LIVE SOUND', () => act(() => chat.apply(m.id))));
        }
        if (m.undo) body.push(button('hw-btn', 'UNDO', () => act(async () => { await chat.undo(m.id); light.refresh(); camera.refresh(); sound.refresh(); })));
        box.append(assistant(...body));
      }
      box.scrollTop = box.scrollHeight;
    });
  }
  function assistant(...parts) {
    const row = el('div', 'chat-msg--assistant'), mark_ = el('span', 'chat-msg__sparkle'), body = el('div', 'chat-msg__body');
    mark_.innerHTML = MUSE_SVG.sparkle(13);
    body.append(...parts);
    row.append(mark_, body);
    return row;
  }
  async function ask(words) {
    if (!words.trim()) return false;
    return !!(await act(() => chat.ask(words)));
  }

  // ---- Drawers ----
  const DRAWERS = { setup: ['I/O CONFIG', 'SETUP — WHAT IS CONNECTED'], menu: ['PROJECT', 'MENU — WINDOWS, LIVE MIX AND TAKES'], help: ['GUIDE', 'HELP — HOW IT WORKS'], tune: ['TUNE MODE', 'TUNE — A SINGER OR AN INSTRUMENT'] };
  function openDrawer(name) { view.drawer = name; delete seen.drawer; [$('drawer-tag').textContent, $('drawer-title').textContent] = DRAWERS[name]; $('drawer-backdrop').classList.add('is-open'); draw(); $('drawer-close').focus(); }
  function closeDrawer() { if (!view.drawer) return; view.drawer = null; $('drawer-backdrop').classList.remove('is-open'); draw(); }
  const card = (heading, ...rows) => { const c = el('div', 'drawer-card'); c.append(el('div', 'drawer-card__title', heading), ...rows); return c; };
  const row = (label, ...right) => { const r = el('div', 'setting-row'); r.append(typeof label === 'string' ? el('span', '', label) : label, ...right); return r; };
  /** Which microphone is the voice, a second singer, and making the DJI microphones sound like the SM7dB. */
  function remoteCard() {
    return card('Bluetooth remote', row('Remote', el('code')), row('Pair a Sony-type remote', button('hw-btn', '', () => {
      const r = remote.getState(), b = $('remote-pair');
      if (r.pairing) return act(() => remote.pair(false), 'Pairing stopped');
      if (r.paired && !b.dataset.sure) { b.dataset.sure = 1; setTimeout(() => { delete b.dataset.sure; draw(); }, 4000); return drawRemote(); }
      delete b.dataset.sure;
      act(() => remote.pair(true), 'Now hold the pairing button on the remote until its light changes');
    }, { id: 'remote-pair' })), Object.assign(el('p', 'drawer-text'), { id: 'remote-note' }));
  }
  function drawRemote() {
    const r = remote.getState(), b = $('remote-pair'), lamp = b.closest('.drawer-card').querySelector('code');
    text(lamp, !r.available || !r.running ? 'NOT RUNNING' : r.pairing ? 'WAITING FOR A REMOTE…' : r.connected ? 'CONNECTED' + (r.battery === null ? '' : ` · BATTERY ${r.battery}%`) : r.paired ? 'ASLEEP: PRESS ANY BUTTON' : 'NOT PAIRED');
    lamp.className = r.connected ? 'is-ok' : 'is-missing';
    text(b, r.pairing ? 'STOP' : b.dataset.sure ? 'FORGET THE OLD ONE?' : r.paired ? 'PAIR AGAIN' : 'PAIR');
    b.disabled = !r.running;
    text($('remote-note'), r.trouble || (r.pairing ? 'Hold the pairing button on the remote until its light changes. Do not use the Bluetooth settings of the laptop: there it would only be a phone remote with one button.'
      : 'REC: start and stop a take. SHUTTER: mark. AF: play or pause the last take. T and W: key light up and down, hold to go on. W switches it off at the end, T on again.'));
  }
  function voiceCard() {
    const names = sound.micNames, choice = (which, mics) => mics.map((m) => button('hw-btn', names[m] || 'NONE', () => act(() => sound.useMic(which, m)), { id: `mic-${which}-${m}` }));
    const level = Object.assign(el('input', 'hw-slider'), { type: 'range', min: -20, max: 12, step: 1, id: 'mic-level', title: 'Double-click: as loud as the main voice' });
    level.setAttribute('aria-label', 'Level of the second voice in dB');
    level.oninput = () => { level.moved = Date.now(); sound.level('vocal2', +level.value); text(level.nextElementSibling, signed(+level.value, ' dB')); };
    level.ondblclick = () => { level.value = 0; level.oninput(); };
    const c = card('Voices', row('DJI transmitters', el('code'), el('code')), row('Main voice', ...choice('voice', Object.keys(names))), row('Second voice', ...choice('second', ['off', ...Object.keys(names)])), row('Level of the second voice', level, el('output')),
      row('Sound like the SM7dB', button('hw-btn', 'MATCH THE DJI MICS', () => act(() => sound.matchMic(), 'Sing now, for 20 seconds'), { id: 'mic-match' })), Object.assign(el('p', 'drawer-text'), { id: 'mic-note' }));
    c.classList.add('voice-card');
    return c;
  }
  const heardAt = {};
  function drawVoices(s) {
    const m = s.mics, busy = recording() || !!m.matching, level = $('mic-level');
    for (const mic of ['off', ...Object.keys(sound.micNames)]) for (const which of ['voice', 'second']) {
      const b = $(`mic-${which}-${mic}`);
      if (!b) continue;
      pressed(b, m[which] === mic, 'hw-btn--orange');
      b.disabled = busy;
    }
    // The receiver does not say which transmitter is on, but a transmitter that is on always sends a little noise.
    $('drawer-body').querySelectorAll('.voice-card code').forEach((e, i) => {
      const db = m.db['dji' + (i + 1)], there = m.dji > i, on = there && db > -110;
      if (on) heardAt[i] = Date.now();
      const active = there && Date.now() - (heardAt[i] || 0) < 3000;
      text(e, `DJI ${i + 1} ${!there ? 'NOT CONNECTED' : active ? m.mono && !m.gear['dji' + (i + 1)].role ? 'CONNECTED' : (db > -50 ? 'ON · SOUND' : 'ON') : 'OFF OR MUTED'}`);
      e.className = active ? 'is-ok' : 'is-missing';
    });
    level.disabled = busy || m.second === 'off';
    if (!level.matches(':active') && Date.now() - (level.moved || 0) > 1500) { level.value = m.secondDb; text(level.nextElementSibling, signed(m.secondDb, ' dB')); }
    $('mic-match').disabled = busy || !m.dji;
    text($('mic-match'), m.matching ? `SING… ${m.matching.left} s` : m.matched ? 'MATCH AGAIN' : 'MATCH THE DJI MICS');
    const wireless = m.voice !== 'sm7db' || !['sm7db', 'off'].includes(m.second), two = m.gear.dji1.role && m.gear.dji2.role;
    text($('mic-note'), m.matching ? 'Sing normally, with the microphone where you will wear it. Best: into the SM7dB at the same time.' : m.error ? m.error
      : wireless && !m.dji ? 'The DJI receiver is not connected.' : two && (m.mono || m.dji < 2) ? 'The receiver mixes both microphones into one track. For a separate track for each singer, set the receiver to S.'
      : m.matched ? m.note : 'Not matched yet: a DJI microphone gets the same gate, tone, compressor and reverb as the SM7dB, but still sounds like itself. Wear it, press the button and sing for 20 seconds.');
  }
  // ---- Tune mode: listen to a singer or a guitar, adjust, compare, save. The studio works the sound out (tune.py), this page only shows the steps. ----
  const TUNED = { vocal: 'Main voice', vocal2: 'Second voice', acoustic: 'Acoustic guitar', electric: 'Electric guitar' };
  const own = (id) => (id.startsWith('vocal') ? 'YOU' : 'YOUR OWN GUITAR');
  /** Opens tune mode for a part of the live sound. Others can listen for the event too. */
  function openTune(id, target = id) { document.dispatchEvent(new CustomEvent('muse:tune', { detail: { action: 'tune', target } })); const t = S().tune; view.tune = t && t.stage !== 'idle' ? t.slot : id; view.tuneName = (t && t.name) || ''; openDrawer('tune'); }
  /** In Setup: which saved tuning each voice and guitar uses. */
  function tuningCard() {
    const c = card('Singers and instruments', ...Object.keys(TUNED).map((id) => {
      const pick = Object.assign(el('select', 'tune-pick'), { id: 'tune-use-' + id });
      pick.setAttribute('aria-label', 'Tuning of the ' + TUNED[id].toLowerCase());
      pick.onchange = () => act(() => sound.tune.use(id, pick.value), `${TUNED[id]}: ${pick.selectedOptions[0].textContent}`);
      return row(TUNED[id], pick, button('hw-btn', 'TUNE', () => openTune(id), { id: 'tune-open-' + id }));
    }), el('p', 'drawer-text', 'A tuning is the sound for one singer or instrument. YOU is your own approved sound; tunings never change it.'));
    c.classList.add('voice-card');
    return c;
  }
  function drawTunings(s) {
    for (const id of Object.keys(TUNED)) {
      const pick = $('tune-use-' + id), list = s.tune.saved[id];
      once('pick-' + id, [list, pick.isNew = pick.isNew || Math.random()], () => pick.replaceChildren(...[{ id: '', name: own(id) }, ...list].map((p) => Object.assign(el('option', '', p.name), { value: p.id }))));
      if (document.activeElement !== pick) pick.value = s.tune.used[id];
      pick.disabled = recording();
    }
  }
  const STEPS = { wait: ['ONE MOMENT', 'Connecting the microphone.'], silence: ['SILENCE', 'Do not sing or play. The studio listens to the room.'], normal: ['NORMAL', 'Sing or play as you do in a song.'], loud: ['LOUDEST PART', 'Now the loudest part of the song.'] };
  function drawTune(s, body) {
    const t = s.tune, id = t && t.stage !== 'idle' ? t.slot : view.tune;
    if (!t) return once('drawer', ['tune', 0], () => body.replaceChildren(el('p', 'drawer-text', 'The studio is not running.')));
    once('drawer', ['tune', t.stage, id, t.phase, t.notes, t.error, t.saved, t.again], () => {
      const parts = [], guitar = !id.startsWith('vocal');
      if (t.stage === 'idle' || t.stage === 'failed') {
        const who = el('div', 'quick-row');
        for (const k of Object.keys(TUNED)) who.append(button('hw-btn' + (k === id ? ' hw-btn--orange' : ''), TUNED[k], () => { act(() => (t.stage === 'failed' ? sound.tune.cancel() : Promise.resolve())); view.tune = k; draw(); }));
        parts.push(card('What to tune', who, el('p', 'drawer-text', guitar
          ? 'Takes 35 seconds: 5 of silence, 20 of normal playing, 10 of the loudest part. A guitar only gets a gentle tone and the right level: its sound comes from the pedals and the amp.'
          : 'Takes 35 seconds: 5 of silence, 20 of normal singing, 10 of the loudest part. The singer keeps their own voice and gets your reverb and your loudness.'),
          ...(t.error ? [el('p', 'drawer-text tune-error', t.error)] : []), button('hw-btn hw-btn--orange tune-go', t.error ? 'TRY AGAIN' : 'START LISTENING', async () => { if (t.stage === 'failed') await act(() => sound.tune.cancel()); view.tuneName = ''; act(() => sound.tune.start(id)); }, { id: 'tune-start' })));
        const list = el('div', 'takes-list');
        for (const p of t.saved[id]) {
          const d = el('div', 'take-item'), words = el('div'), b = button('hw-btn', 'DELETE', () => {
            if (b.dataset.sure) return void act(() => sound.tune.remove(id, p.id), 'Deleted');
            b.dataset.sure = 1;
            b.textContent = 'FOR GOOD?';
            setTimeout(() => { delete b.dataset.sure; b.textContent = 'DELETE'; }, 4000);
          });
          words.append(el('div', '', p.name), el('div', 'take-item__meta', [p.made, p.mic === 'dji' ? 'DJI MICROPHONE' : p.mic ? 'SM7dB' : ''].filter(Boolean).join(' · ')));
          b.setAttribute('aria-label', 'Delete the tuning ' + p.name);
          d.append(words, ...(p.again ? [button('hw-btn', 'ADJUST', () => { view.tuneName = p.name; act(() => sound.tune.again(id, p.id)); }, { title: 'Open it again with its recording. The singer need not be here.' })] : []), b);
          list.append(d);
        }
        if (!t.saved[id].length) list.append(el('p', 'drawer-text', 'None yet.'));
        parts.push(card(guitar ? 'Saved instruments' : 'Saved singers', list));
      } else if (t.stage === 'listening' || t.stage === 'working') {
        const [head, words] = t.stage === 'working' ? ['WORKING IT OUT', 'A few seconds.'] : STEPS[t.phase], box = card(TUNED[id]), bar = el('div', 'tune-level');
        bar.append(Object.assign(el('div'), { id: 'tune-bar' }));
        box.append(el('div', 'tune-step', head), Object.assign(el('div', 'tune-count'), { id: 'tune-count' }), el('p', 'drawer-text', words), ...(t.stage === 'working' ? [] : [bar]), button('hw-btn', 'CANCEL', () => act(() => sound.tune.cancel()), { id: 'tune-cancel' }));
        box.classList.add('tune-now');
        parts.push(box);
      } else {
        const hear = el('div', 'quick-row'), words = { warmth: 'Warmth', clarity: 'Clarity', reverb: 'Reverb', level: 'Level' }, name = Object.assign(el('input', 'chat-sidebar__input'), { value: view.tuneName || t.name, maxLength: 40, placeholder: guitar ? 'e.g. Taylor' : 'name of the singer', id: 'tune-name' });
        for (const [which, label] of [['before', guitar ? 'BEFORE: YOUR SETTINGS' : 'BEFORE: YOUR SOUND'], ['after', 'AFTER: TUNED']]) hear.append(button('hw-btn', label, () => act(() => sound.tune.hear(S().tune.playing === which ? 'off' : which)), { id: 'tune-' + which }));
        name.setAttribute('aria-label', 'Name of this tuning');
        name.oninput = () => { view.tuneName = name.value; draw(); };
        name.onkeydown = (e) => { if (e.key === 'Enter') $('tune-save').click(); };
        const sliders = Object.keys(t.sliders).map((k) => {
          const most = k === 'reverb' || k === 'level' ? 10 : 6, i = Object.assign(el('input', 'hw-slider'), { type: 'range', min: -most, max: most, step: 0.5, id: 'tune-' + k, title: 'Double-click: 0' });
          i.setAttribute('aria-label', words[k] + ' in dB');
          i.oninput = () => { i.moved = Date.now(); sound.tune.adjust(k, +i.value); text(i.nextElementSibling, signed(+i.value, ' dB')); };
          i.ondblclick = () => { i.value = 0; i.oninput(); };
          return row(words[k], i, el('output'));
        });
        parts.push(card(TUNED[id] + ': what was found', ...t.notes.map((n) => el('p', 'drawer-text', n))),
          card('Compare', hear, el('p', 'drawer-text', guitar ? 'The same playing, in your headphones.' : 'The same singing, in your headphones. The reverb here is a close copy; live it is your real one.'), ...sliders, el('p', 'drawer-text', 'You can also tell Hambe: "less sharp", "a bit warmer".')),
          card('Save', row('Name', name), row('Its recording is kept with it, on this laptop only.', button('hw-btn', 'THROW AWAY', () => act(() => sound.tune.cancel(), 'Not saved'), { id: 'tune-cancel' }), button('hw-btn hw-btn--orange', 'SAVE AND USE', async () => {
            const n = $('tune-name').value.trim(), there = S().tune.saved[id].some((p) => p.name.toLowerCase() === n.toLowerCase());
            if (await act(() => sound.tune.save(n, there), `Saved. ${TUNED[id]}: ${n}`)) { view.tuneName = ''; openDrawer('setup'); }
          }, { id: 'tune-save' }))));
      }
      body.replaceChildren(...parts);
    });
    if (t.stage === 'listening') {
      text($('tune-count'), t.phase === 'wait' ? '' : `${t.phase_left} s`);
      const L = s.levels, db = id === 'vocal' ? L.ch3 : id === 'vocal2' ? L.voice2 : id === 'electric' ? L.ch4 : Math.max(L.ch5, L.ch6);
      $('tune-bar').style.width = height(db ?? -200) * 100 + '%';
    } else if (t.stage === 'ready') {
      for (const w of ['before', 'after']) pressed($('tune-' + w), t.playing === w, 'hw-btn--orange');
      text($('tune-after'), t.busy ? 'AFTER: ONE MOMENT…' : 'AFTER: TUNED');
      for (const k in t.sliders) { const i = $('tune-' + k); if (!i.matches(':active') && Date.now() - (i.moved || 0) > 1500) { i.value = t.sliders[k]; text(i.nextElementSibling, signed(t.sliders[k], ' dB')); } }
      const n = (view.tuneName || '').trim().toLowerCase();
      text($('tune-save'), t.saved[id].some((p) => p.name.toLowerCase() === n) ? 'REPLACE AND USE' : 'SAVE AND USE');
    }
  }
  function drawDrawer() {
    const body = $('drawer-body'), s = S(), l = light.getState();
    if (view.drawer === 'setup') {
      const known = [['Zoom X8 (48 kHz, 32-bit float)', s.devices.x8], ['EP-133 drums', s.devices.ep133], ['DJI wireless microphones', !!s.devices.dji], ['Voice sound', s.devices.vocal_chain], ['Guitar mix', s.devices.band_chain], ['Headphones in the laptop', s.devices.headphones],
        ['Camera view', camera.getState().running], ...light.all().map((z) => [z.name, z.connected]), ...(l.configured ? [] : [['Light hub', false]]), ['Hambe', chat.getState().available && chat.getState().status !== 'off']];
      once('drawer', ['setup', known, view.clicks], () => {
        const grid = el('div', 'drawer-grid-2');
        grid.append(card('Connected', ...known.map(([n, on]) => row(n, el('code', on ? 'is-ok' : 'is-missing', on ? 'READY' : 'NOT READY')))),
          card('This page', row('Click sounds (never while recording)', button('hw-btn' + (view.clicks ? ' hw-btn--orange' : ''), view.clicks ? 'ON' : 'OFF', () => { view.clicks = !view.clicks; localStorage.museClicks = view.clicks ? 'on' : 'off'; draw(); })),
            el('p', 'drawer-text', 'Input gain, phantom power, the X-Y microphones and the headphone level are set on the X8 itself. The page cannot change them.')));
        body.replaceChildren(voiceCard(), tuningCard(), remoteCard(), grid);
      });
      drawRemote();
      if (s.mics) drawVoices(s);
      if (s.tune) drawTunings(s);
    } else if (view.drawer === 'tune') {
      drawTune(s, body);
    } else if (view.drawer === 'menu') {
      once('drawer', ['menu', view.active, s.takes, s.take.state], () => {
        const windows = el('div', 'roadmap-row'), grid = el('div', 'drawer-grid-2');
        VIEWS.forEach((v, i) => { const b = button('roadmap-card' + (v === view.active ? ' is-current' : ''), undefined, () => show(v)); b.append(el('span', 'roadmap-card__step', 'WINDOW ' + (i + 1)), el('span', 'roadmap-card__name', ['Setup', 'Film & Light', 'Record A/V', 'Mixing', 'Spatial 3D', 'Export'][i])); windows.append(b); });
        const name = Object.assign(el('input', 'chat-sidebar__input'), { value: view.name, maxLength: 40, placeholder: 'mysong', id: 'take-name' });
        name.setAttribute('aria-label', 'Name of the next take');
        name.oninput = () => { view.name = name.value; localStorage.museName = name.value; };
        const live = ['electric', 'acoustic', 'beats'].map((id) => {
          const low = id === 'beats' ? -40 : -30, high = id === 'beats' ? 0 : 12, i = Object.assign(el('input', 'hw-slider'), { type: 'range', min: low, max: high, step: 1, id: 'live-' + id });
          i.setAttribute('aria-label', STEMS[id].name + ' live level in dB');
          i.oninput = () => { sound.level(id, +i.value); text(i.nextElementSibling, signed(+i.value, ' dB')); };
          return row(button('hw-btn', STEMS[id].name, () => mute(id), { id: 'live-on-' + id }), i, el('output'));
        });
        const takes = el('div', 'takes-list');
        for (const t of s.takes) {
          const d = el('div', 'take-item'), words = el('div'), b = button('hw-btn', 'DELETE', () => {
            if (b.dataset.sure) { act(() => sound.remove(t.name), 'Deleted'); return; }
            b.dataset.sure = 1;
            b.textContent = 'FOR GOOD?';
            setTimeout(() => { delete b.dataset.sure; b.textContent = 'DELETE'; }, 4000);
          }, { disabled: recording() });
          b.setAttribute('aria-label', 'Delete ' + t.name);
          words.append(el('div', '', t.title), el('div', 'take-item__meta', [short(t.seconds), t.when, t.markers.length ? t.markers.length + ' MK' : '', t.video ? 'PICTURE' : '', t.bytes > 1e8 ? (t.bytes / 1e9).toFixed(1) + ' GB' : '', ...t.problems].filter(Boolean).join(' · ')));
          d.append(words, b);
          takes.append(d);
        }
        if (!s.takes.length) takes.append(el('p', 'drawer-text', 'No takes yet.'));
        grid.append(card('Next take', row('Name', name), el('div', 'drawer-card__title', 'Live mix, heard and recorded from now on'), ...live, el('p', 'drawer-text', 'Every instrument is also recorded on its own track, also when it is off here.')), card(`Takes (${s.takes.length})`, takes));
        const old = Object.assign(el('a', 'hw-btn', 'OPEN THE LEGACY PAGE'), { href: '/legacy', target: '_blank' });
        body.replaceChildren(card('Windows', windows), grid, row('The page from before this design.', old));
      });
      for (const id of ['electric', 'acoustic', 'beats']) {
        const c = s.channels[id], i = $('live-' + id);
        if (c.db !== null && !i.matches(':active') && Date.now() - (i.moved || 0) > 1500) { i.value = c.db; text(i.nextElementSibling, signed(c.db, ' dB')); }
        i.oninput && i.matches(':active') && (i.moved = Date.now());
        pressed($('live-on-' + id), !c.muted, 'hw-btn--orange');
      }
    } else if (view.drawer === 'help') {
      once('drawer', ['help', view.flow], () => {
        const grid = el('div', 'drawer-grid-2'), keys = [['Mute electric, acoustic, beats', '2 3 4'], ['Record or stop', 'R'], ['Play or pause', 'SPACE'], ['Mark this moment of the take', 'M'], ['Film window', 'F'], ['Delete the chosen take, in the export window', 'DEL'], ['Stop, back to the start', 'S']];
        grid.append(card('Recording', el('p', 'drawer-text', 'Press REC in the record window: sound and, while the camera is on, picture. TALK MODE takes the reverb off your voice, also in the middle of a take. MARK remembers a moment: the mark appears above the tracks in the mixing window. Muting an instrument only takes it out of the mix; its own track is still recorded.'),
          button('hw-btn' + (view.flow ? ' hw-btn--orange' : ''), view.flow ? 'HIDE SIGNAL FLOW' : 'SHOW SIGNAL FLOW', () => { view.flow = !view.flow; show('recording'); })), card('Keys', ...keys.map(([a, b]) => row(a, el('code', '', b)))));
        const calls = card('Calls and streams', el('p', 'drawer-text', 'Press CALL in the record window, then choose "Muse Room" as the microphone and as the camera in Zoom, Meet, OBS or any other app. VOICE ONLY sends your clean voice, FULL MIX everything. What you mute here is not heard there.'),
          el('p', 'drawer-text', 'Without the studio camera, choose your webcam in the app and keep the Muse Room microphone. The studio remembers a SOUND LATER value for each.'),
          el('p', 'drawer-text', 'Set it once: record yourself in the app while you clap. If you hear the clap before you see it, move SOUND LATER to the right.'),
          el('p', 'drawer-text', 'For music, switch off the noise suppression and echo cancellation of the app ("original sound" in Zoom), and wear headphones.'));
        const say = el('div', 'quick-row');
        for (const q of ['the guitar is too quiet while I sing', 'light a bit warmer', 'dim the background lights', 'more contrast in the video', 'give me the kodak portra 400 look']) say.append(button('hw-btn', q, () => { closeDrawer(); ask(q); }));
        body.replaceChildren(grid, calls, card('Things to say to Hambe', say));
      });
    }
  }

  // ---- What moves all the time ----
  const smooth = {}, history_ = [new Float32Array(120), new Float32Array(120)];
  const fall = (key, v) => (smooth[key] = Math.max(v, (smooth[key] || 0) * 0.88));
  const ladder = (id, v, classes) => { const spans = $(id).children, n = Math.round(v * spans.length); for (let i = 0; i < spans.length; i++) { const c = i < n ? classes(i / spans.length) : ''; if (spans[i].className !== c) spans[i].className = c; } };
  let ticks = 0;
  function animate() {
    requestAnimationFrame(animate);
    if (document.hidden) return;
    const L = S().available ? S().levels : {}, p = player(), at = share();
    const live = { 0: L.ch3, 1: L.ch4, 2: L.ch5, 3: L.ch6, 4: L.dl, 5: L.dr, 6: L.left, 7: L.right };
    const v = Object.fromEntries(Object.entries(live).map(([k, db]) => [k, fall('m' + k, height(db ?? -200))]));
    const heard = (wave, gain = 1) => { const w = shapes[wave]; return p && p.playing && w && w.length ? height(20 * Math.log10(Math.max(1e-6, w[Math.min(w.length - 1, Math.floor(at * w.length))] * gain))) : 0; };

    if (view.active === 'recording') {
      for (const k in v) { const m = $('meter-fill-' + k); m.style.height = v[k] * 100 + '%'; m.classList.toggle('is-clip', v[k] > 0.99); m.classList.toggle('is-orange', v[k] > 0.9 && v[k] <= 0.99); }
      if (ticks++ % 3 === 0) {
        for (const [i, x] of [[0, v[0]], [1, Math.max(v[1], v[2], v[4])]]) { history_[i].copyWithin(0, 1); history_[i][119] = x; }
        const f = fit($('mixer-waveform'));
        if (f) for (let i = 0; i < 120; i++) for (const [n, y] of [[0, 0.28], [1, 0.72]]) { const a = Math.max(0.8, history_[n][i] * f.h * 0.22); f.c.fillStyle = n ? '#D2D6DC' : recording() ? '#EB4D28' : '#E8ECEF'; f.c.fillRect(i * f.w / 120, f.h * y - a, Math.max(1, f.w / 120 - 0.6), a * 2); }
        text($('rotary-readout'), (L.mix ?? -200) < -90 ? 'SILENT' : `${Math.round(L.mix)} dB`);
      }
    } else if (view.active === 'record') {
      const cls = (q) => (q > 0.92 ? 'is-r' : q > 0.72 ? 'is-a' : 'is-g');
      for (let i = 0; i < 8; i++) ladder('rv-meter-' + i, v[i], cls);
      if (ticks++ % 3 === 0) {
        for (const [i, x] of [[0, v[0]], [1, Math.max(v[1], v[2], v[4])]]) { history_[i].copyWithin(0, 1); history_[i][119] = x; }
        const f = fit($('rv-waveform'));
        if (f) {
          for (let i = 0; i < 120; i++) {
            const x = i * f.w / 120, bw = Math.max(1.2, f.w / 120 - 0.8);
            const a0 = Math.max(1, history_[0][i] * f.h * 0.22);
            const a1 = Math.max(1, history_[1][i] * f.h * 0.22);
            f.c.fillStyle = recording() ? '#EB4D28' : '#F4F4F2';
            f.c.fillRect(x, f.h * 0.28 - a0, bw, a0 * 2);
            f.c.fillStyle = recording() ? '#F09D82' : '#C9CED5';
            f.c.fillRect(x, f.h * 0.72 - a1, bw, a1 * 2);
          }
        }
        text($('rv-rotary-readout'), (L.mix ?? -200) < -90 ? 'SILENT' : `${Math.round(L.mix)} dB`);
      }
    } else if (view.active === 'film') {
      const c = (q) => (q > 0.9 ? 'is-hot' : 'is-lit');
      ladder('film-ladder-l', v[6], c);
      ladder('film-ladder-r', v[7], c);
    } else if (view.active === 'export') {
      const x = fall('e', heard(p && p.name)), c = (q) => (q > 0.95 ? 'is-r' : q > 0.8 ? 'is-a' : 'is-g');
      ladder('exp-meter-l', x, c);
      ladder('exp-meter-r', x, c);
    } else if (view.active === 'mixing') {
      const r = remix();
      if (r) for (const id of [...lanes(), 'master']) {
        const x = fall('l' + id, id === 'master' ? heard(p.name) : r.stems[id].on ? heard(r.work + id, 10 ** (r.stems[id].db / 20)) : 0);
        for (const q of 'LR') { const m = $(`lm${q}-${id}`); if (m) { m.style.height = x * 100 + '%'; m.style.background = x > 0.98 ? '#EB4D28' : x > 0.88 ? '#E8C170' : '#4FBF7A'; } }
      }
    }
    if (view.active === 'mixing' || view.active === 'spatial' || view.active === 'export') {
      const seconds = position(), percent = at * 100 + '%', stamp = `${clock(seconds)}.${Math.floor(seconds * 10 % 10)}`;
      for (const k of ['mix', 'sp', 'exp']) { $('scrubber-fill-' + k).style.width = percent; $('scrubber-thumb-' + k).style.left = percent; }
      text($('mix-timecode'), stamp);
      text($('sp-timecode'), stamp);
      text($('exp-cur-time'), clock(seconds));
      text($('scrubber-callout-sp'), clock(seconds));
      $('export-wave-playhead').style.left = percent;
      const head = innerWidth <= 680 ? 118 : 186;
      $('daw-playhead').style.left = `calc(${head}px + (100% - ${head}px) * ${at})`;
      $('daw-playhead').style.visibility = remix() ? '' : 'hidden';
    }
  }

  // ---- Everything together ----
  /** In every window: whether the live sound is in the headphones. */
  function drawMonitor() {
    const muted = S().monitor === false, b = $('nav-monitor');
    text(b, muted ? 'MONITOR MUTED' : 'MUTE MONITOR');
    pressed(b, muted, 'is-muted');
  }

  function draw() { drawMonitor(); drawWindows(); drawRecording(); drawRecordView(); drawTakes(); drawMixing(); drawSpatial(); drawFilm(); drawExport(); drawChat(); drawDrawer(); }

  /** Moving along the time line: shown at once, sent when the finger lets go. */
  function scrubber(e) {
    let drag = false;
    const to = (ev) => { const b = e.getBoundingClientRect(); view.scrub = Math.max(0, Math.min(1, (ev.clientX - b.left) / b.width)); };
    const end = async () => {
      if (!drag) return;
      drag = false;
      e.classList.remove('is-scrubbing');
      await act(() => sound.seek(view.scrub * player().length));
      view.scrub = null;
    };
    e.addEventListener('pointerdown', (ev) => { if (!player() || recording()) return toast(note() || 'Press play first.'); drag = true; e.classList.add('is-scrubbing'); e.setPointerCapture(ev.pointerId); to(ev); });
    e.addEventListener('pointermove', (ev) => { if (drag) to(ev); });
    e.addEventListener('pointerup', end);
    e.addEventListener('pointercancel', end);
    e.addEventListener('keydown', (ev) => { const s = { ArrowLeft: -5, ArrowRight: 5 }[ev.key]; if (s && player()) { ev.preventDefault(); act(() => sound.seek(Math.max(0, Math.min(player().length, position() + s)))); } });
  }

  function build() {
    $('chat-header-sparkle').innerHTML = MUSE_SVG.sparkle(22);
    $('mobile-chat-sparkle').innerHTML = MUSE_SVG.sparkle(15);
    $('signal-flow-mount').innerHTML = MUSE_SVG.signalFlowOverlay();
    ['3', '4', '5', '6', 'D', 'D', '', 'L', 'R'].forEach((label, i) => {
      if (!label) return $('screen-meters').append(el('div', 'meter-divider'));
      const col = el('div', 'meter-col'), track = el('div', 'meter-bar-track'), fill = el('div', 'meter-fill');
      col.title = ['Voice', 'Electric guitar', 'Acoustic, left', 'Acoustic, right', 'Drums, left', 'Drums, right', '', 'Mix, left', 'Mix, right'][i];
      fill.id = 'meter-fill-' + (i > 6 ? i - 1 : i);
      track.append(fill);
      col.append(track, el('span', 'meter-label', label));
      $('screen-meters').append(col);
    });
    for (let i = 0; i < 8; i++) $('beats-steps').append(el('span', 'beats-step-dot'));
    for (const [id, n] of [['film-ladder-l', 14], ['film-ladder-r', 14], ['exp-meter-l', 44], ['exp-meter-r', 44]]) for (let i = 0; i < n; i++) $(id).append(el('span'));
    // Build Window 3 Record View 6-channel + Master L/R segmented vertical meters
    ['VOICE', 'AMP', 'AC L', 'AC R', 'BEAT L', 'BEAT R', '', 'MIX L', 'MIX R'].forEach((label, i) => {
      if (!label) return $('rv-meters').append(el('div', 'meter-divider'));
      const col = el('div', 'rv-meter-col'), track = el('div', 'rv-meter-track');
      track.id = 'rv-meter-' + (i > 6 ? i - 1 : i);
      for (let s = 0; s < 14; s++) track.append(el('span'));
      col.append(track, el('span', 'rv-meter-lbl', label));
      $('rv-meters').append(col);
    });
  }

  function wire() {
    const on = (id, f) => $(id).addEventListener('click', f);
    // Gear: click mutes, right-click or a long press shows more
    document.querySelectorAll('[data-toggle-node]').forEach((e) => {
      e.addEventListener('click', (ev) => { ev.stopPropagation(); closeMenu(); mute(e.dataset.toggleNode); });
      if (e.tagName !== 'BUTTON') e.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); ev.stopPropagation(); mute(e.dataset.toggleNode); } });
    });
    const menu = $('hw-ctx-menu');
    let target = null, mic = null;                       // the part of the live sound (null: a microphone nobody uses), and the microphone if it is one
    const INSTRUMENTS = ['electric', 'acoustic', 'beats'], anyMuted = () => [...INSTRUMENTS, 'vocal', 'vocal2'].filter((id) => liveOf(id).muted), alone = () => [...INSTRUMENTS, 'vocal', 'vocal2'].find((id) => liveOf(id).solo);
    const closeMenu = () => { menu.classList.remove('is-open'); menu.setAttribute('aria-hidden', 'true'); };
    const openMenu = (id, x, y) => {
      if (id === 'wireless') id = ['dji1', 'dji2'].find((m) => gear()[m] && gear()[m].role) || 'dji1';
      mic = gear()[id] ? id : null;
      target = mic ? gear()[mic].role : DESK[id] ? null : id;
      const mixer = id === 'mixer', c = target && !mixer ? liveOf(target) : { muted: false, solo: false };
      $('ctx-head').textContent = DESK[id] ? `${DESK[id]} · ${target ? ROLE[target] : 'NOT IN USE'}` : mixer ? 'MIXER' : `${STEMS[id].name} · ${STEMS[id].channel}`;
      for (const k of ['main', 'second']) $('ctx-' + k).style.display = mic && target !== 'vocal' ? '' : 'none';
      $('ctx-second').textContent = target === 'vocal2' ? 'Stop the second voice' : 'Use as the second voice';
      $('ctx-mute').textContent = mixer ? (anyMuted().length ? 'Unmute everything' : 'Mute the instruments') : c.muted ? 'Unmute track' : 'Mute track';
      $('ctx-solo').textContent = c.solo || mixer ? 'Solo off' : 'Solo track';
      $('ctx-tune').textContent = mixer ? 'Tune…' : mic ? (target ? 'Tune for a singer…' : 'Use it and tune for a singer…') : id === 'beats' ? 'Tune with Hambe' : 'Tune for a guitar…';
      $('ctx-mute').disabled = !target;
      $('ctx-solo').disabled = !target || (mixer && !alone());
      $('ctx-mute').classList.toggle('is-active', c.muted);
      $('ctx-solo').classList.toggle('is-solo-active', c.solo);
      $('ctx-tune').classList.toggle('is-active', !!target && tuningOf() === target);
      menu.classList.add('is-open');
      menu.setAttribute('aria-hidden', 'false');
      menu.style.left = Math.min(innerWidth - menu.offsetWidth - 8, Math.max(8, x)) + 'px';
      menu.style.top = Math.min(innerHeight - menu.offsetHeight - 8, Math.max(8, y)) + 'px';
    };
    document.querySelectorAll('[data-mic], #node-rx').forEach((e) => {
      const go = (ev) => { ev.preventDefault(); ev.stopPropagation(); closeMenu(); if (!S().mics) return toast('The studio is not running.'); if (e.dataset.mic) clickMic(e.dataset.mic); else openDrawer('setup'); };
      e.addEventListener('click', go);
      e.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') go(ev); });
    });
    document.querySelectorAll('[data-ctx-node]').forEach((e) => {
      let hold = 0, held = false;
      e.addEventListener('contextmenu', (ev) => { ev.preventDefault(); openMenu(e.dataset.ctxNode, ev.clientX, ev.clientY); });
      e.addEventListener('touchstart', (ev) => { held = false; const t = ev.touches[0]; hold = setTimeout(() => { held = true; openMenu(e.dataset.ctxNode, t.clientX, t.clientY); }, 500); }, { passive: true });
      e.addEventListener('touchend', (ev) => { clearTimeout(hold); if (held) ev.preventDefault(); });
      e.addEventListener('touchmove', () => clearTimeout(hold), { passive: true });
    });
    const pick = (id, f) => on(id, () => { closeMenu(); f(); });
    pick('ctx-main', () => act(() => sound.useMic('voice', mic), `${DESK[mic]} is the main voice now`));
    pick('ctx-second', () => act(() => sound.useMic('second', target === 'vocal2' ? 'off' : mic), target === 'vocal2' ? 'No second voice' : `${DESK[mic]} is the second voice now`));
    pick('ctx-mute', () => {
      if (target !== 'mixer') return mute(target);
      const muted = anyMuted(), which = muted.length ? muted : INSTRUMENTS;
      act(async () => { for (const id of which) await sound.mute(id, !muted.length); }, muted.length ? 'Everything is on in the live mix' : 'The instruments are muted in the live mix, still recorded on their own tracks');
    });
    pick('ctx-solo', () => {
      const id = target === 'mixer' ? alone() : target, c = liveOf(id);
      act(() => sound.soloLive(id, !c.solo), `${nameOf(id)}: solo ${c.solo ? 'off' : 'on'}`);
    });
    pick('ctx-tune', async () => {
      if (target === 'beats') {                         // a beat has no singer or guitar to fit, only a level: that is Hambe's work
        document.dispatchEvent(new CustomEvent('muse:tune', { detail: { action: 'tune', target } }));
        return act(() => chat.ask('Listen to the inputs while the beats play. Is the level of the drums right in the live mix?'), 'Hambe listens. Let the beats play.');
      }
      if (mic && !target && !(await act(() => sound.useMic('voice', mic)))) return;
      openTune(target === 'mixer' ? 'vocal' : target || 'vocal', mic || target);
    });
    document.addEventListener('click', (e) => { if (!menu.contains(e.target)) closeMenu(); });

    // Right click on a take in the export window
    const takeMenu = $('take-menu'), takes = $('export-takes-list');
    let aimed = null;
    const closeTakeMenu = () => { takeMenu.classList.remove('is-open'); takeMenu.setAttribute('aria-hidden', 'true'); };
    const takeOf = (e) => { const b = e && e.closest('#export-takes-list [data-take]'); return b ? S().takes.find((t) => t.name === b.dataset.take) : null; };
    takes.addEventListener('contextmenu', (e) => {
      aimed = takeOf(e.target);
      if (!aimed) return;
      e.preventDefault();
      closeMenu();
      const at = e.target.closest('[data-take]').getBoundingClientRect(), mouse = e.clientX || e.clientY;       // the menu key has no place
      text($('take-menu-head'), `${aimed.title} · ${aimed.when}`);
      takeMenu.classList.add('is-open');
      takeMenu.setAttribute('aria-hidden', 'false');
      takeMenu.style.left = Math.min(mouse ? e.clientX : at.left + 20, innerWidth - takeMenu.offsetWidth - 8) + 'px';
      takeMenu.style.top = Math.min(mouse ? e.clientY : at.bottom, innerHeight - takeMenu.offsetHeight - 8) + 'px';
      $('take-menu-delete').focus();
    });
    on('take-menu-delete', () => { closeTakeMenu(); askDelete(aimed); });
    on('delete-no', () => $('delete-box').close());
    document.addEventListener('click', (e) => { if (!takeMenu.contains(e.target)) closeTakeMenu(); });
    document.addEventListener('contextmenu', (e) => { if (!e.target.closest('#export-takes-list [data-take]')) closeTakeMenu(); });
    takes.addEventListener('scroll', closeTakeMenu);
    const deleteKey = () => { closeTakeMenu(); askDelete(takeOf(document.activeElement) || chosen()); };

    // The mixer
    on('btn-rec', toggleRecord);
    on('btn-stop', stop);
    on('btn-play', play);
    on('btn-mark', mark);
    on('btn-mixer-menu', () => openDrawer('menu'));
    on('rv-btn-rec', toggleRecord);
    on('rv-btn-stop', stop);
    on('rv-btn-play', play);
    on('rv-btn-mark', mark);
    on('rv-btn-menu', () => openDrawer('menu'));
    on('badge-record', () => show('mixing'));
    on('nav-monitor', () => {
      const next = !S().monitor;
      act(() => sound.setMonitor(next), next ? 'You hear your live sound again' : 'Your live sound is out of the headphones. Recording and the call go on.');
    });
    on('btn-talk-mode', () => {
      const next = !S().talk;
      act(() => sound.setTalkMode(next), next ? 'Talk mode ON — reverb disabled on voice tracks.' : 'Talk mode OFF — voice reverb restored.');
      click(next ? 820 : 500);
    });
    on('mixer-flow-btn', () => { view.flow = !view.flow; draw(); });
    document.querySelectorAll('[data-on-x8]').forEach((b) => b.addEventListener('click', () => toast(b.dataset.onX8 + ': set on the X8 itself. The page cannot change it.')));
    on('rotary-wheel', () => toast('This shows the loudest level of the mix. The input gain is set on the X8 itself.'));

    // The drums
    document.querySelectorAll('[data-drum]').forEach((b) => b.addEventListener('pointerdown', () => { b.classList.add('is-hit'); drum(b.dataset.drum); setTimeout(() => b.classList.remove('is-hit'), 110); }));
    on('beats-play-btn', () => practice(!view.practice));
    on('beats-tap-btn', tap);
    on('beats-power-btn', () => mute('beats'));
    const fader = $('beats-fader'), level = (db) => { db = Math.max(-40, Math.min(0, Math.round(db))); sound.level('beats', db); $('beats-fader-cap').style.bottom = (db + 40) / 40 * 88 + '%'; text($('beats-bpm-pill'), db + ' dB'); };
    let drag = false;
    const slide = (e) => { const b = fader.getBoundingClientRect(); level((1 - (e.clientY - b.top) / b.height) * 40 - 40); };
    fader.onpointerdown = (e) => { drag = true; fader.setPointerCapture(e.pointerId); slide(e); };
    fader.onpointermove = (e) => { if (drag) slide(e); };
    fader.onpointerup = fader.onpointercancel = () => { drag = false; };
    fader.onkeydown = (e) => { const s = { ArrowUp: 1, ArrowDown: -1 }[e.key]; if (s) { e.preventDefault(); level((S().channels.beats.db ?? -40) + s); } };

    // Windows
    document.querySelectorAll('[data-goto]').forEach((b) => b.addEventListener('click', () => { show(b.dataset.goto); click(600); }));
    for (const [id, to] of [['badge-mixer', 'mixing'], ['badge-film', 'recording'], ['badge-mixing', 'spatial'], ['badge-spatial', 'export'], ['badge-export', 'recording']]) on(id, () => show(to));

    // Playing, in the windows 3 to 5
    for (const k of ['mix', 'sp', 'exp']) { on(k + '-play', play); on(k + '-stop', stop); scrubber($('scrubber-track-' + k)); }
    scrubber($('daw-ruler'));
    // Trimming: drag over the tracks to choose a part. A click without dragging moves the red line.
    const tracks = $('daw-lanes');
    let choosing = null;
    tracks.addEventListener('pointerdown', (e) => {
      const lane = e.target.closest('.daw-lane-timeline');
      if (!view.trim || !lane || !remix()) return;
      const b = lane.getBoundingClientRect(), at = (ev) => Math.max(0, Math.min(1, (ev.clientX - b.left) / b.width)) * player().length;
      choosing = { at, x: e.clientX, moved: false };
      view.from = view.to = null;
      tracks.setPointerCapture(e.pointerId);
      draw();
    });
    tracks.addEventListener('pointermove', (e) => {
      if (!choosing || (!choosing.moved && Math.abs(e.clientX - choosing.x) < 5)) return;
      if (!choosing.moved) { choosing.moved = true; view.from = choosing.at({ clientX: choosing.x }); }
      view.to = choosing.at(e);
      draw();
    });
    tracks.addEventListener('pointerup', (e) => { const c = choosing; choosing = null; if (c && !c.moved) act(() => sound.seek(c.at(e))); });
    tracks.addEventListener('pointercancel', () => { choosing = null; view.from = view.to = null; draw(); });
    on('mix-loop', () => { view.loop = !view.loop; draw(); });
    on('mix-rec', () => { show('recording'); toggleRecord(); });
    on('sp-binaural', () => { const r = remix(); if (r && r.space) sound.set3d(!r.space.on); });
    $('sp-el-slider').oninput = (e) => sound.setPlace(view.stem, { el: +e.target.value });
    $('sp-width-slider').oninput = (e) => sound.setPlace(view.stem, { width: +e.target.value });

    // The picture
    on('view-compare', () => { view.compare = !view.compare; view.grid = false; tellCamera({ split: view.compare, grid: false }); draw(); });
    on('view-grid', () => { view.grid = !view.grid; view.compare = false; tellCamera({ grid: view.grid, split: false }); draw(); });
    on('view-full', () => { const f = frames()[0]; if (f) f.requestFullscreen(); });

    // Export
    document.querySelectorAll('.aspect-btn').forEach((b) => b.addEventListener('click', () => { view.aspect = b.dataset.aspect; saveFraming(); draw(); }));
    document.querySelectorAll('[data-fmt]').forEach((b) => b.addEventListener('click', () => { if (b.classList.contains('is-later')) return toast('This take has no picture. Takes that are recorded while the camera is on have one.'); view.format = b.dataset.fmt; draw(); }));
    on('mode-record', () => callMode.getState().on && act(() => callMode.set({ on: false }), 'Call mode is off. The apps hear and see nothing any more.'));
    on('mode-call', () => !callMode.getState().on && act(() => callMode.set({ on: true }), 'Call mode is on. Choose "Muse Room" as the microphone in your app.'));
    on('call-talk', () => act(() => callMode.set({ sound: 'talk' }), 'The others hear your voice only, without reverb'));
    on('call-perform', () => act(() => callMode.set({ sound: 'perform' }), 'The others hear the whole mix'));
    $('call-delay').oninput = () => { text($('call-delay-out'), $('call-delay').value + ' ms'); callMode.setDelay(+$('call-delay').value); };
    $('delay-slider').oninput = () => { text($('delay-out'), $('delay-slider').value + ' ms'); tellClock(); };
    $('delay-slider').onchange = () => { const t = chosen(); if (t) act(async () => { await camera.setDelay(t.name, +$('delay-slider').value); await sound.refresh(); }); };
    document.querySelectorAll('[data-ver]').forEach((b) => b.addEventListener('click', () => { view.version = b.dataset.ver; draw(); }));
    document.querySelectorAll('[data-later]').forEach((b) => b.addEventListener('click', () => toast(b.dataset.later)));
    on('btn-run-bounce', exportFile);
    const crop = $('crop-guide-frame');
    let move = null;
    crop.onpointerdown = (e) => { move = { x: e.clientX, from: view.cropX }; crop.classList.add('is-dragging'); crop.setPointerCapture(e.pointerId); };
    crop.onpointermove = (e) => { if (move) { view.cropX = Math.max(CROP / 2, Math.min(100 - CROP / 2, move.from + (e.clientX - move.x) / $('export-preview-box').clientWidth * 100)); drawExport(); } };
    crop.onpointerup = crop.onpointercancel = () => { if (move) { move = null; crop.classList.remove('is-dragging'); saveFraming(); } };
    crop.ondblclick = () => { view.cropX = 50; saveFraming(); draw(); };

    // Drawers and chat
    document.querySelectorAll('[data-open-drawer]').forEach((b) => b.addEventListener('click', () => (view.drawer === b.dataset.openDrawer ? closeDrawer() : openDrawer(b.dataset.openDrawer))));
    on('drawer-close', closeDrawer);
    on('drawer-backdrop', (e) => { if (e.target === $('drawer-backdrop')) closeDrawer(); });
    $('chat-form').addEventListener('submit', async (e) => { e.preventDefault(); const i = $('chat-input'), words = i.value; if (!$('chat-send').disabled && await ask(words) && i.value === words) i.value = ''; });
    const open = (yes) => { $('chat-sidebar').classList.toggle('is-open', yes); $('mobile-chat-backdrop').classList.toggle('is-open', yes); $('mobile-chat-fab').setAttribute('aria-expanded', yes); };
    on('mobile-chat-fab', () => open(!$('chat-sidebar').classList.contains('is-open')));
    on('mobile-chat-close', () => open(false));
    on('mobile-chat-backdrop', () => open(false));

    // The curtain at the start
    const splash = $('curtain-splash'), rise = () => splash.classList.add('is-risen');
    if (new URLSearchParams(location.search).has('nointro')) { splash.style.transition = 'none'; rise(); void splash.offsetWidth; splash.style.transition = ''; }
    else setTimeout(rise, 1350);
    splash.addEventListener('click', rise);
    on('app-logo-btn', () => { show('recording'); splash.classList.remove('is-risen'); setTimeout(rise, 1350); });

    addEventListener('resize', draw);
    addEventListener('hashchange', () => { const v = location.hash.slice(1); if (VIEWS.includes(v) && v !== view.active) show(v); });
    addEventListener('keydown', (e) => {
      if ($('delete-box').open) return;                       // R must not record behind the question
      if (e.key === 'Escape') { closeMenu(); closeTakeMenu(); closeDrawer(); view.from = view.to = null; draw(); if (document.activeElement) document.activeElement.blur(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || e.defaultPrevented) return;           // Ctrl+R reloads the page, it must not record
      const at = document.activeElement;
      if (at && (at.matches('input, select, textarea') || (e.key === ' ' && at.matches('button, a, [role=button], [role=slider]')))) return;
      const key = { 1: () => mute('vocal'), 2: () => mute('electric'), 3: () => mute('acoustic'), 4: () => mute('beats'), f: () => show(view.active === 'film' ? 'recording' : 'film'), r: toggleRecord, s: stop, m: mark, ' ': play, delete: view.trim && remix() && view.active === 'mixing' && chosenPart() ? removePart : view.active === 'export' && !view.drawer ? deleteKey : null }[e.key.toLowerCase()];
      if (key) { e.preventDefault(); key(); }
    });
  }

  build();
  wire();
  for (const m of [sound, camera, light, chat, callMode, remote]) m.start();
  let naming = false;
  remote.subscribe((r) => {
    const news = remote.news();
    if (news) { toast(news); sound.refresh(); }
    if (r.available && r.name !== view.name && !naming && !document.hidden) { naming = true; remote.setName(view.name).catch(() => {}).finally(() => { naming = false; }); }
    draw();
  });
  sound.subscribe(() => { loop(); draw(); });
  for (const m of [camera, light, chat, callMode]) m.subscribe(draw);
  animate();
})();
