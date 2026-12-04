/*
  Dashboard screen (design-7d400678 §14.0; requirements FR-08, read-only part; change-1577d969).
  Cards Engine, Engine context budget and Git; Waiting for you; Pipeline;
  Notices. Data from GET /api/dashboard/; re-fetched on state events.
  Text is set with textContent only; no inline script or style (CSP).
  Copyright (c) 2026 William Watson. MIT License.
*/

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function chip(text, className) {
  return el('span', `chip ${className || ''}`.trim(), text);
}

const ENGINE_CLASS = { running: 's-run', ship: 's-done', blocked: 's-blocked' };
const ENGINE_LABEL = { ship: 'SHIP', blocked: 'BLOCKED' };

function engineCard(engine) {
  const card = el('div', 'card');
  card.append(el('div', 'lbl', 'Engine'));
  const big = el('div', 'big');
  big.append(chip(ENGINE_LABEL[engine.status] || engine.status, ENGINE_CLASS[engine.status]));
  card.append(big);
  const facts = [];
  if (engine.iteration !== null && engine.iteration !== undefined) facts.push(`iteration ${engine.iteration}`);
  if (engine.task_ref) facts.push(engine.task_ref);
  if (engine.status === 'ended' && engine.rc !== null && engine.rc !== undefined) facts.push(`rc ${engine.rc}`);
  if (facts.length) card.append(el('div', 'muted small', facts.join(' · ')));
  return card;
}

function budgetCard(budget) {
  const card = el('div', 'card');
  card.append(el('div', 'lbl', 'Engine context budget'));
  if (!budget.present) {
    card.append(el('div', 'muted', 'No budget report'));
  } else {
    const pct = budget.initial_pct;
    card.append(el('div', 'big', pct === null || pct === undefined ? budget.status : `${pct} %`));
    if (pct !== null && pct !== undefined) card.append(el('div', 'muted small', budget.status));
  }
  return card;
}

function gitCard(git) {
  const card = el('div', 'card');
  card.append(el('div', 'lbl', 'Git'));
  if (!git.repository) {
    card.append(el('div', 'muted', 'Not a git repository'));
    return card;
  }
  card.append(el('div', 'big', `${git.changed} changed`));
  card.append(el('div', 'muted small',
    git.unpushed === null || git.unpushed === undefined ? 'no upstream' : `${git.unpushed} commits not pushed`));
  return card;
}

function waitingList(api, waiting) {
  const card = el('div', 'card');
  if (!waiting.length) {
    card.append(el('div', 'muted', 'Nothing is waiting for you.'));
    return card;
  }
  for (const entry of waiting) {
    const line = el('div');
    if (entry.uuid) {
      const link = el('button', 'link', entry.text);
      link.type = 'button';
      link.addEventListener('click', () => api.open('items', { uuid: entry.uuid }));
      line.append(link);
    } else {
      line.textContent = entry.text;
    }
    card.append(line);
  }
  return card;
}

function pipelineCard(api, pipeline) {
  const card = el('div', 'card');
  const row = el('div', 'row');
  for (const entry of pipeline) {
    const b = el('button', 'b pcount');
    b.type = 'button';
    b.append(el('span', 'count', entry.count), el('span', 'muted small', entry.stage));
    b.addEventListener('click', () => api.open('items', { stage: entry.stage }));
    row.append(b);
  }
  card.append(row);
  return card;
}

function noticesCard(notices) {
  const card = el('div', 'card small');
  if (!notices.length) card.append(el('span', 'muted', 'No notices.'));
  for (const text of notices) card.append(el('div', 'alert info', text));
  return card;
}

export async function render(api) {
  const root = api.element;

  async function refresh() {
    let data;
    try {
      data = await api.get('/api/dashboard/');
    } catch (err) {
      root.replaceChildren(el('h1', '', 'Dashboard'), el('p', 'err', `Dashboard could not be loaded: ${err.message}`));
      return;
    }
    const cards = el('div', 'grid');
    cards.append(engineCard(data.engine), budgetCard(data.budget), gitCard(data.git));
    const waitingHead = el('h2', '', 'Waiting for you ');
    waitingHead.append(el('span', 'muted small', data.waiting.length));
    root.replaceChildren(
      el('h1', '', 'Dashboard'), cards,
      waitingHead, waitingList(api, data.waiting),
      el('h2', '', 'Pipeline'), pipelineCard(api, data.pipeline),
      el('h2', '', 'Notices'), noticesCard(data.notices),
    );
  }

  api.on('state', refresh);
  await refresh();
}
