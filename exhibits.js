function installMethodFigure(frame) {
  let visible = false;
  function sendVisibility() {
    frame.contentWindow?.postMessage({type: 'srt-method-visibility', visible: visible && !document.hidden}, location.origin);
  }
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting && entry.intersectionRatio >= .15;
    sendVisibility();
  }, {threshold: [0, .15]}).observe(frame);
  window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow || event.origin !== location.origin) return;
    if (event.data?.type === 'srt-method-ready') sendVisibility();
    if (event.data?.type === 'srt-method-height' && Number.isFinite(event.data.height) && event.data.height > 0) {
      frame.style.height = Math.ceil(event.data.height) + 'px';
    }
  });
  frame.addEventListener('load', sendVisibility);
  document.addEventListener('visibilitychange', sendVisibility);
}

function installPairTable() {
  const table = document.querySelector('.pair-table');
  const columns = [...table.querySelectorAll('thead [data-model]')];
  const rows = [...table.tBodies[0].rows];
  let selected = table.querySelector('[data-selected]');
  for (const button of table.querySelectorAll('button')) {
    button.disabled = false;
    button.tabIndex = button.parentElement === selected ? 0 : -1;
    button.setAttribute('aria-pressed', String(button.parentElement === selected));
  }
  function choose(cell) {
    const row = cell.parentElement;
    const button = cell.firstElementChild;
    selected.removeAttribute('data-selected');
    selected.firstElementChild.setAttribute('aria-pressed', 'false');
    selected.firstElementChild.tabIndex = -1;
    selected = cell;
    cell.setAttribute('data-selected', 'true');
    button.setAttribute('aria-pressed', 'true');
    button.tabIndex = 0;
    const score = Number(button.textContent);
    const baseline = Number(row.querySelector('[data-family="same"]').textContent);
    document.querySelector('#pair-name').textContent = row.dataset.model + ' × ' + columns[cell.cellIndex - 1].dataset.model;
    document.querySelector('#pair-score').textContent = score.toFixed(1);
    document.querySelector('#pair-difference').textContent = score === baseline
      ? 'The same-family baseline for this policy.'
      : (score - baseline).toFixed(1) + ' points above the same-family score of ' + baseline.toFixed(1) + '.';
  }
  table.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (button) choose(button.parentElement);
  });
  table.addEventListener('keydown', event => {
    const cell = event.target.closest('td');
    if (!cell) return;
    let row = cell.parentElement.sectionRowIndex;
    let col = cell.cellIndex - 1;
    const last = columns.length - 1;
    switch (event.key) {
      case 'ArrowLeft': col = Math.max(0, col - 1); break;
      case 'ArrowRight': col = Math.min(last, col + 1); break;
      case 'ArrowUp': row = Math.max(0, row - 1); break;
      case 'ArrowDown': row = Math.min(rows.length - 1, row + 1); break;
      case 'Home': col = 0; break;
      case 'End': col = last; break;
      default: return;
    }
    event.preventDefault();
    const next = rows[row].cells[col + 1];
    choose(next);
    next.firstElementChild.focus({preventScroll: true});
  });
}

function installPullRequestChart() {
  const chart = document.querySelector('.pr-chart');
  for (const row of chart.querySelectorAll('tr[data-total]')) {
    const group = document.createDocumentFragment();
    const total = Number(row.dataset.total);
    const fixed = Number(row.dataset.fixed);
    for (let n = 0; n < total; n++) {
      const mark = document.createElement('i');
      mark.className = n < fixed ? 'pr-mark fixed' : 'pr-mark';
      group.append(mark);
    }
    row.querySelector('.pr-marks').append(group);
  }
  chart.dataset.mode = 'counts';
  const controls = chart.querySelector('.pr-switch');
  controls.hidden = false;
  controls.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    chart.dataset.mode = button.dataset.mode;
    for (const item of controls.querySelectorAll('button')) {
      item.setAttribute('aria-pressed', String(item === button));
    }
  });
}

document.querySelectorAll('.method-frame, .contract-frame').forEach(installMethodFigure);
installPairTable();
installPullRequestChart();
