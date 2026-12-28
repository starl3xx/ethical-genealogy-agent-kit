import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { toY } from '../maps/projection.js';
import { Scan, scanCredit, spot } from '../scans/scan.js';

const read = name => JSON.parse(readFileSync(new URL(`../scans/pictures/${name}.json`, import.meta.url)));

test('a pixel keeps its place: equal steps on the scan are equal steps in the view', () => {
  const size = [10210, 5370], at = p => { const { lon, lat } = spot(p, size); return [lon, toY(lat)]; };
  assert.deepEqual(at([5105, 2685]).map(v => v + 0), [0, 0]);
  const [a, b, c] = [at([0, 0]), at([1000, 1000]), at([2000, 2000])];
  for (const i of [0, 1]) assert.ok(Math.abs(c[i] - 2 * b[i] + a[i]) < 1e-9);
  assert.ok(Math.abs((b[0] - a[0]) - (b[1] - a[1])) < 1e-9, 'a square stays a square');
  assert.ok(a[0] < 0 && a[1] < 0, 'the first pixel is at the top left');
});
test('spots keep every other field, and via becomes degrees too', () => {
  const [stop] = Scan.prototype.spots.call({ scanSize: [900, 900] }, [{ name: 'Depot', at: [900, 450], via: [[450, 450]], trip: 'recorded' }]);
  assert.equal(stop.name, 'Depot'); assert.equal(stop.trip, 'recorded'); assert.equal(stop.at, undefined);
  assert.ok(Math.abs(stop.lon - .5) < 1e-9 && Math.abs(stop.lat) < 1e-9);
  assert.deepEqual(stop.via.flat().map(v => v + 0), [0, 0]);
});
test('the credit escapes text and links only to web pages', () => {
  assert.doesNotMatch(scanCredit({ title: '<b>', year: '1867', credit: '<i>', url: 'javascript:alert(1)' }), /<b>|<i>|<a |javascript/);
  assert.match(scanCredit(read('springfield-1867')), /^<a href="https:\/\/hdl\.loc\.gov.*A\. Ruger, 1867<\/a>\. .*Library of Congress/);
});
