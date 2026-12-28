import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { webPage } from '../core/dom.js';
import { keep, PanZoom, zoomAt } from '../core/panzoom.js';
import { claim, declutter } from '../maps/labels.js';
import { placePage, placesOf } from '../maps/places.js';
import { bend, boxOf, fitBox, toLat, toY } from '../maps/projection.js';
import { isRecorded, itinerary, legsOf, stopsOf, unroll } from '../routes/routes.js';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const near = (a, b, by = 1e-6) => assert.ok(Math.abs(a - b) <= by, `${a} is not ${b}`);

test('the projection goes there and back, and north is up', () => {
  for (const lat of [-80, -33.9, 0, 40.7, 83]) near(toLat(toY(lat)), lat);
  assert.ok(toY(50) < toY(40));
});
test('a fitted box is inside the frame and in the middle', () => {
  const box = [-91, 37, -87, 42.5], { x, y, k } = fitBox(box, [700, 500], { pad: 40 });
  const [l, r, t, b] = [box[0] * k + x, box[2] * k + x, toY(box[3]) * k + y, toY(box[1]) * k + y];
  assert.ok(l >= 39.99 && t >= 39.99 && r <= 660.01 && b <= 460.01);
  near(l + r, 700); near(t + b, 500);
  assert.equal(fitBox(box, [700, 500], { most: 5 }).k, 5);
  assert.ok(Number.isFinite(fitBox(boxOf([{ lon: 1, lat: 1 }]), [10, 10]).k), 'one place in a tiny frame');
});
test('zoom keeps the point under the finger', () => {
  const a = { x: 30, y: -20, k: 4 }, b = zoomAt(a, 9, 200, 120);
  near((200 - a.x) / a.k, (200 - b.x) / b.k); near((120 - a.y) / a.k, (120 - b.y) / b.k);
});
test('content cannot leave the frame', () => {
  const limits = { l: 0, r: 100, t: 0, b: 50 };
  assert.deepEqual(keep({ x: 500, y: -900, k: 10 }, [400, 300], limits), { k: 10, x: 0, y: -200 });
  assert.deepEqual(keep({ x: 0, y: 0, k: 1 }, [400, 300], limits), { k: 1, x: 150, y: 125 }, 'small content sits in the middle');
});
test('at the largest scale the wheel and a pinch leave the map in place', () => {
  const heard = {}, frame = { style: {}, addEventListener: (name, run) => { heard[name] = run; }, getBoundingClientRect: () => ({ left: 0, top: 0 }), setPointerCapture() {} };
  globalThis.window = { addEventListener() {} }; globalThis.cancelAnimationFrame = () => {};
  const pan = new PanZoom(frame, { draw() {}, size: () => [800, 600], range: () => [1, 100] });
  pan.set({ x: -5000, y: -3000, k: 500 });
  assert.deepEqual(pan.view, { x: -5000, y: -3000, k: 100 });
  heard.wheel({ ctrlKey: true, deltaY: -80, clientX: 400, clientY: 300, preventDefault() {} });
  assert.deepEqual(pan.view, { x: -5000, y: -3000, k: 100 });
  const finger = (pointerId, clientX) => ({ pointerId, pointerType: 'touch', clientX, clientY: 300, target: { closest: () => null } });
  heard.pointerdown(finger(1, 300)); heard.pointerdown(finger(2, 500)); heard.pointermove(finger(1, 200));
  assert.deepEqual(pan.view, { x: -5050, y: -3000, k: 100 }, 'only the middle of the fingers moved');
  // A finger that scrolls the page and then gets a second finger starts the pinch where it is now.
  pan.fingers.clear(); pan.set({ x: 0, y: 0, k: 1 });
  assert.equal(frame.style.touchAction, 'pan-y');
  heard.pointerdown(finger(1, 100)); heard.pointermove(finger(1, 160)); heard.pointerdown(finger(2, 560)); heard.pointermove(finger(1, 160));
  assert.deepEqual(pan.view, { x: 0, y: 0, k: 1 });
  const still = { style: {}, addEventListener() { assert.fail('a still picture takes no gestures'); } };
  new PanZoom(still, { draw() {}, size: () => [80, 60], range: () => [1, 100], still: true }).set({ x: 0, y: 0, k: 9 });
  assert.equal(still.style.touchAction, undefined, 'the page still scrolls under a finger on a small map');
  delete globalThis.window; delete globalThis.cancelAnimationFrame;
});
test('close pins merge into the stronger one, and names never overlap', () => {
  const pin = (id, x, y, weight, more = {}) => ({ id, x, y, r: 6, wide: 60, weight, ...more });
  const { found, boxes } = declutter([pin('a', 100, 100, 1), pin('b', 106, 100, 9), pin('c', 150, 100, 5), pin('d', 390, 100, 2)], { frame: [400, 200] });
  assert.deepEqual(found.get('a'), { into: 'b' });
  assert.deepEqual(found.get('b').with, ['a']);
  assert.notEqual(found.get('d').side, 'right', 'a name must not leave the frame');
  for (let i = 4; i < boxes.length; i++) for (let j = 3; j < i; j++) assert.ok(boxes[i][0] >= boxes[j][2] || boxes[j][0] >= boxes[i][2] || boxes[i][1] >= boxes[j][3] || boxes[j][1] >= boxes[i][3]);
  assert.equal(declutter([pin('a', 100, 100, 1, { first: true }), pin('b', 102, 100, 99)]).found.get('b').into, 'a', 'the chosen pin stays');
  assert.equal(declutter([pin('a', 100, 100, 9), pin('b', 104, 100, 1)], { taken: [[106, 95, 400, 105], [0, 95, 94, 105]] }).found.get('a').side, 'below', 'above is where the number of merged pins stands');
  assert.equal(declutter([pin('a', 100, 100, 1)], { taken: [[0, 0, 400, 400]] }).found.get('a').side, '', 'no room, no name');
  const taken = [];
  assert.ok(claim(taken, 50, 50, 40)); assert.ok(!claim(taken, 60, 50, 40)); assert.ok(claim(taken, 160, 50, 40));
});
test('people become places, and a place without a spot is reported', () => {
  const people = [{ n: 1, name: 'A', born: { date: '1850', place: 'X' }, died: { date: '1910', place: 'Y' } }, { n: 2, name: 'B <b>', born: { date: 'about 1820', place: 'X' } }];
  const { places, missing } = placesOf(people, { X: { id: 'x', lon: 1, lat: 2, status: 'approximate' } });
  assert.deepEqual(missing, ['Y']);
  assert.deepEqual(places[0].events.map(e => e.n), [2, 1]);
  assert.match(placePage(places[0]), /exact spot is not known/);
  assert.doesNotMatch(placePage(places[0]), /<b>/);
  const { people: sample } = read('../sample/family.json'), { spots } = read('../sample/places.json');
  assert.deepEqual(placesOf(sample, spots).missing, []);
});
test('only recorded gives a solid line', () => {
  assert.equal(isRecorded({ trip: 'recorded' }), true);
  for (const trip of ['reconstructed', 'Recorded', 'yes', '', undefined]) assert.equal(isRecorded({ trip }), false, String(trip));
});
test('legs, curves and shared stops', () => {
  const stop = (name, lon, lat, more) => ({ name, lon, lat, when: '1861', ...more }), route = { stops: [stop('A', 0, 0), stop('B', 10, 0, { trip: 'recorded' }), stop('A', 0, 0, { via: [[5, 5]] })] };
  const [there, back] = legsOf(route);
  assert.deepEqual(there.points[0], [0, toY(0)]); near(there.points.at(-1)[0], 10);
  assert.equal(back.points.length, 3); assert.equal(back.sure, false);
  const half = pts => pts[12][1];
  assert.ok(half(bend([0, 0], [10, 0])) * half(bend([10, 0], [0, 0])) < 0, 'there and back bend to different sides');
  assert.deepEqual(stopsOf(route).map(p => [p.name, p.mark, p.visits]), [['A', '1, 3', [0, 2]], ['B', '2', [1]]]);
});
test('a journey over the Pacific takes the short way', () => {
  const stop = (lon, more) => ({ name: 'x', lat: 35, when: '1890', lon, ...more }), lons = stops => unroll(stops).map(s => +s.lon.toFixed(1));
  assert.deepEqual(lons([stop(139.6), stop(-122.4)]), [-220.4, -122.4]);
  assert.deepEqual(lons([stop(-122.4), stop(139.6)]), [-122.4, -220.4]);
  assert.deepEqual(lons([stop(5.3), stop(-74)]), [5.3, -74], 'the Atlantic needs nothing');
  assert.deepEqual(unroll([stop(139.6), stop(-122.4, { via: [[179, 40], [-157.9, 21.3]] })])[1].via.map(p => Math.round(p[0])), [-181, -158]);
  const [leg] = legsOf({ stops: [stop(139.6), stop(-122.4)] });
  assert.ok(Math.abs(leg.points.at(-1)[0] - leg.points[0][0]) < 100);
  assert.deepEqual(unroll([]), []);
});
test('a stop without a status is not a confirmed spot, and one open visit opens the whole pin', () => {
  const stop = status => ({ name: 'A', lon: 1, lat: 1, when: '1', status });
  const status = (...list) => stopsOf({ stops: list.map(stop) })[0].status;
  assert.equal(status(undefined), undefined);
  assert.equal(status('confirmed', 'confirmed'), 'confirmed');
  assert.notEqual(status('confirmed', undefined), 'confirmed');
  assert.notEqual(status('approximate', 'confirmed'), 'confirmed');
});
test('the list escapes text and accepts only web pages as links', () => {
  const html = itinerary({ stops: [{ name: '<img src=x>', when: '1', source: 'a' }, { name: 'B', when: '2', source: 'constructor' }] }, { a: { title: 'T', url: 'javascript:alert(1)' } });
  assert.doesNotMatch(html, /<img|javascript:|<a /);
  assert.match(html, /data-trip="start".*data-trip="reconstructed"/s);
  assert.equal(webPage('https://example/page'), 'https://example/page'); assert.equal(webPage('data:text/html,x'), '');
});
test('every stop of the sample journeys has a source, and every trip says how sure it is', () => {
  const { routes, sources } = read('../sample/lincoln.json');
  for (const { stops } of routes) stops.forEach((s, i) => { assert.ok(sources[s.source], s.name); assert.equal(s.trip != null, i > 0, s.name); });
  assert.deepEqual([...new Set(legsOf(routes[0]).map(l => l.sure))], [false]);
  assert.deepEqual([...new Set(legsOf(routes[1]).map(l => l.sure))], [true]);
});
