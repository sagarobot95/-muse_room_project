/* Recording, takes, playback, remix, 3D sound and live levels.
   The studio has its own names and directions. They are translated here and nowhere else: the page says electric and beats, the studio marshall and drums;
   on the page an angle to the right is positive, in the studio (spatial.py) an angle to the left. */
(() => {
  'use strict';
  const TO = { vocal: 'voice', vocal2: 'voice2', electric: 'marshall', acoustic: 'acoustic', beats: 'drums' };
  const IDS = Object.keys(TO), GEAR = IDS.filter((i) => i !== 'vocal2');       // the second voice is a track, but has no place of its own on the desk
  const MICS = { sm7db: 'SM7dB', dji1: 'DJI 1', dji2: 'DJI 2' };
  const INPUTS = { vocal: ['voice'], electric: ['marshall'], acoustic: ['acousticL', 'acousticR'], beats: ['drumsL', 'drumsR'] };
  const OFF = -160;                                     // an input that is switched off on the X8 sends exact silence
  const turn = (az) => (az === 0 ? 0 : -az === -180 ? 180 : -az);
  const add = (a, b) => 20 * Math.log10(10 ** (a / 20) + 10 ** (b / 20));

  let raw = {}, heard = 0, solo = null, fast = false, quick = 0, going = false;
  try { solo = JSON.parse(sessionStorage.museSolo || 'null'); } catch { /* none */ }
  const soundAt = {};                                   // a transmitter that is on may send exact silence for a moment, between words
  const sends = (mic, db) => { if (db > OFF) soundAt[mic] = performance.now(); return db > OFF || (mic !== 'sm7db' && performance.now() - (soundAt[mic] ?? -1e9) < 3000); };
  const keepSolo = (s) => { solo = s; sessionStorage.museSolo = JSON.stringify(s); };

  const translate = () => {
    const L = raw.levels || {}, level = (k) => L[k] ?? -200, mix = raw.mix || {}, channels = {};
    const m = { voice: 'sm7db', voice2: 'off', voice2_level: 0, dji: 0, muted: {}, ...raw.mics };
    for (const id of GEAR) {
      const db = Math.max(...INPUTS[id].map(level));
      const dji = id === 'vocal' && m.voice !== 'sm7db' ? +m.voice.slice(-1) : 0;
      const plugged = id === 'beats' ? !!raw.ep133 : dji ? m.dji >= dji : !!raw.x8, live = plugged && (id === 'beats' || (dji ? sends(m.voice, db) : db > OFF));
      channels[id] = {
        online: live, mic: id === 'vocal' ? m.voice : null,
        why: live ? '' : dji ? MICS[m.voice] + (plugged ? ' OFF OR MUTED' : ' NOT CONNECTED') : id === 'beats' ? 'EP-133 NOT CONNECTED' : raw.x8 ? 'OFF ON THE X8' : 'X8 NOT CONNECTED', levelDb: db,
        muted: id === 'vocal' ? !!m.muted.voice : mix[TO[id]] === false, solo: raw.solo === TO[id], db: id === 'vocal' ? null : mix[TO[id] + '_level'] ?? null,
      };
    }
    // Every microphone on the desk: whose voice it is ('vocal', 'vocal2' or null), and whether it can be heard.
    const gear = Object.fromEntries(Object.keys(MICS).map((mic) => {
      const db = level(mic), dji = mic === 'sm7db' ? 0 : +mic.slice(-1), plugged = dji ? m.dji >= dji : !!raw.x8, role = m.voice === mic ? 'vocal' : m.voice2 === mic ? 'vocal2' : null, on = plugged && sends(mic, db);
      return [mic, { role, plugged, online: on, levelDb: db, muted: !!role && !!m.muted[TO[role]], solo: !!role && raw.solo === TO[role],
        why: !plugged ? (dji ? 'NOT CONNECTED' : 'X8 NOT CONNECTED') : on ? '' : dji ? 'OFF OR MUTED ON THE TRANSMITTER' : 'OFF ON THE X8' }];
    }));
    const p = raw.player, r = p && p.remix, u = raw.tune, mine = (slot) => IDS.find((i) => TO[i] === slot);
    const tune = u && { ...u, slot: u.slot ? mine(u.slot) : null, used: Object.fromEntries(Object.entries(u.used).map(([s, i]) => [mine(s), i])),
      saved: Object.fromEntries(['vocal', 'vocal2', 'electric', 'acoustic'].map((i) => [i, u.saved[i === 'vocal2' ? 'voice' : TO[i]]])) };
    return {
      devices: { x8: !!raw.x8, ep133: !!raw.ep133, vocal_chain: !!raw.vocal_chain, band_chain: !!raw.band_chain, headphones: !!raw.headphones, dji: m.dji },
      mics: { gear, voice: m.voice, second: m.voice2, secondDb: m.voice2_level, dji: m.dji, mono: !!m.mono, matched: m.matched || '', note: m.note || '', matching: m.matching || null, error: m.error || '',
        db: { sm7db: level('sm7db'), dji1: level('dji1'), dji2: level('dji2') } },
      tune, talk: !!raw.talk, monitor: raw.monitor !== false, making: raw.making ?? null, testing: !!raw.testing, channels, take: raw.take || { state: 'idle' },
      levels: { ch3: level('voice'), ch4: level('marshall'), ch5: level('acousticL'), ch6: level('acousticR'), dl: level('drumsL'), dr: level('drumsR'),
        left: [level('vocalL'), level('vocal2L'), level('bandL')].reduce(add), right: [level('vocalR'), level('vocal2R'), level('bandR')].reduce(add), mix: level('mix'), voice2: level('voice2') },
      takes: (raw.takes || []).map((t) => {
        const m = /^(\d+-\d+-\d+)_(\d\d)(\d\d)\d\d_(.*)$/.exec(t.name), q = (t.length || '').split(':').map(Number);
        return { name: t.name, title: m ? m[4] : t.name, when: m ? `${m[1].slice(5)} ${m[2]}:${m[3]}` : '', seconds: q.length === 2 ? q[0] * 60 + q[1] : 0, problems: t.problems, playable: t.playable,
          remixable: t.remixable, in3d: t.in_3d, markers: t.markers || [], framing: t.framing, video: !!t.video, bytes: t.bytes || 0, delay: t.delay || 0 };
      }),
      player: p ? { name: p.name, playing: p.playing, position: p.position, length: p.length, at: heard, remix: r ? remix(r) : null } : null,
    };
  };

  const remix = (r) => {
    const s = r.settings && MUSE.merge(r.settings, sendMix.fresh() || {});
    const out = { work: r.work, ready: r.ready && !!s, failed: r.failed, same: r.same, saved: r.saved, canLift: r.can_lift, stems: {}, space: null };
    if (!out.ready) return out;
    Object.assign(out, { hearOriginal: !!s.hear_original, voiceNow: s.voice_now, lift: s.lift || 0, cuts: [], fade_in: 0, fade_out: 0, ...s.edit });
    for (const id of IDS) if (s[TO[id]]) out.stems[id] = { ...s[TO[id]], tone: (s.tone || {})[TO[id]] || null };
    if (s.space) {
      out.space = { on: s.space.on };
      for (const id of IDS) if (s.space[TO[id]]) out.space[id] = { ...s.space[TO[id]], az: turn(s.space[TO[id]].az) };
    }
    // Solo is made of switches: it is over when the remix or the switches are no longer as solo left them.
    if (solo && (solo.work !== r.work || Object.keys(out.stems).some((i) => out.stems[i].on !== (i === solo.id)))) keepSolo(null);
    out.solo = solo ? solo.id : null;
    return out;
  };

  const base = MUSE.module({
    name: 'sound',
    state: { available: false, devices: {}, channels: Object.fromEntries(GEAR.map((i) => [i, { online: false, why: '', levelDb: -200, muted: false, solo: false, db: null }])),
      take: { state: 'idle' }, takes: [], player: null, levels: {} },
    load: () => MUSE.call('sound/state'),
    take: (a) => { raw = { ...raw, ...a }; heard = performance.now(); return translate(); },
    pace: () => 1000,
  });
  const sendMix = MUSE.throttle((settings) => base.change('sound/remix/set', { settings }), (e) => { MUSE.failed(e); base.refresh(); });
  const sendLevel = {};
  const mixSet = (settings) => { sendMix(settings); base.set(translate()); };
  const instead = (path, body) => { sendMix.forget(); return base.change(path, body); };       // changes everything at once

  const meters = async () => {                          // levels, time and position, between the full answers
    if (!going) return;
    if (fast && base.isAvailable() && !document.hidden) await quickLook();
    quick = setTimeout(meters, 120);
  };
  const quickLook = async () => {
    const before = raw;
    try {
      const a = await MUSE.call('sound/meters');
      if (before === raw) { raw = { ...raw, ...a }; heard = performance.now(); base.set(translate()); }
    } catch { /* the full question notices when the studio is gone */ }
  };

  const waves = {};
  MUSE.sound = {
    ...base,
    ids: IDS,
    micNames: MICS,
    start() { base.start(); going = true; clearTimeout(quick); meters(); },
    stop() { base.stop(); going = false; clearTimeout(quick); },
    /** Ask for levels about eight times a second. Only while a window shows them. */
    follow(on) { fast = on; },

    // the take
    record: (name) => base.change('sound/record', { name }),
    stopRecording: () => base.change('sound/stop'),
    mark: () => base.change('sound/marker'),
    remove: (name) => base.change('sound/delete', { name }),

    // the live mix, heard and recorded from now on
    mute: (id, muted) => base.change('sound/channel', { id: TO[id], muted }),
    soloLive: (id, on) => base.change('sound/channel', { id: TO[id], solo: on }),
    level(id, db) {
      sendLevel[id] = sendLevel[id] || MUSE.throttle((p) => base.change('sound/channel', { id: TO[id], ...p }), MUSE.failed);
      sendLevel[id]({ db });
    },

    // the microphones: the voice, and a second voice or 'off'
    useMic: (which, mic) => base.change('sound/mics', { [which === 'second' ? 'voice2' : 'voice']: mic }),
    matchMic: () => base.change('sound/mics/match'),
    /** Talk mode: disables reverb on the voice tracks (voice & voice2). */
    setTalkMode: (on) => base.change('sound/talk', { on: !!on }),
    /** The live sound in the headphones. Off: takes, the call's microphone, played takes and other apps go on. */
    setMonitor: (on) => base.change('sound/monitor', { on: !!on }),

    // tune mode: singers and guitars. state.tune = { stage: idle | listening | working | ready | failed, slot, phase, phase_left, notes, sliders, playing, busy, error, saved, used }
    tune: {
      start: (id) => base.change('sound/tune/start', { slot: TO[id] }),
      again: (id, preset) => base.change('sound/tune/again', { slot: TO[id], id: preset }),
      cancel: () => base.change('sound/tune/cancel'),
      hear: (which) => base.change('sound/tune/hear', { which }),
      adjust: (what, db) => { (sendLevel['tune' + what] = sendLevel['tune' + what] || MUSE.throttle((b) => base.change('sound/tune/adjust', b), MUSE.failed))({ [what]: db }); },
      save: (name, replace) => base.change('sound/tune/save', { name, replace }),
      use: (id, preset) => base.change('sound/tune/use', { slot: TO[id], id: preset }),
      remove: (id, preset) => base.change('sound/tune/delete', { slot: TO[id], id: preset }),
    },

    // listening
    open: (t) => instead(t.remixable ? 'sound/remix' : 'sound/play', { name: t.name }),
    play: (at) => base.change('sound/play', at === undefined ? {} : { at }),
    pause: () => base.change('sound/pause'),
    seek: (at) => base.change('sound/seek', { at }),
    close: () => base.change('sound/stop_play'),

    // the remix
    setStem: (id, patch) => mixSet({ [TO[id]]: patch }),
    setTone: (id, patch) => mixSet({ tone: { [TO[id]]: patch } }),
    setPlace: (id, patch) => mixSet({ space: { [TO[id]]: patch.az === undefined ? patch : { ...patch, az: turn(patch.az) } } }),
    set3d: (on) => mixSet({ space: { on } }),
    setLift: (lift) => mixSet({ lift }),
    /** Trims, cuts and fades: { cuts: [[from, to], ...], fade_in, fade_out }, in seconds of the take. The studio sorts and joins the cuts, or refuses. */
    setEdit: (edit) => base.change('sound/remix/set', { settings: { edit } }),
    hearOriginal: (on) => mixSet({ hear_original: on }),
    useVoiceNow: (on) => mixSet({ voice_now: on }),
    solo(id) {
      const r = base.getState().player.remix, ids = Object.keys(r.stems);
      if (r.solo === id) {
        const before = solo.before;
        keepSolo(null);
        return mixSet(Object.fromEntries(ids.map((i) => [TO[i], { on: before[i] }])));
      }
      keepSolo({ id, work: r.work, before: solo ? solo.before : Object.fromEntries(ids.map((i) => [i, r.stems[i].on])) });
      mixSet(Object.fromEntries(ids.map((i) => [TO[i], { on: i === id }])));
    },
    resetRemix: () => { keepSolo(null); return instead('sound/remix/set', { reset: true }); },
    saveRemix: () => base.change('sound/remix/save'),

    /** 600 heights between 0 and 1: of a whole take, or of one instrument in the open remix. */
    wave: (name) => waves[name] ??= MUSE.call('sound/wave/' + name).catch(() => { delete waves[name]; return []; }),
    stemWave: (work, id) => waves[work + id] ??= MUSE.call('sound/stem/' + TO[id]).catch(() => { delete waves[work + id]; return []; }),
    /** Makes the file, which can take minutes for a video: the studio says "making" until it is there. Returns { file, size, url }. */
    async prepare(name, version, format) {
      let d, lost = 0;
      do {
        try { d = await MUSE.call(`sound/prepare/${name}/${version}/${format}`); lost = 0; } catch (e) {
          if (e.code !== 'offline' || ++lost > 3) throw e;             // one late answer is no reason to give up
          d = { making: 0 };
        }
        if (!d.file) await new Promise((r) => setTimeout(r, 300));
      } while (!d.file);
      return { ...d, url: `/api/sound/file/${name}/${version}/${format}` };
    },
  };
})();
