import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { Family } from '../core/family.js';
import { colorMode, colorModes } from '../fan/colors.js';
import { bounds, fit, layout, sector } from '../fan/layout.js';

const family = new Family(JSON.parse(readFileSync(new URL('../sample/family.json', import.meta.url))));
const small = (...people) => new Family({ people: people.map(p => typeof p === 'number' ? { n: p, name: `Person ${p}`, evidence: 'record' } : p) });

test('ancestor numbers', () => {
  assert.deepEqual(family.parentsOf(3), [6, 7]);
  assert.deepEqual(family.parentsOf(57), []);
  assert.deepEqual(family.lineTo(57), [57, 28, 14, 7, 3, 1]);
  assert.deepEqual(family.lineTo(28, 7), [28, 14, 7]);
  assert.equal(family.generation(28, 7), 2);
  assert.equal(family.depth(), 5);
  assert.equal(family.ancestors().length, family.people.size - 1);
  assert.deepEqual(small(1, 2, 12).ancestors(), [2], 'a person above a gap is left out');
  assert.throws(() => small(1, 2, 2), /same number/);
});
test('years and initials', () => {
  assert.equal(family.years(1), '1896–1983');
  assert.equal(family.years(11), 'born about 1812');
  const odd = small({ n: 1, name: 'Anna van der Berg' }, { n: 2, name: 'Unknown', died: { date: 'before 1700' } }, { n: 3, name: '(first name lost) Östberg' });
  assert.equal(odd.initials(1), 'AB');
  assert.equal(odd.initials(2), 'U');
  assert.equal(odd.years(1), '');
  assert.equal(odd.years(2), 'died before 1700');
  const year = (born, died) => small({ n: 1, name: 'A', born: { date: born }, died: { date: died } }).years(1);
  assert.equal(year('ABT 1701', '3 Oct 1760'), 'about 1701–1760');
  assert.equal(year('c. 1701', 'AFT 1760'), 'about 1701–after 1760');
  assert.equal(year('BET 1700 AND 1705', '1760?'), 'about 1700–about 1760');
  assert.equal(year('unknown', '1760'), 'died 1760');
  assert.equal(odd.initials(3), 'nÖ');
});
test('cells of one ring never overlap, and parents sit above their child', () => {
  for (const focus of family.people.keys()) {
    const cells = layout(family, focus), rings = new Map();
    for (const c of cells.values()) {
      assert.ok(c.a1 > c.a0 && c.r1 > c.r0);
      assert.doesNotMatch(sector(c), /NaN|undefined/);
      rings.set(c.g, [...(rings.get(c.g) ?? []), c]);
      const child = cells.get(c.n >> 1);
      if (c.g > 1) assert.ok(c.a0 >= child.a0 - 1e-9 && c.a1 <= child.a1 + 1e-9);
      if (c.g > 0) assert.equal(c.r0, child.r1);
    }
    for (const ring of rings.values()) ring.sort((a, b) => a.a0 - b.a0).forEach((c, i) => i && assert.ok(c.a0 >= ring[i - 1].a1 - 1e-9));
    assert.ok(bounds(cells).every(Number.isFinite));
  }
});
test('the depth limit holds', () => {
  assert.equal(Math.max(...[...layout(family, 1, 2).values()].map(c => c.g)), 2);
  assert.equal(layout(small(1)).size, 1);
});
test('a name always fits its cell', () => {
  const measure = text => text.length * .5;
  for (const c of layout(family).values()) if (c.g) {
    const best = fit(c, family.get(c.n).name, family.years(c.n), measure);
    assert.ok(best.size > 3, `${family.get(c.n).name} ${best.size}`);
    assert.equal(best.lines.join(' '), family.get(c.n).name);
  }
});
test('every color mode colors every person, and its key names each color', () => {
  const list = [...family.people.keys()];
  for (const [id, name] of colorModes(family)) {
    const mode = colorMode(id, family), key = mode.key(list);
    assert.equal(mode.name, name);
    assert.ok(key.length > 1, id);
    for (const n of list) assert.match(mode.fill(n), /^light-dark\(oklch\([^)]+\), oklch\([^)]+\)\)$/, `${id} ${n}`);
    for (const row of key) assert.doesNotMatch(row[1], /undefined/);
  }
  for (const id of ['evidence', 'region', 'records', 'crossing']) {
    const mode = colorMode(id, family), colors = new Set(mode.key(list).map(([color]) => color));
    for (const n of list) assert.ok(colors.has(mode.fill(n)), `${id}: the color of ${n} is not in the key`);
  }
  assert.throws(() => colorMode('constructor', family), /Unknown color mode/);
});
test('the key shows only the lines on the chart', () => {
  const key = n => colorMode('line', family).key([n, ...family.ancestors(n)]).map(([, label]) => label);
  assert.deepEqual(key(1), ['Solheim', 'Nygaard', 'Weber', 'MacRae']);
  assert.deepEqual(key(3), ['Weber', 'MacRae']);
  assert.deepEqual(key(12), ['Weber']);
});
test('a proved and an unproved trait never share a color', () => {
  const pair = small({ n: 1, name: 'A' }, { n: 2, name: 'B', crossing: { status: 'confirmed' }, service: { war: 'W', status: 'confirmed' } }, { n: 3, name: 'C', crossing: { status: 'yes' }, service: { war: 'W', status: 'probable' } });
  for (const id of ['crossing', 'service']) assert.equal(new Set([1, 2, 3].map(colorMode(id, pair).fill)).size, 3, id);
});
