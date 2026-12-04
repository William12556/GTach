/*
  List and details split for screens with a 'fill' container (requirements
  FR-01-08; change-7517d2b2).
  splitPane(container, list, details, key) places a horizontal divider before
  details. While details has no child elements the divider is hidden and the
  list takes the full height; otherwise the list gets the share s of the
  height below the screen head and details the rest, each scrolling on its
  own. Dragging the divider or the up and down arrow keys set s within 0.15
  to 0.85 (default 0.45); s is remembered per key in browser storage under
  'aigo.split.' + key (defaults without storage). Sizes are set through the
  CSS custom property --split; no inline script or style (CSP).
  Copyright (c) 2026 William Watson. MIT License.
*/

const MIN = 0.15;
const MAX = 0.85;
const DEFAULT = 0.45;
const STEP = 0.05;
const PREFIX = 'aigo.split.';

const clamp = s => Math.round(Math.max(MIN, Math.min(MAX, s)) * 1000) / 1000;

function load(key) {
  let s = null;
  try { s = Number.parseFloat(localStorage.getItem(PREFIX + key)); } catch { s = null; }
  return typeof s === 'number' && s >= MIN && s <= MAX ? s : DEFAULT;
}

function save(key, s) {
  try { localStorage.setItem(PREFIX + key, String(s)); } catch { /* storage unavailable: default next time */ }
}

export function splitPane(container, list, details, key) {
  let share = load(key);

  const bar = document.createElement('div');
  bar.className = 'splitbar';
  bar.tabIndex = 0;
  bar.setAttribute('role', 'separator');
  bar.setAttribute('aria-orientation', 'horizontal');
  bar.setAttribute('aria-label', 'Resize list and details');
  bar.setAttribute('aria-valuemin', String(MIN * 100));
  bar.setAttribute('aria-valuemax', String(MAX * 100));
  details.before(bar);

  function apply() {
    container.style.setProperty('--split', share.toFixed(3));
    bar.setAttribute('aria-valuenow', String(Math.round(share * 100)));
  }

  function set(s) {
    share = clamp(s);
    apply();
  }

  function update() {
    container.classList.toggle('split', details.childElementCount > 0);
  }

  bar.addEventListener('pointerdown', e => {
    e.preventDefault();
    const top = list.getBoundingClientRect().top;
    const height = details.getBoundingClientRect().bottom - top;
    if (height <= 0) return;
    const move = ev => set((ev.clientY - top) / height);
    const up = () => {
      document.removeEventListener('pointermove', move);
      document.removeEventListener('pointerup', up);
      save(key, share);
    };
    document.addEventListener('pointermove', move);
    document.addEventListener('pointerup', up);
  });

  bar.addEventListener('keydown', e => {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
    e.preventDefault();
    set(share + (e.key === 'ArrowUp' ? -STEP : STEP));
    save(key, share);
  });

  new MutationObserver(update).observe(details, { childList: true });
  apply();
  update();
  return { update };
}
