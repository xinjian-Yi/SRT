(() => {
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const easeOut = 'cubic-bezier(.18,.76,.2,1)';

  // Track the actual panel, including tab visibility. Every scene owns its clock.
  function watchPanel(element, onChange, threshold = .25) {
    let intersecting = false;
    const notify = () => onChange(intersecting && !document.hidden);
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(([entry]) => {
        intersecting = entry.isIntersecting && entry.intersectionRatio >= threshold;
        notify();
      }, {threshold: [0, threshold]}).observe(element);
    } else {
      intersecting = true;
      notify();
    }
    document.addEventListener('visibilitychange', notify);
  }

  function installLayerScan() {
    const scene = document.querySelector('.stack-scene');
    const demo = scene.closest('.edit-demo');
    const readout = scene.querySelector('.layer-reading');
    const button = scene.querySelector('.scan-layers');
    const planes = ['outcome', 'trace', 'negative'].map(key => {
      const plane = scene.querySelector('.' + key + '-plane');
      const face = document.createElement('span');
      face.className = 'scan-face';
      const beam = document.createElement('i');
      face.append(beam); plane.append(face);
      return {key, beam, mark: plane.querySelector('.plane-mark')};
    });
    const message = document.createElement('span');
    message.className = 'sr'; message.setAttribute('role', 'status');
    scene.append(message);
    let visible = false, seen = false, revision = 0, effects = [];
    function stop() {
      revision++;
      effects.forEach(effect => effect.cancel());
      effects = [];
    }
    async function run(announce) {
      stop();
      const ticket = revision;
      const proposal = demo.querySelector('#proposal').checked;
      const final = proposal ? '1 pass · 2 failures' : '3 checks passed';
      if (visible && !reduceMotion.matches && planes[0].beam.animate) {
        try {
          for (const {key, beam, mark} of planes) {
            const result = proposal && key !== 'outcome' ? 'fail' : 'pass';
            readout.textContent = key[0].toUpperCase() + key.slice(1) + ' · ' + result;
            const swept = beam.animate([
              {transform: 'translateX(0) skewX(-14deg)', opacity: 0},
              {opacity: .30, offset: .21}, {opacity: .34, offset: .76},
              {transform: 'translateX(520%) skewX(-14deg)', opacity: 0}
            ], {duration: 580, easing: 'ease-in-out'});
            const stamp = mark.animate([{transform: 'scale(.82)'}, {transform: 'scale(1.19)', offset: .58}, {transform: 'scale(1)'}],
              {duration: 300, delay: 250, easing: easeOut});
            effects = [swept, stamp];
            await swept.finished;
            if (ticket !== revision) return;
          }
        } catch (error) { if (error.name === 'AbortError') return; throw error; }
      }
      readout.textContent = final;
      if (announce) message.textContent = final;
    }
    button.hidden = false;
    button.addEventListener('click', () => run(true));
    demo.addEventListener('change', event => { if (event.target.matches('.stage-radio')) run(true); });
    watchPanel(scene, next => {
      visible = next;
      if (visible && !seen) { seen = true; run(false); }
      else if (!visible) { stop(); readout.textContent = 'Predicate layers'; }
    });
    reduceMotion.addEventListener('change', () => { if (reduceMotion.matches) { stop(); readout.textContent = 'Predicate layers'; } });
  }

  function installChartMotion() {
    const plot = document.querySelector('.retention-plot');
    const rows = [...plot.querySelectorAll('.plot-row')];
    if (!rows.length) return;
    const bridges = rows.map(row => {
      const bridge = document.createElement('span');
      bridge.className = 'pair-bridge';
      row.querySelector('.plot-segment').prepend(bridge);
      return bridge;
    });
    let entered = false, strokes = [];
    const cancel = () => { strokes.forEach(effect => effect.cancel()); strokes = []; };
    watchPanel(plot, visible => {
      if (!visible) { cancel(); return; }
      if (entered || reduceMotion.matches || !bridges[0].animate) return;
      entered = true;
      strokes = bridges.map((bridge, i) => bridge.animate(
        [{transform: 'scaleX(0)'}, {transform: 'scaleX(1)'}],
        {duration: 640, delay: Math.floor(i / 4) * 145 + (i % 4) * 60, easing: easeOut, fill: 'backwards'}
      ));
    }, .18);
    reduceMotion.addEventListener('change', () => { if (reduceMotion.matches) cancel(); });
  }

  installLayerScan();
  installChartMotion();
})();
