// Six ways to color a fan or a tree. Each mode gives a fill for a person and a key for the reader.
import { isConfirmed } from '../core/dom.js';

/* light-dark() lets the browser switch theme without a redraw. */
const shade = (light, dark) => `light-dark(oklch(${light}), oklch(${dark}))`;
const NONE = shade('.93 .006 110', '.27 .010 140');
const LINE_HUES = [150, 235, 60, 330];

export const EVIDENCE = {
  record: { name: 'In the records', fill: shade('.75 .085 160', '.39 .085 160') },
  reported: { name: 'Reported in print', fill: shade('.80 .070 235', '.41 .070 235') },
  family: { name: 'From family', fill: shade('.85 .085 88', '.43 .085 88') },
  lead: { name: 'Possible link', fill: shade('.90 .045 35', '.33 .045 35') }
};
const COUNTS = [[0, 'None'], [1, '1'], [3, '2–3'], [7, '4–7'], [15, '8–15'], [Infinity, '16 or more']];
const ZERO = shade('.93 .040 70', '.34 .040 70'); // counted, and nothing found: warm, so that it does not look like the neutral color of "not counted"
const countFill = i => i === 0 ? ZERO : i > 0 ? shade(`${(.97 - i * .06).toFixed(2)} ${(i * .020).toFixed(3)} 160`, `${(.25 + i * .05).toFixed(2)} ${(i * .016).toFixed(3)} 160`) : NONE;

const MODES = {
  line(family) {
    // The four grandparents each have a hue. Their ancestors share it and fade with distance.
    const root = n => { while (n > 7) n >>= 1; return n < 4 ? (n === 3 ? 6 : 4) : n; };
    const hue = n => family.data.lines?.[root(n)]?.hue ?? LINE_HUES[root(n) - 4];
    const tone = (n, g) => {
      const far = Math.max(0, g - 1);
      return shade(`${Math.min(.94, .76 + far * .028).toFixed(3)} ${Math.max(.024, .090 - far * .009).toFixed(3)} ${hue(n)}`, `${Math.max(.27, .43 - far * .022).toFixed(3)} ${Math.max(.028, .082 - far * .006).toFixed(3)} ${hue(n)}`);
    };
    return {
      name: 'Family line',
      fill: n => n === 1 ? NONE : tone(n, family.generation(n)),
      key: list => [4, 5, 6, 7].filter(n => family.has(n) && list.some(p => p > 3 && root(p) === n)).map(n => [tone(n, 2), family.data.lines?.[n]?.name ?? family.get(n).name])
    };
  },
  evidence(family) {
    const grade = n => Object.hasOwn(EVIDENCE, family.get(n).evidence ?? '') ? EVIDENCE[family.get(n).evidence] : null;
    return {
      name: 'Evidence',
      fill: n => grade(n)?.fill ?? NONE,
      key: list => [...Object.values(EVIDENCE).filter(e => list.some(n => grade(n) === e)).map(e => [e.fill, e.name]), ...(list.every(grade) ? [] : [[NONE, 'Not graded']])]
    };
  },
  region(family) {
    const regions = family.data.regions ?? [], fill = r => shade(`.82 .075 ${r.hue}`, `.41 .075 ${r.hue}`);
    const of = n => regions.find(r => r.id === family.get(n).born?.region);
    return {
      name: 'Birth region',
      fill: n => of(n) ? fill(of(n)) : NONE,
      key: list => [...regions.filter(r => list.some(n => of(n) === r)).map(r => [fill(r), r.name]), ...(list.every(of) ? [] : [[NONE, 'Not known']])]
    };
  },
  records(family) {
    // Without a number, nobody counted. That is not the same as a count of zero, so it gets its own color and words.
    const step = n => Number.isInteger(family.get(n).records) ? COUNTS.findIndex(([most]) => family.get(n).records <= most) : -1;
    return {
      name: 'Number of records',
      fill: n => countFill(step(n)),
      key: list => [...COUNTS.map(([, label], i) => [countFill(i), label]).filter((_, i) => list.some(n => step(n) === i)), ...(list.some(n => step(n) < 0) ? [[NONE, 'Not counted']] : [])]
    };
  },
  crossing(family) {
    const sure = shade('.75 .095 232', '.45 .105 225'), unsure = shade('.88 .048 230', '.33 .055 225');
    const of = n => family.get(n).crossing;
    return {
      name: 'Crossed an ocean',
      fill: n => !of(n) ? NONE : isConfirmed(of(n)) ? sure : unsure,
      key: () => [[sure, 'Crossed'], [unsure, 'Tentative crossing'], [NONE, 'No known crossing']]
    };
  },
  service(family) {
    const wars = [...new Set([...family.people.values()].map(p => p.service?.war).filter(Boolean))].sort();
    const hue = war => (20 + wars.indexOf(war) * 137.5) % 360; // the golden angle keeps the hues apart
    const fill = (war, sure) => sure ? shade(`.76 .100 ${hue(war)}`, `.45 .100 ${hue(war)}`) : shade(`.89 .050 ${hue(war)}`, `.33 .055 ${hue(war)}`);
    const of = n => family.get(n).service;
    return {
      name: 'War service',
      fill: n => of(n) ? fill(of(n).war, isConfirmed(of(n))) : NONE,
      key: list => [...wars.filter(w => list.some(n => of(n)?.war === w)).map(w => [fill(w, true), w]),
        ...(list.some(n => of(n) && !isConfirmed(of(n))) ? [[null, 'A paler color means probable']] : []), [NONE, 'No known service']]
    };
  }
};
/** [id, name] of every mode, for a menu. */
export const colorModes = family => Object.keys(MODES).map(id => [id, MODES[id](family).name]);

/** { name, fill(n), key(list) }. `key` returns [color, label] rows for the people in `list`. A row without a color is a note. */
export function colorMode(id, family) {
  if (!Object.hasOwn(MODES, id)) throw new Error(`Unknown color mode ${id}`);
  return MODES[id](family);
}
