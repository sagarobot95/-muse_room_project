/* What the four adapters share: requests to the studio, polling, and the switch to the pretend studio (?mock=1, see mock.js).
   An adapter looks after one part of the studio and knows nothing about the others. Only app.js brings them together. */
window.MUSE = { mock: new URLSearchParams(location.search).get('mock') === '1' };

(() => {
  'use strict';

  /** GET without a body, POST with one. Throws an Error whose text can be shown to the user; .code says what kind it is. */
  MUSE.call = async (path, body) => {
    if (MUSE.mock) return MUSE.pretend(path, body);
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), body ? 60000 : 8000);      // starting a take or making a file can take a while
    let answer, data;
    try {
      answer = await fetch('/api/' + path, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: stop.signal }
        : { signal: stop.signal });
      data = await answer.json();
    } catch {
      throw Object.assign(new Error('The studio is not answering. Is it running? ./muse_room.sh ui'), { code: 'offline' });
    } finally {
      clearTimeout(timer);
    }
    if (!answer.ok) throw Object.assign(new Error(data.error || 'Something went wrong.'), { code: data.code });
    return data;
  };

  const isObject = (x) => x && typeof x === 'object' && !Array.isArray(x);
  /** a with the values of b, also inside nested objects. */
  MUSE.merge = (a, b) => {
    const out = { ...a };
    for (const k in b) out[k] = isObject(b[k]) && isObject(out[k]) ? MUSE.merge(out[k], b[k]) : b[k];
    return out;
  };

  /**
   * The part every adapter has: { name, getState, isAvailable, subscribe, start, stop }.
   * load() asks the studio, take(answer) turns the answer into a new state, pace() gives the milliseconds until the next question.
   */
  MUSE.module = ({ name, state, load, take, pace }) => {
    let up = false, timer = 0, running = false, changes = 0;
    const listeners = new Set();
    const tell = () => listeners.forEach((f) => f(state));
    const self = {
      name,
      getState: () => state,
      isAvailable: () => up,
      subscribe(f) { listeners.add(f); f(state); return () => listeners.delete(f); },
      set(more) { state = { ...state, ...more }; tell(); },
      start() { if (!running) { running = true; loop(); } },
      stop() { running = false; clearTimeout(timer); },
      /** A change: sends it and takes the answer as the new state. Errors go to the caller. */
      async change(path, body = {}) {
        changes++;
        try {
          const answer = await MUSE.call(path, body);
          up = true;
          changes++;
          self.set({ ...take(answer), available: true });
          return answer;
        } catch (e) {
          changes++;
          if (e.code === 'offline') { up = false; self.set({ available: false }); }
          throw e;
        }
      },
      async refresh() {
        const before = changes;
        try {
          const answer = await load();
          if (before !== changes) return;               // something was changed meanwhile: this answer may be older than that
          up = true;
          self.set({ ...take(answer), available: true });
        } catch {
          if (before !== changes) return;
          up = false;
          self.set({ available: false });
        }
      },
    };
    const loop = async () => {
      await self.refresh();
      if (running) timer = setTimeout(loop, document.hidden ? 3000 : up ? pace() : 2000);
    };
    return self;
  };

  /**
   * For dials and sliders: joins quick changes and sends at most one every 130 ms. fresh() is what the user just chose, to be shown
   * until the studio has caught up.
   */
  MUSE.throttle = (send, failed) => {
    let wish = null, shown = null, timer = 0, until = 0;
    const flush = async () => {
      timer = 0;
      const now = wish;
      wish = null;
      try { await send(now); } catch (e) { shown = null; failed(e); }
    };
    const push = (patch) => {
      wish = MUSE.merge(wish || {}, patch);
      shown = MUSE.merge(Date.now() < until && shown || {}, patch);
      until = Date.now() + 1200;
      timer = timer || setTimeout(flush, 130);
    };
    push.fresh = () => (Date.now() < until ? shown : null);
    push.forget = () => { shown = null; };
    return push;
  };

  /** Where adapters report a change that failed in the background. app.js shows it. */
  MUSE.failed = (e) => console.warn(e.message);
})();
