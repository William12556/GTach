/*
  Documents screen (design-7d400678 §5.2, §10.1; requirements FR-05-02;
  change-b82c3087).
  List of the governance documents of the kinds declared in the manifest's
  documents: block, with search by UUID, title or path, a kind filter and
  "Show closed" (off by default). Selecting a document shows its root fields,
  generated fields marked, then each other top-level key as a collapsible
  section; keys outside the template are marked "not in template"; a parse
  error is shown as text. Read-only. api.params: {path} selects that
  document. Re-fetched on state events, keeping search, filter and selection.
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

function cell(content, className) {
  const td = el('td', className);
  if (content instanceof Node) td.append(content); else td.textContent = content;
  return td;
}

function isScalar(value) {
  return value === null || typeof value !== 'object';
}

function scalar(value) {
  return value === null ? 'null' : String(value);
}

/* Mappings and lists as indented key/value lines. */
function lines(value, indent, out) {
  const pad = ' '.repeat(indent);
  if (Array.isArray(value)) {
    if (!value.length) out.push(`${pad}[]`);
    for (const v of value) {
      if (isScalar(v)) out.push(`${pad}- ${scalar(v)}`);
      else { out.push(`${pad}-`); lines(v, indent + 2, out); }
    }
  } else if (!isScalar(value)) {
    const keys = Object.keys(value);
    if (!keys.length) out.push(`${pad}{}`);
    for (const k of keys) {
      const v = value[k];
      if (isScalar(v)) out.push(`${pad}${k}: ${scalar(v)}`);
      else { out.push(`${pad}${k}:`); lines(v, indent + 2, out); }
    }
  } else {
    out.push(pad + scalar(value));
  }
  return out;
}

function valueNode(value) {
  if (isScalar(value)) return el('span', '', scalar(value));
  return el('pre', 'doctext', lines(value, 0, []).join('\n'));
}

export async function render(api) {
  const root = api.element;
  const params = api.params || {};
  const view = { search: '', kind: 'all', showClosed: false, selected: params.path || null };
  let data = { documents: [], kinds: [] };
  let doc = null;
  let error = null;
  let docError = null;
  let first = true;

  /* ---------- controls ---------- */
  const search = el('input');
  search.type = 'search';
  search.placeholder = 'Search UUID, title or path';
  search.setAttribute('aria-label', 'Search UUID, title or path');
  search.addEventListener('input', () => { view.search = search.value; drawRows(); });

  const kind = el('select');
  kind.id = 'docKind';
  kind.addEventListener('change', () => { view.kind = kind.value; drawRows(); });
  const kindLabel = el('label', 'muted small', 'Kind');
  kindLabel.htmlFor = 'docKind';

  const closed = el('input');
  closed.type = 'checkbox';
  closed.addEventListener('change', () => { view.showClosed = closed.checked; drawRows(); });
  const closedLabel = el('label', 'small');
  closedLabel.append(closed, document.createTextNode(' Show closed'));

  const head = el('div', 'row between');
  const controls = el('div', 'row');
  controls.append(search, kindLabel, kind, closedLabel);
  head.append(el('h1', '', 'Documents'), controls);

  const tbody = el('tbody');
  const table = el('table');
  const thead = el('thead');
  const hr = el('tr');
  for (const h of ['UUID', 'Kind', 'Title', 'Status', 'Path']) hr.append(el('th', '', h));
  thead.append(hr);
  table.append(thead, tbody);
  const tableCard = el('div', 'card tscroll');
  tableCard.append(table);

  const details = el('div', 'details');

  const page = el('div', 'fill');
  page.append(head, tableCard, details);
  root.replaceChildren(page);
  splitPane(page, tableCard, details, 'docs');  // change-7517d2b2

  /* ---------- drawing ---------- */
  function visible() {
    const q = view.search.trim().toLowerCase();
    return data.documents
      .filter(d => view.showClosed || !d.closed)
      .filter(d => view.kind === 'all' || d.kind === view.kind)
      .filter(d => !q || d.uuid.includes(q) || d.path.toLowerCase().includes(q)
        || (d.title || '').toLowerCase().includes(q));
  }

  function drawKinds() {
    const options = [['all', 'all'], ...data.kinds.map(k => [k.kind, k.kind])];
    kind.replaceChildren(...options.map(([value, label]) => {
      const o = el('option', '', label);
      o.value = value;
      return o;
    }));
    if (!options.some(([value]) => value === view.kind)) view.kind = 'all';
    kind.value = view.kind;
  }

  function drawRows() {
    const rows = visible().map(d => {
      const tr = el('tr', `click${d.path === view.selected ? ' sel' : ''}`);
      tr.tabIndex = 0;
      const pick = () => { select(d.path); };
      tr.addEventListener('click', pick);
      tr.addEventListener('keydown', e => { if (e.key === 'Enter') pick(); });
      const status = [d.status, d.closed ? 'closed' : null].filter(s => s !== null && s !== undefined);
      tr.append(
        cell(el('span', 'uuid', d.uuid)),
        cell(d.kind),
        cell(d.title || '—', d.title ? '' : 'muted'),
        cell(status.length ? status.join(' · ') : '—', 'small'),
        cell(el('code', 'small', d.path)),
      );
      return tr;
    });
    if (!rows.length) {
      const tr = el('tr');
      const td = cell(error ? `Documents could not be loaded: ${error}` : 'No matching documents.', error ? 'err' : 'muted');
      td.colSpan = 5;
      tr.append(td);
      rows.push(tr);
    }
    tbody.replaceChildren(...rows);
  }

  function drawDetails() {
    if (!view.selected) { details.replaceChildren(); return; }
    if (docError) {
      details.replaceChildren(el('div', 'note err', `${view.selected}: ${docError}`));
      return;
    }
    if (!doc) { details.replaceChildren(); return; }
    const h2 = el('h2', '', `${doc.kind}: `);
    h2.append(el('span', 'uuid', doc.uuid), el('span', 'muted small', ` · ${doc.path}${doc.closed ? ' · closed' : ''}`));
    const parts = [h2];
    if (doc.error) parts.push(el('div', 'alert info small err', `Parse error: ${doc.error}`));

    if (doc.fields.length) {
      const fieldTable = el('table');
      const fh = el('tr');
      for (const h of [doc.root, 'Value', '']) fh.append(el('th', '', h));
      const fHead = el('thead');
      fHead.append(fh);
      const fBody = el('tbody');
      for (const f of doc.fields) {
        const tr = el('tr');
        tr.append(cell(el('code', 'small', f.name)), cell(valueNode(f.value)),
          cell(f.generated ? el('span', 'chip', 'generated') : '', 'small'));
        fBody.append(tr);
      }
      fieldTable.append(fHead, fBody);
      const fieldsCard = el('div', 'card');
      fieldsCard.append(fieldTable);
      parts.push(fieldsCard);
    }

    for (const g of doc.groups) {
      const section = el('details', 'card gap-top');
      const summary = el('summary');
      summary.append(el('code', '', g.name));
      if (g.generated) summary.append(document.createTextNode(' '), el('span', 'chip', 'generated'));
      if (!g.known) summary.append(document.createTextNode(' '), el('span', 'chip s-blocked', 'not in template'));
      section.append(summary, valueNode(g.value));
      parts.push(section);
    }
    details.replaceChildren(...parts);
  }

  async function loadView() {
    if (!view.selected) { doc = null; docError = null; return; }
    try {
      doc = await api.get(`/api/docs/view?path=${encodeURIComponent(view.selected)}`);
      docError = null;
    } catch (err) {
      doc = null;
      docError = err.message;
    }
  }

  async function select(path) {
    view.selected = path;
    drawRows();
    await loadView();
    drawDetails();
  }

  async function refresh() {
    try {
      data = await api.get('/api/docs/');
      error = null;
    } catch (err) {
      error = err.message;
      data = { documents: [], kinds: data.kinds };
    }
    const chosen = data.documents.find(d => d.path === view.selected);
    if (first && chosen && chosen.closed) {  // opened with api.params {path} of a closed document
      view.showClosed = true;
      closed.checked = true;
    }
    first = false;
    drawKinds();
    drawRows();
    await loadView();
    drawDetails();
  }

  api.on('state', refresh);
  await refresh();
}
