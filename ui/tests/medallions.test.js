import assert from 'node:assert/strict';
import test from 'node:test';
import { capsule, describe, flagCodes, glyph, medallion, pills } from '../medallions/medallions.js';

const flag = status => ({ code: 'NO', place: 'Voss', status });

test('only confirmed gets an unbroken ring', () => {
  for (const kind of ['origin', 'crossing', 'service']) {
    const trait = status => ({ code: 'NO', war: 'Civil War', status });
    assert.doesNotMatch(glyph(kind, trait('confirmed')), /stroke-dasharray/, kind);
    for (const status of ['inferred', 'tentative', 'probable', 'Confirmed', 'proved', '', undefined]) assert.match(glyph(kind, trait(status)), /stroke-dasharray/, `${kind} ${status}`);
  }
});
test('the sentence says how sure we are', () => {
  assert.equal(describe('origin', flag('confirmed')), 'Born in Voss');
  assert.equal(describe('origin', flag('inferred')), 'Inferred birthplace: Voss');
  assert.equal(describe('origin', flag()), 'Unconfirmed birthplace: Voss');
  for (const status of ['Confirmed', 'proved', 'constructor']) assert.equal(describe('origin', flag(status)), 'Unconfirmed birthplace: Voss', status);
  assert.equal(describe('crossing', { from: 'Bergen', to: 'New York', ship: 'Nordlys', when: '1889', status: 'confirmed' }), 'Crossed from Bergen to New York on the Nordlys, 1889');
  assert.equal(describe('crossing', { status: 'tentative' }), 'Tentative crossing');
  assert.equal(describe('service', { war: 'Civil War', when: '1862', status: 'probable' }), 'Probable service: Civil War, 1862');
});
test('a capsule keeps one order and needs two traits', () => {
  assert.equal(capsule({}), '');
  assert.equal(capsule(undefined), '');
  assert.doesNotMatch(capsule({ origin: flag('confirmed') }), /kit-capsule/);
  const both = capsule({ service: { war: 'Civil War', status: 'confirmed' }, origin: flag('confirmed') });
  assert.match(both, /kit-capsule/);
  assert.ok(both.indexOf('Born in Voss') < both.indexOf('Civil War'));
});
test('text from the data cannot become markup', () => {
  const bad = '"><img src=x onerror=alert(1)>';
  const person = { origin: { code: bad, place: bad, status: bad }, crossing: { from: bad, status: bad }, service: { war: bad, unit: bad, status: bad } };
  for (const html of [capsule(person), pills(person), medallion('origin', person.origin)]) assert.doesNotMatch(html, /<img/);
});
test('no two flags look the same', () => {
  const art = code => glyph('origin', { code, status: 'confirmed' }).replace(/kit-flag-\d+/g, '');
  assert.equal(new Set(flagCodes.map(art)).size, flagCodes.length);
});
test('every flag draws, and an unknown country shows its letters', () => {
  for (const code of flagCodes) {
    assert.match(code, /^[A-Z]{2}(-[A-Z]{3})?$/);
    assert.doesNotMatch(glyph('origin', { code, status: 'confirmed' }), /NaN|undefined|<text/, code);
  }
  assert.match(glyph('origin', { code: 'BR', status: 'confirmed' }), />BR</);
  assert.match(glyph('origin', { code: 'constructor', status: 'confirmed' }), /<text/);
  assert.throws(() => medallion('flag', {}), /Unknown medallion/);
});
