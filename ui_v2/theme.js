/* Light or dark casing. In <head>, so that the page never flashes in the wrong one. The choice is kept by the studio, so the app window, the browser
   and the desktop widget show the same; this page keeps a copy for the first moment and for when the studio does not answer. */
(() => {
  'use strict';
  const mock = new URLSearchParams(location.search).get('mock') === '1';
  let dark = localStorage.museDark === 'on';
  const show = (on) => {
    dark = !!on;
    localStorage.museDark = dark ? 'on' : 'off';
    if (dark) document.documentElement.dataset.theme = 'dark'; else delete document.documentElement.dataset.theme;
    const b = document.getElementById('nav-dark');
    if (b) { b.textContent = dark ? 'LIGHT MODE' : 'DARK MODE'; b.setAttribute('aria-pressed', dark); }
  };
  let changes = 0;                                       // an answer that is older than the last press does not count
  const ask = async (body) => {
    if (mock) return;
    const now = body ? ++changes : changes;
    try {
      const r = await fetch('/api/status/theme', body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (r.ok && now === changes) show((await r.json()).dark);
    } catch { /* the studio is off: this page keeps its own copy */ }
  };
  show(dark);
  document.addEventListener('DOMContentLoaded', () => {
    show(dark);
    document.getElementById('nav-dark').onclick = () => { show(!dark); ask({ dark }); };
    ask();
  });
  addEventListener('focus', () => ask());                // it may have been switched in the other window
})();
