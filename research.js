const scene = document.querySelector('.stack-scene');
const graphic = scene.querySelector('.stage-graphic');
const camera = scene.querySelector('.stack-camera');
const world = scene.querySelector('.stack-world');
const layerToggle = document.querySelector('#layer-toggle');
const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)');
const precisePointer = window.matchMedia('(hover: hover) and (pointer: fine)');

layerToggle.hidden = false;
layerToggle.addEventListener('click', () => {
  const stacked = scene.toggleAttribute('data-stacked');
  layerToggle.textContent = stacked ? 'Separate layers' : 'Stack layers';
});

let frame = 0;
function resetView() {
  cancelAnimationFrame(frame);
  camera.style.removeProperty('--pitch');
  camera.style.removeProperty('--yaw');
}
graphic.addEventListener('pointermove', event => {
  if (motionPreference.matches || !precisePointer.matches || event.pointerType === 'touch') return;
  const rect = graphic.getBoundingClientRect();
  const x = (event.clientX - rect.left) / rect.width - 0.5;
  const y = (event.clientY - rect.top) / rect.height - 0.5;
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    camera.style.setProperty('--pitch', (-y * 13).toFixed(2) + 'deg');
    camera.style.setProperty('--yaw', (x * 19).toFixed(2) + 'deg');
  });
});
graphic.addEventListener('pointerleave', resetView);
graphic.addEventListener('pointercancel', resetView);
let replayMotion;
motionPreference.addEventListener('change', () => {
  resetView();
  replayMotion?.cancel();
});
document.querySelector('.edit-demo').addEventListener('change', event => {
  if (!event.target.matches('.stage-radio') || motionPreference.matches || !world.animate) return;
  replayMotion?.cancel();
  replayMotion = world.animate([
    {transform: 'rotateX(53deg) rotateZ(-24deg)'},
    {transform: 'rotateX(47deg) rotateZ(-20deg)', offset: 0.40},
    {transform: 'rotateX(53deg) rotateZ(-24deg)'}
  ], {duration: 540, easing: 'ease-in-out'});
});

const studies = document.querySelector('.studies');
const studyNav = studies.querySelector('.study-nav');
const studyLinks = [...studyNav.querySelectorAll('a')];
studyNav.setAttribute('role', 'tablist');
studies.dataset.tabs = '';
for (const link of studyLinks) {
  const panel = document.querySelector(link.hash);
  link.id = 'tab-' + panel.id;
  link.setAttribute('role', 'tab');
  link.setAttribute('aria-controls', panel.id);
  panel.setAttribute('role', 'tabpanel');
  panel.setAttribute('aria-labelledby', link.id);
  panel.tabIndex = 0;
}

function showStudy(selected) {
  for (const link of studyLinks) {
    const current = selected === link;
    link.setAttribute('aria-selected', String(current));
    link.tabIndex = current ? 0 : -1;
    document.querySelector(link.hash).hidden = !current;
  }
}
function selectStudy(link) {
  const changed = link.getAttribute('aria-selected') !== 'true';
  showStudy(link);
  const panel = document.querySelector(link.hash);
  if (changed && !motionPreference.matches && panel.animate) {
    panel.animate([{opacity: 0.55}, {opacity: 1}], {duration: 140, easing: 'ease-out'});
  }
  if (location.hash !== link.hash) history.replaceState(history.state, '', link.hash);
}
function openStudyFromAddress() {
  const selected = studyLinks.find(link => location.hash === link.hash);
  if (!selected) return;
  showStudy(selected);
  studyNav.scrollIntoView({block: 'start'});
}
showStudy(studyLinks[0]);
openStudyFromAddress();
window.addEventListener('hashchange', openStudyFromAddress);
studyNav.addEventListener('click', event => {
  const link = event.target.closest('a');
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  selectStudy(link);
});
studyNav.addEventListener('keydown', event => {
  const tab = event.target.closest('a');
  if (!tab) return;
  const index = studyLinks.indexOf(tab);
  const last = studyLinks.length - 1;
  const destinations = {
    ArrowRight: (index + 1) % studyLinks.length,
    ArrowLeft: (index + last) % studyLinks.length,
    Home: 0, End: last, ' ': index
  };
  if (!Object.hasOwn(destinations, event.key)) return;
  event.preventDefault();
  const link = studyLinks[destinations[event.key]];
  link.focus({preventScroll: true});
  selectStudy(link);
});

const figureViewer = document.querySelector('.paper-zoom');
const canvas = figureViewer.querySelector('.figure-canvas');
const figure = canvas.querySelector('img');
const zoomButton = document.querySelector('#zoom-figure');
function fitFigure() {
  canvas.removeAttribute('data-zoomed');
  canvas.scrollTo(0, 0);
  zoomButton.textContent = 'Zoom in';
  if (!figureViewer.open || !figure.complete || !figure.naturalWidth) {
    zoomButton.hidden = true;
    return;
  }
  canvas.style.setProperty('--figure-width', figure.naturalWidth + 'px');
  zoomButton.hidden = figure.naturalWidth <= figure.getBoundingClientRect().width + 2;
}
figure.addEventListener('load', fitFigure);
new MutationObserver(fitFigure).observe(figureViewer, {attributes: true, attributeFilter: ['open']});
zoomButton.addEventListener('click', () => {
  if (canvas.hasAttribute('data-zoomed')) {
    fitFigure();
  } else {
    canvas.setAttribute('data-zoomed', '');
    zoomButton.textContent = 'Fit figure';
  }
});

for (const mobileResults of document.querySelectorAll('.retention-mobile')) {
  const body = mobileResults.querySelector('tbody');
  for (const row of document.querySelectorAll('#paper-data tbody tr')) {
    if (row.dataset.benchmark !== mobileResults.dataset.benchmark) continue;
    const line = body.insertRow();
    const operator = document.createElement('th');
    operator.scope = 'row';
    operator.textContent = row.dataset.operator;
    line.append(operator);
    const retention = row.querySelector('td');
    line.insertCell().textContent = retention.querySelector('span').textContent;
    line.insertCell().textContent = retention.querySelector('strong').textContent;
  }
  const section = mobileResults.closest('.comparison-case');
  const toggle = mobileResults.querySelector('button');
  section.classList.add('has-retention-table');
  mobileResults.hidden = false;
  toggle.addEventListener('click', () => {
    const open = section.classList.toggle('show-plots');
    toggle.setAttribute('aria-expanded', String(open));
    toggle.textContent = open ? 'Hide plots' : 'View plots';
  });
}
