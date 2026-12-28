import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { toY } from '../maps/projection.js';
import { Sheet, sheetCredit } from '../overlays/sheets.js';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
globalThis.Image = class { decode() { return this.src.includes('missing') ? Promise.reject(new Error('missing')) : Promise.resolve(); } };
const map = () => ({ layers: [], size: [800, 600], pan: { view: { x: 100, y: 0, k: 10 } }, addLayer(l) { this.layers.push(l); }, removeLayer(l) { this.layers = this.layers.filter(x => x !== l); }, later() {}, sees: () => true });
const paper = { id: 'a', title: 'A <b>', year: '1800', credit: 'Nobody', image: 'a.webp', bounds: [0, -10, 20, 0] };

test('a sheet lies between its degrees', async () => {
  const m = map(), sheet = new Sheet(m, paper, 'a.webp');
  assert.deepEqual(sheet.frame().map(Math.round), [100, 0, 300, Math.round(toY(-10) * 10)]);
  assert.equal(sheet.hides(150, 50), false, 'before the picture is there, the names of today stay');
  await sheet.ready;
  assert.equal(sheet.hides(150, 50), true); assert.equal(sheet.hides(350, 50), false);
  sheet.set({ split: .2 });
  assert.equal(sheet.hides(150, 50), true); assert.equal(sheet.hides(170, 50), false, 'right of the line is the map of today');
  sheet.set({ split: null, empty: x => x < .5 });
  assert.equal(sheet.hides(150, 50), false, 'where the sheet is clear, the names of today stay'); assert.equal(sheet.hides(250, 50), true);
  sheet.set({ strength: .2, empty: () => false });
  assert.equal(sheet.hides(150, 50), false, 'a faint sheet leaves the names of today');
  sheet.remove(); assert.equal(m.layers.length, 0);
  await assert.rejects(new Sheet(m, paper, 'missing.webp').ready);
});
test('the credit escapes text, links only to web pages, and tells the error', () => {
  const html = sheetCredit({ ...paper, url: 'javascript:alert(1)', error: { typicalKm: 1.9, largestKm: 5.2, towns: 32 } });
  assert.doesNotMatch(html, /<b>|<a |javascript/);
  assert.match(html, /typically 1.9 km .* 5.2 km/);
  assert.match(sheetCredit({ ...paper, error: { typicalKm: .001, largestKm: .25 } }), /typically 1 m .* 250 m/);
  assert.doesNotMatch(sheetCredit(paper), /km/);
  for (const id of ['colton-1860', 'illinois-1851']) assert.match(sheetCredit(read(`../overlays/sheets/${id}.json`)), /^<a href="https:.*Library of Congress/);
});
