/*
  Work items screen (design-7d400678 §7.1 v1.3; requirements FR-06-02 to FR-06-04,
  FR-01-08; change-1577d969).
  Table of work items with search, stage filter and "Show closed"; sorted by
  current stage in manifest order (complete last), then last activity, newest
  first. Selecting a row shows the details panel below the table. Read-only:
  no action buttons. Re-fetched on state events, keeping search, filter and
  selection. api.params: {stage} sets the filter, {uuid} selects an item.
  Document paths in the details panel open the Documents screen
  (change-b82c3087).
  List and details are divided by a draggable divider (change-7517d2b2).
  Text is set with textContent only; no inline script or style (CSP).
  Copyright (c) 2026 William Watson. MIT License.
*/

import { splitPane } from '/static/split.js';

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function chip(text, className) {
  return el('span', `chip ${className || ''}`.trim(), text);
}

const CHIP_CLASS = { done: 's-done', current: 's-current' };

function ago(iso) {
  if (!iso) return '—';
  const ms = Date.now() - new Date(iso).getTime();
  if (Number.isNaN(ms)) return iso;
  const min = Math.max(0, Math.floor(ms / 60000));
  if (min < 1) return 'just now';
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.floor(h / 24)} d ago`;
}

function chips(item) {
  const pipe = el('span', 'pipe');
  item.chips.forEach((c, i) => {
    if (i) pipe.append(el('span', 'arrow', '›'));
    pipe.append(chip(c.stage + (c.state === 'done' ? ' ✓' : ''), CHIP_CLASS[c.state]));
  });
  return pipe;
}

function nextAction(item) {
  const na = item.next_action;
  return na.who ? `${na.who}: ${na.what}` : na.what;
}

/* change-b82c3087 (FR-06): a document path opens the Documents screen on that document */
function docLink(api, path) {
  const b = el('button', 'link');
  b.type = 'button';
  b.append(el('code', 'small', path));
  b.addEventListener('click', () => api.open('docs', { path }));
  return b;
}

function cell(content, className) {
  const td = el('td', className);
  if (content instanceof Node) td.append(content); else td.textContent = content;
  return td;
}

export async function render(api) {
  const root = api.element;
  const params = api.params || {};
  const view = { search: '', filter: 'all', showClosed: false, selected: null };
  if (params.stage) view.filter = params.stage === 'complete' ? 'complete' : params.stage;
  if (params.uuid) view.selected = params.uuid;
  let data = { items: [], warnings: [], stages: [] };
  let error = null;

  /* ---------- controls ---------- */
  const search = el('input');
  search.type = 'search';
  search.placeholder = 'Search UUID or title';
  search.setAttribute('aria-label', 'Search UUID or title');
  search.addEventListener('input', () => { view.search = search.value; draw(); });

  const filter = el('select');
  filter.id = 'itemFilter';
  filter.addEventListener('change', () => { view.filter = filter.value; draw(); });
  const filterLabel = el('label', 'muted small', 'Stage');
  filterLabel.htmlFor = 'itemFilter';

  const closed = el('input');
  closed.type = 'checkbox';
  closed.addEventListener('change', () => { view.showClosed = closed.checked; draw(); });
  const closedLabel = el('label', 'small');
  closedLabel.append(closed, document.createTextNode(' Show closed'));

  const head = el('div', 'row between');
  const controls = el('div', 'row');
  controls.append(search, filterLabel, filter, closedLabel);
  head.append(el('h1', '', 'Work items'), controls);

  const tbody = el('tbody');
  const table = el('table');
  const thead = el('thead');
  const hr = el('tr');
  for (const h of ['UUID', 'Title', 'Stages', 'Next action', 'Last activity']) hr.append(el('th', '', h));
  thead.append(hr);
  table.append(thead, tbody);
  const tableCard = el('div', 'card tscroll');
  tableCard.append(table);

  const status = el('div', 'note');
  const details = el('div', 'details');

  const page = el('div', 'fill');
  page.append(head, tableCard, status, details);
  root.replaceChildren(page);
  splitPane(page, tableCard, details, 'items');  // change-7517d2b2; the status note stays with the list

  /* ---------- drawing ---------- */
  function rank(item) {
    const i = item.current_stage === null ? -1 : data.stages.indexOf(item.current_stage);
    return i < 0 ? data.stages.length : i;
  }

  function visible() {
    const q = view.search.trim().toLowerCase();
    return data.items
      .filter(i => view.showClosed || !i.closed)
      .filter(i => view.filter === 'all'
        || (view.filter === 'complete' ? i.current_stage === null : i.current_stage === view.filter))
      .filter(i => !q || i.uuid.includes(q) || (i.title || '').toLowerCase().includes(q))
      .sort((a, b) => rank(a) - rank(b)
        || (b.last_activity ? Date.parse(b.last_activity) : 0) - (a.last_activity ? Date.parse(a.last_activity) : 0)
        || a.uuid.localeCompare(b.uuid));
  }

  function drawFilter() {
    const options = [['all', 'all'], ...data.stages.map(s => [s, s]), ['complete', 'complete']];
    filter.replaceChildren(...options.map(([value, label]) => {
      const o = el('option', '', label);
      o.value = value;
      return o;
    }));
    if (!options.some(([value]) => value === view.filter)) view.filter = 'all';
    filter.value = view.filter;
  }

  function drawRows() {
    const rows = visible().map(item => {
      const tr = el('tr', `click${item.uuid === view.selected ? ' sel' : ''}`);
      tr.tabIndex = 0;
      const pick = () => { view.selected = item.uuid; draw(); };
      tr.addEventListener('click', pick);
      tr.addEventListener('keydown', e => { if (e.key === 'Enter') pick(); });
      tr.append(
        cell(el('span', 'uuid', item.uuid)),
        cell(item.title),
        cell(chips(item)),
        cell(nextAction(item)),
        cell(ago(item.last_activity), `small ${item.inactive ? 'stale' : 'muted'}`),
      );
      return tr;
    });
    if (!rows.length) {
      const tr = el('tr');
      const td = cell(error ? `Work items could not be loaded: ${error}` : 'No matching work items.', error ? 'err' : 'muted');
      td.colSpan = 5;
      tr.append(td);
      rows.push(tr);
    }
    tbody.replaceChildren(...rows);
    status.textContent = data.warnings.length ? data.warnings.join(' · ') : '';
  }

  function drawDetails() {
    const item = data.items.find(i => i.uuid === view.selected);
    if (!item) { details.replaceChildren(); return; }
    const h2 = el('h2', '', 'Details: ');
    h2.append(el('span', 'uuid', item.uuid), document.createTextNode(` ${item.title}`));
    if (item.path) h2.append(el('span', 'muted small', ` · path ${item.path}`));

    const stageTable = el('table');
    const sh = el('tr');
    for (const h of ['Stage', 'Evidence document', 'Status', 'State']) sh.append(el('th', '', h));
    const sHead = el('thead');
    sHead.append(sh);
    const sBody = el('tbody');
    for (const c of item.chips) {
      const docs = item.documents.filter(d => d.stage === c.stage);
      const paths = el('div');
      if (!docs.length) paths.append(el('span', 'muted small', '—'));
      for (const d of docs) {
        const line = el('div');
        line.append(docLink(api, d.path));
        paths.append(line);
      }
      const statuses = docs.map(d => d.status).filter(s => s !== null && s !== undefined);
      const tr = el('tr');
      tr.append(cell(c.stage), cell(paths), cell(statuses.length ? statuses.join(', ') : '—', 'small'),
        cell(chip(c.state, CHIP_CLASS[c.state])));
      sBody.append(tr);
    }
    stageTable.append(sHead, sBody);
    const stagesCard = el('div', 'card');
    stagesCard.append(stageTable);

    const docsCard = el('div', 'card');
    docsCard.append(el('div', 'lbl', 'Documents'));
    if (!item.documents.length) docsCard.append(el('div', 'muted small', 'No documents.'));
    for (const d of item.documents) {
      const line = el('div', 'row between');
      line.append(docLink(api, d.path),
        el('span', 'muted small', [d.status, d.closed ? 'closed' : 'active'].filter(Boolean).join(' · ')));
      docsCard.append(line);
    }
    const anomaliesCard = el('div', 'card');
    anomaliesCard.append(el('div', 'lbl', 'Anomalies'));
    if (!item.anomalies.length) anomaliesCard.append(el('div', 'muted small', 'None.'));
    for (const a of item.anomalies) anomaliesCard.append(el('div', 'alert info small', a));
    const grid = el('div', 'grid');
    grid.append(docsCard, anomaliesCard);
    grid.classList.add('gap-top');

    details.replaceChildren(h2, stagesCard, grid);
  }

  function draw() {
    drawRows();
    drawDetails();
  }

  async function refresh() {
    try {
      data = await api.get('/api/items/');
      error = null;
    } catch (err) {
      error = err.message;
      data = { items: [], warnings: [], stages: data.stages };
    }
    drawFilter();
    draw();
  }

  api.on('state', refresh);
  await refresh();
}
