/* The camera picture: its look (LUT and picture controls) and its framing. The live picture is a page of camera.py on its own port, which draws the look
   on the graphics card; it is only loaded while somebody looks at it, because the Cam Link is only read while it is watched. */
(() => {
  'use strict';
  const ORIGIN = `http://${location.hostname}:8771`;
  const OLD = /[\s_-]*(legacy|leg)\b/i;                 // made for S-Log2 of the a7C; the twin without it is for newer cameras
  const nice = (n) => n.replace(OLD, '').replace(/([a-z])([A-Z])/g, '$1 $2').trim();

  /* The five switches of the design, each with a look that is really there. */
  const PRESETS = [
    { id: 'natural', label: 'NATURAL', lut: 'Neutral' },
    { id: 'warm', label: 'WARM FILM', lut: 'Kodak Gold 200' },
    { id: 'noir', label: 'NOIR B&W', lut: 'Fuji Acros' },
    { id: 'teal-orange', label: 'TEAL & ORANGE', lut: 'Vision Teal' },
    { id: 'vintage16', label: 'VINTAGE 16MM', lut: 'Kodak Vision3 500T' },
  ];
  const CONTROLS = {
    strength: ['LOOK STRENGTH', 0, 100, 1], exposure: ['EXPOSURE', -2, 2, 0.1], contrast: ['CONTRAST', -100, 100, 1], highlights: ['HIGHLIGHTS', -100, 100, 1],
    shadows: ['SHADOWS', -100, 100, 1], fade: ['FADED BLACKS', 0, 100, 1], saturation: ['SATURATION', -100, 100, 1], warmth: ['WARMTH', -100, 100, 1],
  };

  const base = MUSE.module({
    name: 'camera',
    state: { available: false, running: false, connected: false, source: null, lines: 1080, look: null, luts: [] },
    load: () => MUSE.call('camera/state'),
    take: (a) => ({ look: { ...a.look, ...(send.fresh() || {}) }, luts: a.luts, connected: !!a.connected, source: a.source, lines: a.lines || 1080 }),
    pace: () => 1500,
  });
  const send = MUSE.throttle((p) => base.change('camera/look', p), (e) => { MUSE.failed(e); base.refresh(); });

  /** The looks for this camera: of two versions only the one for S-Log2. */
  const looks = () => {
    const all = base.getState().luts;
    return all.filter((n) => OLD.test(n) || !all.some((m) => m !== n && nice(m) === nice(n))).map((n) => ({ lut: n, label: nice(n) }));
  };
  const film = (prefix) => looks().filter((l) => l.label.startsWith(prefix + ' ')).map((l) => ({ ...l, label: l.label.slice(prefix.length + 1) }));

  let watch = 0;
  const alive = async () => {                             // camera.py is a program of its own: is it there?
    let running = MUSE.mock;
    if (!running) try { await fetch(ORIGIN + '/ready', { mode: 'no-cors', cache: 'no-store' }); running = true; } catch { /* not running */ }
    if (running !== base.getState().running) base.set({ running });
    watch = setTimeout(alive, document.hidden ? 10000 : 3000);
  };

  MUSE.camera = {
    ...base,
    origin: ORIGIN,
    viewUrl: ORIGIN + '/?view',
    controls: CONTROLS,
    start() { base.start(); clearTimeout(watch); alive(); },
    stop() { base.stop(); clearTimeout(watch); },
    /** [{ id, label, looks: [{ lut, label, note? }] }] */
    groups() {
      const all = looks();
      const presets = PRESETS.map((p) => ({ label: p.label, note: p.lut, id: p.id, lut: (all.find((l) => l.label === p.lut) || {}).lut })).filter((p) => p.lut);
      return [
        { id: 'presets', label: 'PRESETS', looks: presets },
        { id: 'fuji', label: 'FUJIFILM', looks: film('Fuji') },
        { id: 'kodak', label: 'KODAK', looks: film('Kodak') },
        { id: 'cinema', label: 'CINEMA', looks: all.filter((l) => !/^(Fuji|Kodak) /.test(l.label)) },
      ].filter((g) => g.looks.length);
    },
    preset: () => { const l = base.getState().look; return l && l.lut ? (PRESETS.find((p) => p.lut === nice(l.lut)) || {}).id : undefined; },
    same: (a, b) => !!a && !!b && nice(a) === nice(b),
    nice,
    setLook(patch) { send(patch); base.set({ look: { ...base.getState().look, ...patch } }); },
    resetControls() { MUSE.camera.setLook(Object.fromEntries(Object.keys(CONTROLS).map((k) => [k, k === 'strength' ? 100 : 0]))); },
    /** The view of a recorded take instead of the camera. It is told where the sound is: { clock: { at, playing, delay } }. */
    takeUrl: (take) => ORIGIN + '/?view&take=' + encodeURIComponent(take),
    /** How much later the picture arrives than the sound, in milliseconds. For this take and every new one. */
    setDelay: (take, ms) => base.change('camera/delay', { take, ms }),
    /** How a video of this take will be cut: aspect "16:9" or "9:16", cropX the middle of the upright picture in percent. */
    setFraming: (take, aspect, cropX) => base.change('camera/framing', { take, aspect, cropX }),
  };
})();
