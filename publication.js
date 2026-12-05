const dataRows = [...document.querySelectorAll('#paper-data tbody tr')];
const nameField = document.querySelector('#benchmark');
const operatorField = document.querySelector('#operator');
const comparison = document.querySelector('.result-table tbody');

const retentionPlot = document.querySelector('#retention-plot');
const gain = document.querySelector('.selection-gain');
const plotButtons = new Map();
const detailJump = retentionPlot.querySelector('.plot-jump');
const returnLink = document.querySelector('.return-to-row');
const tickInterval = 25;
const highestAccuracy = Math.max(...dataRows.flatMap(row =>
  [...row.cells[1].querySelectorAll('span, strong')].map(cell => Number(cell.textContent))
));
const axisMaximum = Math.max(tickInterval, Math.ceil(highestAccuracy / tickInterval) * tickInterval);

function makePlot() {
  const ticks = retentionPlot.querySelector('.axis-ticks');
  retentionPlot.style.setProperty('--tick-step', (tickInterval / axisMaximum * 100) + '%');
  for (let value = 0; value <= axisMaximum; value += tickInterval) {
    const tick = document.createElement('span');
    tick.style.left = (value / axisMaximum * 100) + '%';
    tick.textContent = value;
    ticks.append(tick);
  }
  const groups = new Map();
  const rows = retentionPlot.querySelector('.plot-rows');
  for (const row of dataRows) {
    const {benchmark, operator} = row.dataset;
    if (!groups.has(benchmark)) {
      const group = document.createElement('div');
      group.className = 'plot-group';
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', benchmark);
      const heading = document.createElement('h4');
      heading.textContent = benchmark;
      group.append(heading);
      rows.append(group);
      groups.set(benchmark, group);
    }

    const before = row.cells[1].querySelector('span').textContent;
    const after = row.cells[1].querySelector('strong').textContent;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'plot-row';
    button.id = 'retention-' + (plotButtons.size + 1);
    button.setAttribute('aria-controls', 'setting-detail');
    button.setAttribute('aria-label', benchmark + ', ' + operator + '. Retained accuracy: ' +
      before + '% vanilla, ' + after + '% with SRT. Show all four measures.');
    const op = document.createElement('span');
    op.className = 'plot-op';
    op.textContent = operator;
    const track = document.createElement('span');
    track.className = 'plot-track';
    track.setAttribute('aria-hidden', 'true');
    const segment = document.createElement('i');
    segment.className = 'plot-segment';
    segment.style.setProperty('--from', (Number(before) / axisMaximum * 100) + '%');
    segment.style.setProperty('--to', (Number(after) / axisMaximum * 100) + '%');
    const pulse = document.createElement('span');
    pulse.className = 'plot-pulse';
    segment.append(pulse);
    track.append(segment);
    const numbers = document.createElement('span');
    numbers.className = 'plot-values';
    const end = document.createElement('b');
    end.textContent = after;
    numbers.append(before + ' → ', end);
    button.append(op, track, numbers);
    button.addEventListener('click', () => showSetting(row));
    groups.get(benchmark).append(button);
    plotButtons.set(row, button);
  }
  retentionPlot.hidden = false;
  gain.hidden = false;
  document.querySelector('.plot-instruction').hidden = false;
  retentionPlot.parentElement.classList.add('has-plot');
}

function showSetting(row) {
  nameField.value = row.dataset.benchmark;
  operatorField.value = row.dataset.operator;
  document.querySelector('#result-name').textContent = nameField.value + ' × ' + operatorField.value;
  [...row.querySelectorAll('td')].forEach((cell, index) => {
    comparison.rows[index].cells[1].textContent = cell.querySelector('span').textContent;
    comparison.rows[index].cells[2].textContent = cell.querySelector('strong').textContent;
  });
  document.querySelector('#position').textContent = (dataRows.indexOf(row) + 1) + ' / ' + dataRows.length;
  const change = Number(comparison.rows[0].cells[2].textContent) - Number(comparison.rows[0].cells[1].textContent);
  gain.querySelector('.gain-number').textContent = (change > 0 ? '+' : '') + change.toFixed(1);
  for (const [source, button] of plotButtons) {
    button.setAttribute('aria-pressed', String(source === row));
  }
  const selectedButton = plotButtons.get(row);
  selectedButton.after(detailJump);
  returnLink.hash = selectedButton.id;
}

function selectedIndex() {
  return dataRows.findIndex(row => row.dataset.benchmark === nameField.value && row.dataset.operator === operatorField.value);
}

makePlot();
showSetting(dataRows[selectedIndex()]);
const sample = document.querySelector('.paper-sample');
sample.addEventListener('click', () => {
  const row = dataRows.find(item =>
    item.dataset.benchmark === sample.dataset.benchmark && item.dataset.operator === sample.dataset.operator
  );
  showSetting(row);
});
document.querySelector('#settings').hidden = false;
document.querySelector('.browse-settings').hidden = false;
document.querySelector('#settings').addEventListener('change', () => showSetting(dataRows[selectedIndex()]));
for (const [selector, offset] of [['#prev', -1], ['#next', 1]]) {
  document.querySelector(selector).addEventListener('click', () => {
    const index = (selectedIndex() + offset + dataRows.length) % dataRows.length;
    showSetting(dataRows[index]);
  });
}

function openLinkedResults() {
  if (location.hash === '#results' || location.hash.startsWith('#plots-')) {
    document.querySelector('.original-comparisons').open = true;
  }
  if (location.hash === '#evaluation-details') document.querySelector('#evaluation-details').open = true;
}
openLinkedResults();
window.addEventListener('hashchange', openLinkedResults);
document.querySelector('a[href="#evaluation-details"]').addEventListener('click', () => {
  document.querySelector('#evaluation-details').open = true;
});

const preview = document.querySelector('.paper-zoom');
let trigger;
for (const link of document.querySelectorAll('a.zoom')) {
  link.setAttribute('aria-haspopup', 'dialog');
  link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || !preview.showModal) return;
    event.preventDefault();
    trigger = link;
    document.querySelector('#view-title').textContent = link.dataset.heading;
    const img = preview.querySelector('img');
    img.alt = link.querySelector('img')?.alt || link.dataset.heading;
    img.src = link.href;
    preview.showModal();
  });
}
preview.addEventListener('click', event => { if (event.target === preview) preview.close(); });
preview.addEventListener('close', () => trigger?.focus({preventScroll: true}));

// Keep the reading index in step with the section crossing the sticky bar.
const indexBar = document.querySelector('.page-index');
const indexLinks = [...indexBar.querySelectorAll('a')];
const indexTargets = indexLinks.map(link => document.getElementById(link.hash.slice(1)));
const indexScroller = indexBar.querySelector('.index-links');
const indexToggle = indexBar.querySelector('.index-toggle');
indexToggle.hidden = false;
indexBar.classList.add('has-menu');

function setIndexMenu(open) {
  indexBar.toggleAttribute('data-menu-open', open);
  indexToggle.setAttribute('aria-expanded', String(open));
}
indexToggle.addEventListener('click', () => setIndexMenu(!indexBar.hasAttribute('data-menu-open')));
indexScroller.addEventListener('click', event => {
  if (event.target.closest('a')) setIndexMenu(false);
});
document.addEventListener('click', event => {
  if (indexBar.hasAttribute('data-menu-open') && !indexBar.contains(event.target)) setIndexMenu(false);
});
indexBar.addEventListener('keydown', event => {
  if (event.key === 'Escape' && indexBar.hasAttribute('data-menu-open')) {
    setIndexMenu(false);
    indexToggle.focus();
  }
});
window.matchMedia('(max-width: 640px)').addEventListener('change', () => setIndexMenu(false));
let activeIndex = -1;
let queuedIndexUpdate = false;

function updateReadingIndex() {
  queuedIndexUpdate = false;
  if (indexBar.hasAttribute('data-menu-open')) return;
  const threshold = indexBar.offsetHeight + 26;
  let current = -1;
  for (const [i, target] of indexTargets.entries()) {
    if (target.getBoundingClientRect().top <= threshold) current = i;
  }
  if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 3) current = indexLinks.length - 1;
  if (current === activeIndex) return;
  if (activeIndex >= 0) indexLinks[activeIndex].removeAttribute('aria-current');
  activeIndex = current;
  if (current < 0) return;
  const link = indexLinks[current];
  link.setAttribute('aria-current', 'location');
  const bounds = indexScroller.getBoundingClientRect();
  const item = link.getBoundingClientRect();
  if (item.left < bounds.left || item.right > bounds.right) {
    indexScroller.scrollLeft += (item.left + item.right - bounds.left - bounds.right) / 2;
  }
}

function scheduleIndexUpdate() {
  if (queuedIndexUpdate) return;
  queuedIndexUpdate = true;
  requestAnimationFrame(updateReadingIndex);
}
window.addEventListener('scroll', scheduleIndexUpdate, {passive: true});
window.addEventListener('resize', scheduleIndexUpdate);
window.addEventListener('pageshow', scheduleIndexUpdate);
scheduleIndexUpdate();
