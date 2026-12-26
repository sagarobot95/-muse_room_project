/* Call mode: the microphone and the camera "Muse Room" that call and streaming apps on this laptop can choose. */
(() => {
  'use strict';
  const base = MUSE.module({
    name: 'call',
    state: { available: false, on: false, sound: 'talk', source: 'webcam', delay: 0, mic: false, camera: { running: false, driver: false, picture: false, problem: '' } },
    load: () => MUSE.call('call/state'),
    take: (a) => ({ ...a, ...(send.fresh() || {}) }),
    pace: () => 1500,
  });
  const send = MUSE.throttle((p) => base.change('call/set', p), (e) => { MUSE.failed(e); base.refresh(); });
  MUSE.callMode = {
    ...base,
    /** patch: { on?, sound? 'talk' | 'perform' } */
    set: (patch) => { send.forget(); return base.change('call/set', patch); },
    /** How much later the sound is sent, so that it fits the picture. The studio keeps one value for the studio camera and one for a webcam. */
    setDelay(ms) { send({ delay: ms }); base.set({ delay: ms }); },
  };
})();
