/* The key light and the background lights. Lights are named by id: "key", or a group the user named in .env. */
(() => {
  'use strict';
  const base = MUSE.module({
    name: 'light',
    state: { available: false, configured: false, key: null, bg: [] },
    load: () => MUSE.call('light/state'),
    take: (a) => ({
      configured: a.configured,
      key: a.key && { id: 'key', name: 'Key light', ...a.key, ...wishes('key') },
      bg: a.bg.map((g) => ({ ...g, ...wishes(g.id) })),
    }),
    pace: () => 2000,
  });
  const senders = {};
  const wishes = (id) => (senders[id] && senders[id].fresh()) || {};

  MUSE.light = {
    ...base,
    all: () => { const s = base.getState(); return s.key ? [s.key, ...s.bg] : []; },
    /** patch: { on?, brightness? 0-100, kelvin? 2700-6500 }. Brightness 0 switches off, more switches on. */
    set(id, patch) {
      if (patch.brightness === 0) patch = { on: false };
      else if (patch.brightness) patch = { ...patch, on: true };
      senders[id] = senders[id] || MUSE.throttle(
        (p) => base.change(id === 'key' ? 'light/key' : 'light/bg', id === 'key' ? p : { id, ...p }),
        (e) => { MUSE.failed(e); base.refresh(); });
      senders[id](patch);
      const s = base.getState();
      base.set(id === 'key' ? { key: { ...s.key, ...patch } } : { bg: s.bg.map((g) => (g.id === id ? { ...g, ...patch, mixed: false } : g)) });
    },
  };
})();
