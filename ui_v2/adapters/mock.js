/* The pretend studio for ?mock=1: answers like ui_server.py, from memory. For trying out the page without any device. */
(() => {
  'use strict';
  if (!MUSE.mock) return;
  const t0 = performance.now(), now = () => (performance.now() - t0) / 1000, copy = (x) => JSON.parse(JSON.stringify(x));
  const refuse = (text) => { throw Object.assign(new Error(text), { code: 'refused' }); };
  const flat = { low: 0, mid: 0, high: 0 };
  const take = (name, length, more) => ({ name, length, problems: [], playable: true, remixable: true, in_3d: false, markers: [], framing: null, ...more });
  const S = {
    take: { state: 'idle' }, begun: 0, solo: null, before: null,
    mix: { marshall: true, acoustic: true, drums: true, marshall_level: -14, acoustic_level: 6, drums_level: -17 },
    takes: [take('2026-12-26_190500_full', '2:04.0', { markers: [21, 64.5], in_3d: true, video: true, delay: 80 }), take('2026-12-26_185800_chorus', '1:15.0', { video: true }), take('2026-12-26_184200_main', '1:32.0', { markers: [30] }),
      take('2026-12-26_181200_warmup', '1:24.0', { remixable: false }), take('2026-12-25_212000_bridge', '1:48.0', { problems: ['2 dropouts'] }), take('2026-12-24_222806_cover', '1:30.0')],
    mics: { voice: 'sm7db', voice2: 'off', voice2_level: 0, dji: 2, mono: false, muted: { voice: false, voice2: false }, matched: '', note: '', matching: null, error: '' },
    talk: false,
    monitor: true,
    tune: { stage: 'idle', used: { voice: '', voice2: '', acoustic: '', marshall: '' }, saved: { voice: [{ id: 'asha', name: 'Asha', made: '2026-12-20', mic: 'dji', again: true }], acoustic: [], marshall: [] } },
    player: null,
    light: { configured: true, key: { connected: true, on: true, brightness: 80, kelvin: 4300 }, bg: [
      { id: 'wall', name: 'Wall Lamps', connected: true, on: true, brightness: 45, kelvin: 3200, mixed: false }, { id: 'ceiling', name: 'Ceiling Lights', connected: true, on: false, brightness: 100, kelvin: 4500, mixed: false }] },
    camera: { connected: true, look: { lut: 'Kodak Gold 200', strength: 100, exposure: 0, contrast: 0, highlights: 0, shadows: 0, fade: 0, saturation: 0, warmth: 0 },
      luts: ['Eterna', 'EternaLeg', 'NeutralLeg', 'Neutral', 'VisionTealLeg', 'VisionTeal', 'Fuji Acros', 'Fuji Classic Chrome', 'Fuji Provia', 'Fuji Velvia', 'Kodak Ektar 100', 'Kodak Gold 200', 'Kodak Portra 400', 'Kodak Vision3 500T'] },
    call: { on: false, sound: 'talk', source: 'camera', delay: 150, mic: true, camera: { running: true, driver: true, picture: true, problem: '' } },
    remote: { running: true, connected: true, paired: true, pairing: false, battery: 90, trouble: '', name: '', said: { id: 3, text: 'Remote: mark', ok: true } },
    chat: { status: 'ready', busy: '', messages: [{ id: 1, who: 'you', text: 'light a bit warmer' },
      { id: 2, who: 'hambe', text: 'x', parts: [{ by: 'Lighting assistant', text: 'The key light is at 4300 K now.' }], did: ['Key light 4800 K → 4300 K'], undo: true },
      { id: 3, who: 'hambe', text: 'The drums are loud against the voice.', did: [], proposal: 'Live sound: drums at -20 dB' }] },
  };
  const START = () => ({ voice: { on: true, db: 0 }, voice2: { on: true, db: 0 }, marshall: { on: true, db: 0 }, acoustic: { on: true, db: 0 }, drums: { on: true, db: 0 }, lift: 5, hear_original: false, voice_now: false, edit: { cuts: [], fade_in: 0, fade_out: 0 },
    tone: { voice: { ...flat }, voice2: { ...flat }, marshall: { ...flat }, acoustic: { ...flat }, drums: { ...flat } },
    space: { on: true, voice: { az: 0, width: 30, el: 0 }, voice2: { az: -18, width: 30, el: 0 }, acoustic: { az: 35, width: 30, el: 0 }, marshall: { az: -35, width: 0, el: 0 }, drums: { az: 180, width: 130, el: 0 } } });
  const seconds = (t) => t.length.split(':').reduce((a, b) => a * 60 + +b, 0);
  const where = () => { const p = S.player; return p.playing ? Math.min(p.length, p.at + now() - p.since) : p.at; };
  const wave = (seed) => Array.from({ length: 600 }, (_, i) => Math.round(Math.abs(Math.sin((i * 0.42 + seed) * 1.13) * Math.cos(i * 0.17 + seed)) * (0.35 + 0.6 * Math.abs(Math.sin(i / 47 + seed))) * 1000) / 1000);
  const fast = () => {
    const t = now(), on = S.mix, w = (a, b, k) => a + b * Math.abs(Math.sin(t * k)), p = S.player;
    const L = { voice: w(-34, 20, 4.1), marshall: w(-38, 18, 3.3), acousticL: w(-40, 20, 5.2), acousticR: w(-40, 19, 4.7), drumsL: w(-44, 26, 8), drumsR: w(-44, 25, 8) };
    Object.assign(L, { sm7db: L.voice, dji1: w(-38, 16, 2.9), dji2: w(-40, 16, 3.7), vocal2L: -200, vocal2R: -200 });
    Object.assign(L, { vocalL: L.voice - 2, vocalR: L.voice - 2, bandL: on.marshall ? L.marshall : L.acousticL - 6, bandR: on.drums ? L.drumsR : L.acousticR - 6 });
    L.mix = Math.max(L.vocalL, L.bandL) + 3;
    if (p && p.playing && where() >= p.length - 0.05) Object.assign(p, { playing: false, at: 0 });
    return copy({ take: S.take.state === 'recording' ? { ...S.take, seconds: Math.floor(t - S.begun) } : S.take, levels: L,
      player: p && { name: p.name, length: p.length, position: where(), playing: p.playing, remix: p.remix && { ready: now() > p.remix.from, failed: false, same: true, work: p.remix.work, saved: p.remix.saved, can_lift: true, settings: now() > p.remix.from ? p.remix.settings : null } } });
  };
  const sound = () => ({ ...fast(), ...copy({ takes: S.takes, mix: S.mix, solo: S.solo, mics: S.mics, tune: S.tune, talk: S.talk, monitor: S.monitor }), x8: true, ep133: true, vocal_chain: true, band_chain: true, headphones: true, testing: false });
  const open = (b, remix) => {
    const t = S.takes.find((x) => x.name === b.name) || refuse('There is no finished take with that name.');
    S.player = { name: t.name, length: seconds(t), at: 0, since: 0, playing: false, remix: remix && { work: 'w' + now(), from: now() + 0.6, settings: START(), saved: null } };
  };
  const KIND = { voice: 'voice', voice2: 'voice', acoustic: 'acoustic', marshall: 'marshall' };
  const post = {
    'sound/record': (b) => { S.player = null; S.begun = now(); S.take = { state: 'recording', notes: [], picture: true, marks: 0, take: `2026-12-26_200000_${b.name || 'take'}` }; },
    'sound/stop': () => { if (S.take.state !== 'recording') refuse('Nothing is being recorded.'); const s = now() - S.begun; S.takes.unshift(take(S.take.take, `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`)); S.takes[0].video = true; S.take = { state: 'idle' }; },
    'sound/marker': () => { if (S.take.state !== 'recording') refuse('Marks can be set while a take is recorded.'); S.take.marks++; },
    'sound/channel': (b) => {
      if (b.id === 'voice2' && b.db !== undefined) { S.mics.voice2_level = b.db; return; }
      const on = () => ({ marshall: S.mix.marshall, acoustic: S.mix.acoustic, drums: S.mix.drums, voice: !S.mics.muted.voice, ...(S.mics.voice2 === 'off' ? {} : { voice2: !S.mics.muted.voice2 }) });
      const put = (k, v) => { if (k.startsWith('voice')) S.mics.muted[k] = !v; else S.mix[k] = v; };
      if (b.solo === true) { S.before = S.before || on(); S.solo = b.id; for (const k in on()) put(k, k === b.id); }
      if (b.solo === false && S.before) { for (const k in S.before) put(k, S.before[k]); S.solo = S.before = null; }
      if (b.muted !== undefined) { put(b.id, !b.muted); S.solo = S.before = null; }
      if (b.db !== undefined) S.mix[b.id + '_level'] = b.db;
    },
    'sound/tune/start': (b) => {
      const T = S.tune, set = (after, o) => setTimeout(() => { if (T.run === run) Object.assign(T, o); }, after), run = T.run = now();
      Object.assign(T, { stage: 'listening', slot: b.slot, kind: KIND[b.slot], name: '', error: '', phase: 'silence', phase_left: 1, left: 3 });
      set(700, { phase: 'normal', phase_left: 20 });
      set(1400, { phase: 'loud', phase_left: 10 });
      set(2100, { stage: 'working' });
      set(2800, { stage: 'ready', playing: null, busy: false, notes: ['Less low end: 4 dB.', 'As loud as you.'], sliders: { warmth: 0, clarity: 0, ...(KIND[b.slot] === 'voice' ? { reverb: 0 } : {}), level: 0 } });
    },
    'sound/tune/again': (b) => { post['sound/tune/start'](b); S.tune.name = S.tune.saved[KIND[b.slot]].find((p) => p.id === b.id).name; },
    'sound/tune/cancel': () => { S.tune.stage = 'idle'; S.tune.run = 0; },
    'sound/tune/hear': (b) => { S.tune.playing = b.which === 'off' ? null : b.which; },
    'sound/tune/adjust': (b) => Object.assign(S.tune.sliders, b),
    'sound/tune/save': (b) => {
      const T = S.tune, list = T.saved[T.kind], id = b.name.toLowerCase();
      if (list.some((p) => p.id === id) && !b.replace) refuse(`There is a tuning called ${b.name} already.`);
      T.saved[T.kind] = [...list.filter((p) => p.id !== id), { id, name: b.name, made: '2026-12-26', again: true }];
      T.used[T.slot] = id;
      T.stage = 'idle';
    },
    'sound/tune/use': (b) => { S.tune.used[b.slot] = b.id; },
    'sound/tune/delete': (b) => { const T = S.tune, k = KIND[b.slot]; T.saved[k] = T.saved[k].filter((p) => p.id !== b.id); for (const s in T.used) if (KIND[s] === k && T.used[s] === b.id) T.used[s] = ''; },
    'sound/mics': (b) => {
      const m = S.mics, before = { ...m };
      Object.assign(m, b);
      if (m.voice !== before.voice || m.voice2 !== before.voice2) m.muted = { voice: false, voice2: false };
      if (m.voice === m.voice2) { if (b.voice) m.voice2 = before.voice; else if (before.voice2 === 'off') { Object.assign(m, before); refuse('That is the main voice already.'); } else m.voice = before.voice2; }
    },
    'sound/mics/match': () => { S.mics.matching = { left: 2 }; setTimeout(() => Object.assign(S.mics, { matching: null, matched: '2026-12-26 20:10', note: 'Matched to the SM7dB, sung at the same time. Tone differed by 3.4 dB on average, now 0.6 dB. Level +8.0 dB.' }), 1500); },
    'sound/talk': (b) => { S.talk = !!b.on; },
    'sound/monitor': (b) => { S.monitor = !!b.on; },
    'sound/remix': (b) => open(b, true),
    'sound/play': (b) => { if (b.name) open(b, false); const p = S.player || refuse('Choose a take first.'); p.at = b.at ?? where(); p.since = now(); p.playing = true; },
    'sound/pause': () => { const p = S.player; if (p) { p.at = where(); p.playing = false; } },
    'sound/seek': (b) => { const p = S.player || refuse('Choose a take first.'); p.at = b.at; p.since = now(); },
    'sound/stop_play': () => { S.player = null; },
    'sound/delete': (b) => { if (S.player && S.player.name === b.name) S.player = null; S.takes = S.takes.filter((t) => t.name !== b.name); },
    'sound/remix/set': (b) => { const r = (S.player && S.player.remix) || refuse('The remix is not ready yet.'); r.settings = b.reset ? START() : MUSE.merge(r.settings, b.settings);
      const L = S.player.length, out = [];              // as edit.py: sorted, joined, inside the take
      for (const [x, y] of r.settings.edit.cuts.map(([x, y]) => [Math.max(0, x), Math.min(L, y)]).filter(([x, y]) => y - x >= 0.05).sort((x, y) => x[0] - y[0])) {
        if (out.length && x - out.at(-1)[1] < 0.05) out.at(-1)[1] = Math.max(out.at(-1)[1], y); else out.push([x, y]);
      }
      if (L - out.reduce((n, [x, y]) => n + y - x, 0) < 1) { r.settings.edit.cuts = []; refuse('At least one second must remain.'); }
      r.settings.edit.cuts = out; },
    'sound/remix/save': () => { const p = S.player; p.remix.saved = p.name + '-mix1'; S.takes.unshift(take(p.remix.saved, S.takes.find((t) => t.name === p.name).length, { remixable: true, in_3d: true, video: S.takes.find((t) => t.name === p.name).video })); },
    'camera/look': (b) => Object.assign(S.camera.look, b),
    'camera/framing': (b) => { const t = S.takes.find((x) => x.name === b.take); if (t) t.framing = { aspect: b.aspect, cropX: b.cropX }; },
    'camera/delay': (b) => { S.takes.find((x) => x.name === b.take).delay = b.ms; },
    'call/set': (b) => Object.assign(S.call, b),
    'remote/pair': (b) => { S.remote.pairing = !!b.on; if (b.on) Object.assign(S.remote, { paired: false, connected: false, battery: null }); },
    'remote/name': (b) => { S.remote.name = b.name; },
    'remote/pretend': (b) => { S.remote.said = { id: S.remote.said.id + 1, text: b.text, ok: true }; },
    'light/key': (b) => Object.assign(S.light.key, b),
    'light/bg': ({ id, ...b }) => Object.assign(S.light.bg.find((g) => g.id === id), b),
    'chat/ask': (b) => { const m = S.chat.messages; m.push({ id: m.length + 1, who: 'you', text: b.text }); S.chat.status = 'thinking'; setTimeout(() => { m.push({ id: m.length + 1, who: 'hambe', text: 'This is the pretend studio, so nobody is listening.', did: [] }); S.chat.status = 'ready'; }, 1500); },
    'chat/undo': (b) => { S.chat.messages.find((m) => m.id === b.id).undo = false; },
    'chat/apply': (b) => { const m = S.chat.messages.find((x) => x.id === b.id); m.proposal += ' (done)'; S.mix.drums_level = -20; },
  };
  const answer = { sound, camera: () => copy(S.camera), light: () => copy(S.light), chat: () => copy(S.chat), call: () => copy(S.call), remote: () => copy(S.remote) };

  MUSE.pretend = async (path, body) => {
    await new Promise((r) => setTimeout(r, 15));
    const domain = path.split('/')[0];
    if (body) { (post[path] || (() => refuse('Unknown request.')))(copy(body)); return answer[domain](); }
    if (path === 'sound/meters') return fast();
    if (path.startsWith('sound/wave/')) return wave(path.length + path.charCodeAt(path.length - 3));
    if (path.startsWith('sound/stem/')) return wave(path.charCodeAt(11));
    if (path.startsWith('sound/prepare/')) refuse('This is the pretend studio: there is no sound to export.');
    return answer[domain]();
  };
})();
