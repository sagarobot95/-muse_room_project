/* The conversation with Hambe. A change to the live sound is only a proposal until the user presses the button. */
(() => {
  'use strict';
  const base = MUSE.module({
    name: 'chat',
    state: { available: false, status: 'off', busy: '', messages: [] },
    load: () => MUSE.call('chat/state'),
    take: (a) => a,
    pace: () => (base.getState().status === 'thinking' ? 500 : 1000),
  });
  MUSE.chat = {
    ...base,
    ask: (text) => base.change('chat/ask', { text }),
    undo: (id) => base.change('chat/undo', { id }),
    apply: (id) => base.change('chat/apply', { id }),
  };
})();
