const dataRows = [...document.querySelectorAll('#paper-data tbody tr')];
const nameField = document.querySelector('#benchmark');
const operatorField = document.querySelector('#operator');
const comparison = document.querySelector('.result-table tbody');

function showSetting(row) {
  nameField.value = row.dataset.benchmark;
  operatorField.value = row.dataset.operator;
  document.querySelector('#result-name').textContent = nameField.value + ' × ' + operatorField.value;
  [...row.querySelectorAll('td')].forEach((cell, index) => {
    comparison.rows[index].cells[1].textContent = cell.querySelector('span').textContent;
    comparison.rows[index].cells[2].textContent = cell.querySelector('strong').textContent;
  });
  document.querySelector('#position').textContent = (dataRows.indexOf(row) + 1) + ' / ' + dataRows.length;
}

function selectedIndex() {
  return dataRows.findIndex(row => row.dataset.benchmark === nameField.value && row.dataset.operator === operatorField.value);
}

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

const copy = document.querySelector('#copy');
if (navigator.clipboard && window.isSecureContext) {
  copy.hidden = false;
  copy.addEventListener('click', async () => {
    const bib = document.querySelector('#bib');
    try {
      await navigator.clipboard.writeText(bib.textContent);
      document.querySelector('#copy-status').textContent = 'Citation copied.';
      copy.textContent = 'Copied';
      setTimeout(() => { copy.textContent = 'Copy citation'; }, 1800);
    } catch {
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(bib);
      selection.removeAllRanges();
      selection.addRange(range);
      document.querySelector('#copy-status').textContent = 'Citation selected. Use your copy shortcut.';
    }
  });
}
