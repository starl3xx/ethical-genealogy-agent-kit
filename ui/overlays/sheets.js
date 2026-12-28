// Old maps on top of today's map. Each sheet is a picture with straight degrees, made by georeference.py.
import { esc, webPage } from '../core/dom.js';
import { Wipe } from '../core/wipe.js';
import { toY } from '../maps/projection.js';

/** A layer for PlaceMap. sheet: the data that georeference.py wrote. address: where the picture is. */
export class Sheet {
  under = true;
  constructor(map, sheet, address, { strength = .9, split = null } = {}) {
    const [west, south, east, north] = sheet.bounds;
    Object.assign(this, { map, sheet, strength, split, box: [west, toY(north), east, toY(south)], picture: new Image() });
    this.picture.src = address;
    /** Resolves when the picture is there, and fails when it cannot be loaded. */
    this.ready = this.picture.decode().then(() => { this.loaded = true; this.empty = this.gaps(); map.later(); });
    map.addLayer(this);
  }
  set(change) { Object.assign(this, change); this.map.later(); }
  /** The sheet in the frame: [left, top, right, bottom] in pixels. */
  frame() {
    const { x, y, k } = this.map.pan.view, [w, n, e, s] = this.box;
    return [w * k + x, n * k + y, e * k + x, s * k + y];
  }
  /** Where the sheet is clear, for example outside the border of a state: a test for a spot from 0 to 1. */
  gaps() {
    try {
      const small = document.createElement('canvas'), w = small.width = 120, h = small.height = Math.max(1, Math.round(120 * this.picture.height / this.picture.width)), ctx = small.getContext('2d');
      ctx.drawImage(this.picture, 0, 0, w, h);
      const { data } = ctx.getImageData(0, 0, w, h);
      return (x, y) => data[(Math.min(h - 1, Math.floor(y * h)) * w + Math.min(w - 1, Math.floor(x * w))) * 4 + 3] < 128;
    } catch { return () => false; } // a picture from another site cannot be read, only shown
  }
  /** Where the old map has its own names, the names of today stay away. */
  hides(x, y) {
    if (!this.loaded || this.strength < .4) return false;
    const [l, t, r, b] = this.frame();
    return x > l && y > t && y < b && x < (this.split == null ? r : Math.min(r, this.split * this.map.size[0])) && !this.empty((x - l) / (r - l), (y - t) / (b - t));
  }
  draw({ ctx, size: [w, h] }) {
    if (!this.loaded || !this.map.sees(this.box)) return;
    const [l, t, r, b] = this.frame();
    if (this.split != null) { ctx.beginPath(); ctx.rect(0, 0, w * this.split, h); ctx.clip(); }
    ctx.globalAlpha = this.strength; ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(this.picture, l, t, r - l, b - t);
  }
  remove() { this.map.removeLayer(this); }
}

const far = km => km < 1 ? `${Math.round(km * 1000)} m` : `${esc(km)} km`;
/** Who made the sheet, where it is kept, and how far off it can be. */
export function sheetCredit(sheet) {
  const title = esc(`${sheet.title}, ${sheet.year}`), { typicalKm, largestKm } = sheet.error ?? {};
  return `${webPage(sheet.url) ? `<a href="${esc(sheet.url)}">${title}</a>` : title}. ${esc(sheet.credit)}.`
    + (typicalKm != null ? ` A place on this sheet is typically ${far(typicalKm)} from its real spot, and at most ${far(largestKm)} in our check.` : '');
}

/**
 * Buttons to choose a sheet, a slider to blend it, and a button for the split line.
 * sheets: [{ ...sheet, address }]. Returns { show(id) }. show(null) is the map of today.
 */
export function sheetControls(root, map, sheets, { today = 'Today' } = {}) {
  root.classList.add('kit-sheets');
  root.innerHTML = `<div role="group" aria-label="Map">${[{ id: '', year: today, title: 'The map of today' }, ...sheets].map(s => `<button type="button" data-sheet="${esc(s.id)}" title="${esc(s.title)}">${esc(s.year)}</button>`).join('')}</div>`
    + '<label>Blend <input type="range" min="10" max="100" value="90"></label><button type="button" data-split aria-pressed="false">Compare side by side</button><p aria-live="polite"></p>';
  const blend = root.querySelector('input'), compare = root.querySelector('[data-split]'), text = root.querySelector('p');
  let layer = null, wipe = null, turn = 0;
  const splitting = on => {
    wipe?.remove(); wipe = null;
    if (on && layer) wipe = new Wipe(map.root, { left: layer.sheet.year, right: today, at: layer.split ?? .5, onMove: split => layer.set({ split }) });
    else layer?.set({ split: null });
    compare.setAttribute('aria-pressed', !!wipe);
  };
  const show = async id => {
    const sheet = sheets.find(s => s.id === id), split = wipe && layer?.split, mine = ++turn;
    splitting(false); layer?.remove(); layer = null;
    root.querySelectorAll('[data-sheet]').forEach(b => b.setAttribute('aria-pressed', b.dataset.sheet === (sheet?.id ?? '')));
    map.root.toggleAttribute('data-sheet', !!sheet);
    blend.disabled = compare.disabled = !sheet;
    text.innerHTML = sheet ? sheetCredit(sheet) : '';
    if (!sheet) return;
    layer = new Sheet(map, sheet, sheet.address, { strength: blend.value / 100, split });
    if (split != null && split !== false) splitting(true);
    try { await layer.ready; } catch {
      if (mine === turn) { await show(null); text.textContent = `The sheet of ${sheet.year} could not be loaded.`; }
    }
  };
  root.addEventListener('click', e => {
    const button = e.target.closest('button');
    if (button?.dataset.sheet !== undefined) show(button.dataset.sheet);
    else if (button) splitting(!wipe);
  });
  blend.addEventListener('input', () => layer?.set({ strength: blend.value / 100 }));
  show(null);
  return { show };
}
