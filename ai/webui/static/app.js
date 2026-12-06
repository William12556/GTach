/*
  AI-G&O web GUI shell (design-7d400678 §3.1, §5.0, §11.0, FR-01; change-12dc7ae4).
  Title bar, screen registry sidebar, context panel, chat region, layouts and
  live updates. Screens are plugins: an ES module exporting render(api).
  change-1577d969 (FR-09): api.open(screenId, params) selects another screen
  and passes params to its render as api.params (undefined from the sidebar).
  change-e534ddb0 (FR-10): the chat region is filled by chat.js; its event
  callbacks stay registered whichever screen is active.
  No external library, no inline script or style (Content-Security-Policy).
  Copyright (c) 2026 William Watson. MIT License.
*/

import { initChat } from '/static/chat.js';  // change-e534ddb0

const $ = id => document.getElementById(id);
const TOKEN = document.querySelector('meta[name="aigo-token"]')?.content ?? '';

/* ---------- remembered preferences (localStorage; defaults without it) ---------- */
const DEFAULTS = { layout: 'stack', split: 0.6, chatOpen: true };
const KEY = 'aigo.shell';

function loadPrefs() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { saved = {}; }
  return {
    layout: saved.layout === 'side' || saved.layout === 'stack' ? saved.layout : DEFAULTS.layout,
    split: typeof saved.split === 'number' && saved.split >= 0.15 && saved.split <= 0.85 ? saved.split : DEFAULTS.split,
    chatOpen: typeof saved.chatOpen === 'boolean' ? saved.chatOpen : DEFAULTS.chatOpen,
  };
}

function savePrefs() {
  try { localStorage.setItem(KEY, JSON.stringify(prefs)); } catch { /* storage unavailable: defaults apply next time */ }
}

const prefs = loadPrefs();

/* ---------- server access ---------- */
async function request(path, options) {
  const response = await fetch(path, { credentials: 'same-origin', ...options });
  let body = null;
  try { body = await response.json(); } catch { body = null; }
  if (!response.ok) throw new Error((body && body.error) || `${response.status} ${response.statusText}`);
  return body;
}

const get = path => request(path, { headers: { Accept: 'application/json' } });
const post = (path, body) => request(path, {
  method: 'POST',
  headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-AIGO-Token': TOKEN },
  body: JSON.stringify(body ?? {}),
});

/* ---------- live updates: one EventSource, callbacks of the active screen ---------- */
const source = new EventSource('/api/events');
const listening = new Set();
let handlers = new Map();   // event type -> Set(callback), active screen only
const shellHandlers = new Map();  // change-e534ddb0: event type -> Set(callback), the chat region

function dispatch(type, event) {
  let data = null;
  try { data = JSON.parse(event.data); } catch { data = event.data; }
  for (const callback of [...(handlers.get(type) || []), ...(shellHandlers.get(type) || [])]) {
    try { callback(data); } catch (err) { console.error(err); }
  }
}

function listen(type) {
  if (listening.has(type)) return;
  listening.add(type);
  source.addEventListener(type, event => dispatch(type, event));
}
listen('state');

function onShell(type, callback) {  // change-e534ddb0
  listen(type);
  if (!shellHandlers.has(type)) shellHandlers.set(type, new Set());
  shellHandlers.get(type).add(callback);
}

/* ---------- screens ---------- */
let screens = [];
let active = null;
let generation = 0;

function message(text, isError) {
  const p = document.createElement('p');
  p.className = isError ? 'err' : 'muted';
  p.textContent = text;
  $('main').replaceChildren(p);
}

function renderNav() {
  const buttons = screens.map(s => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = s.label;
    b.dataset.id = s.id;
    b.classList.toggle('active', s.id === active);
    b.addEventListener('click', () => select(s.id));
    return b;
  });
  $('nav').replaceChildren(...buttons);
}

async function select(id, params) {
  const screen = screens.find(s => s.id === id);
  if (!screen) return;
  const mine = ++generation;
  active = id;
  handlers = new Map();
  renderNav();
  const element = $('main');
  element.replaceChildren();
  const own = new Map();
  const api = {
    element,
    get,
    post,
    params,  // change-1577d969: set by api.open, undefined from the sidebar
    open(screenId, openParams) { if (mine === generation) select(screenId, openParams); },
    on(type, callback) {
      if (mine !== generation) return;
      listen(type);
      if (!own.has(type)) own.set(type, new Set());
      own.get(type).add(callback);
    },
  };
  handlers = own;
  try {
    const module = await import(screen.screen);
    if (mine !== generation) return;
    await module.render(api);
  } catch (err) {
    if (mine === generation) message(`Screen ${screen.label} could not be loaded: ${err.message}`, true);
  }
}

/* ---------- layout, divider, chat toggle ---------- */
function applyLayout() {
  const stack = prefs.layout === 'stack';
  document.body.classList.toggle('stack', stack);
  document.body.style.setProperty('--chf', String(prefs.split));
  for (const b of document.querySelectorAll('#layoutSeg button')) {
    b.classList.toggle('on', b.dataset.layout === prefs.layout);
    b.setAttribute('aria-pressed', String(b.dataset.layout === prefs.layout));
  }
  $('chat').classList.toggle('collapsed', !prefs.chatOpen);
  const toggle = $('chatToggle');
  toggle.textContent = prefs.chatOpen ? (stack ? 'Hide ▾' : 'Hide ›') : (stack ? 'Chat ▴' : 'Chat ‹');
  toggle.setAttribute('aria-expanded', String(prefs.chatOpen));
}

for (const b of document.querySelectorAll('#layoutSeg button')) {
  b.addEventListener('click', () => { prefs.layout = b.dataset.layout; savePrefs(); applyLayout(); });
}

$('chatToggle').addEventListener('click', () => { prefs.chatOpen = !prefs.chatOpen; savePrefs(); applyLayout(); });

$('split').addEventListener('pointerdown', e => {
  e.preventDefault();
  const total = window.innerHeight - $('main').getBoundingClientRect().top;
  const move = ev => {
    const below = window.innerHeight - ev.clientY;
    prefs.split = Math.max(0.15, Math.min(0.85, below / total));
    document.body.style.setProperty('--chf', String(prefs.split));
  };
  const up = () => {
    document.removeEventListener('pointermove', move);
    document.removeEventListener('pointerup', up);
    savePrefs();
  };
  document.addEventListener('pointermove', move);
  document.addEventListener('pointerup', up);
});

/* ---------- start ---------- */
async function start() {
  applyLayout();
  initChat({ element: $('chatBody'), region: $('chat'), get, post, on: onShell });  // change-e534ddb0
  let shell;
  try {
    shell = await get('/api/shell');
  } catch (err) {
    message(`The server did not answer: ${err.message}`, true);
    return;
  }
  $('model').textContent = `${shell.model.name} ${shell.model.version}`;
  $('project').textContent = shell.project;
  $('address').textContent = shell.address;
  document.title = `AI-G&O · ${shell.project}`;
  screens = shell.screens;
  if (!screens.length) {
    renderNav();
    message('No screens installed.', false);
    return;
  }
  select(screens[0].id);
}

start();
