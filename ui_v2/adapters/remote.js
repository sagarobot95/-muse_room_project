/* The Bluetooth remote. Its buttons work in the studio itself, also when no page is open. The page shows how it is and what a button did. */
(() => {
  'use strict';
  let heard = null;
  const base = MUSE.module({
    name: 'remote',
    state: { available: false, running: false, connected: false, paired: false, pairing: false, battery: null, trouble: '', name: '', said: { id: 0, text: '', ok: true } },
    load: () => MUSE.call('remote/state'),
    take: (a) => a,
    pace: () => (base.getState().connected ? 700 : 2000),
  });
  MUSE.remote = {
    ...base,
    /** What a button did since the last question, or ''. Nothing of what happened before the page was opened. */
    news() {
      const s = base.getState().said, old = heard;
      if (!base.isAvailable()) return '';
      heard = s.id;
      return old !== null && s.id !== old ? s.text : '';
    },
    /** Opens pairing for 2 minutes. A remote that is paired already is forgotten. */
    pair: (on) => base.change('remote/pair', { on }),
    /** The name for takes that the remote starts. */
    setName: (name) => base.change('remote/name', { name }),
  };
})();
