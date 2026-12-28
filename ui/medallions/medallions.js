// Trait medallions: a flag for the birth country, a ship for a crossing, a star for war service.
// A solid ring means confirmed. A dashed ring means inferred, tentative or probable.
import { esc, isConfirmed } from '../core/dom.js';

const RED = 'var(--kit-red)', BLUE = 'var(--kit-blue)', NAVY = 'var(--kit-navy)', GREEN = 'var(--kit-green)';
const GOLD = 'var(--kit-gold)', ORANGE = 'var(--kit-orange)', BLACK = 'var(--kit-black)', WHITE = 'var(--kit-white)';
const SKY = `color-mix(in oklab, ${BLUE}, ${WHITE} 38%)`, MAROON = `color-mix(in oklab, ${RED}, ${BLACK} 38%)`;

/* Every flag is drawn on a 24 × 16 field, with only the shapes that stay readable at 14 pixels. */
const box = (x, y, w, h, fill) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}"/>`;
const rows = (...colors) => colors.map((c, i) => box(0, +(i * 16 / colors.length).toFixed(2), 24, +(16 / colors.length + .1).toFixed(2), c)).join('');
const columns = (...colors) => colors.map((c, i) => box(+(i * 24 / colors.length).toFixed(2), 0, +(24 / colors.length + .1).toFixed(2), 16, c)).join('');
const saltire = (field, color, width) => box(0, 0, 24, 16, field) + `<path d="M-2-1.300 26 17.300M26-1.300-2 17.300" stroke="${color}" stroke-width="${width}"/>`;
const nordic = (field, cross, inner = '') => box(0, 0, 24, 16, field) + box(7, 0, 4, 16, cross) + box(0, 6, 24, 4, cross) + (inner ? box(8.2, 0, 1.6, 16, inner) + box(0, 7.2, 24, 1.6, inner) : '');
const disc = (color, r = 3.6) => `<circle cx="12" cy="8" r="${r}" fill="${color}"/>`;
const wedge = color => `<path d="M0 0 11 8 0 16Z" fill="${color}"/>`;

const FLAGS = {
  AT: rows(RED, WHITE, RED), BE: columns(BLACK, GOLD, RED), BG: rows(WHITE, GREEN, RED),
  CA: box(0, 0, 24, 16, WHITE) + box(0, 0, 6.2, 16, RED) + box(17.8, 0, 6.2, 16, RED) + `<path d="M12 3.600 13.100 6.400 15.700 5.800 14.500 8.500 16.200 9.400 13.200 10.100 12.500 12.400H11.500L10.800 10.100 7.800 9.400 9.500 8.500 8.300 5.800 10.900 6.400Z" fill="${RED}"/>`,
  CH: box(0, 0, 24, 16, RED) + box(10.4, 3.2, 3.2, 9.6, WHITE) + box(7.2, 6.4, 9.6, 3.2, WHITE),
  CZ: rows(WHITE, RED) + wedge(BLUE), DE: rows(BLACK, RED, GOLD), DK: nordic(RED, WHITE), EE: rows(BLUE, BLACK, WHITE),
  ES: rows(RED, GOLD, GOLD, RED), FI: nordic(WHITE, BLUE), FR: columns(BLUE, WHITE, RED),
  'GB-ENG': box(0, 0, 24, 16, WHITE) + box(10.2, 0, 3.6, 16, RED) + box(0, 6.2, 24, 3.6, RED),
  'GB-NIR': saltire(WHITE, RED, 2.8), 'GB-SCT': saltire(NAVY, WHITE, 3.2),
  'GB-WLS': rows(WHITE, GREEN) + disc(RED, 3.3),
  GR: rows(BLUE, WHITE, BLUE, WHITE, BLUE), HU: rows(RED, WHITE, GREEN), IE: columns(GREEN, WHITE, ORANGE),
  IN: rows(ORANGE, WHITE, GREEN) + disc(NAVY, 1.9), IS: nordic(BLUE, WHITE, RED), IT: columns(GREEN, WHITE, RED),
  JM: saltire(GREEN, GOLD, 3) + `<path d="M0 2.400 8.400 8 0 13.600ZM24 2.400 15.600 8 24 13.600Z" fill="${BLACK}"/>`,
  JP: box(0, 0, 24, 16, WHITE) + disc(RED, 4.4), LT: rows(GOLD, GREEN, RED), LU: rows(RED, WHITE, SKY),
  LV: box(0, 0, 24, 16, MAROON) + box(0, 6.4, 24, 3.2, WHITE),
  MX: columns(GREEN, WHITE, RED) + disc(ORANGE, 2), NG: columns(GREEN, WHITE, GREEN), NL: rows(RED, WHITE, BLUE),
  NO: nordic(RED, WHITE, NAVY), PL: rows(WHITE, RED), PT: columns(GREEN, RED, RED), RO: columns(BLUE, GOLD, RED),
  RU: rows(WHITE, BLUE, RED), SE: nordic(BLUE, GOLD),
  SK: rows(WHITE, BLUE, RED) + `<path d="M 5.800 3.800h6.400v4.600q0 2.600-3.200 4-3.200-1.400-3.200-4z" fill="${RED}" stroke="${WHITE}" stroke-width=".9"/>` + box(8.5, 5, 1, 5.8, WHITE) + box(7.2, 6.8, 3.6, 1, WHITE),
  UA: rows(BLUE, GOLD),
  US: rows(RED, WHITE, RED, WHITE, RED, WHITE, RED) + box(0, 0, 11, 9, NAVY)
};
/** Countries with a drawing. Any other code gets a medallion with its letters. */
export const flagCodes = Object.keys(FLAGS);
const flagArt = code => Object.hasOwn(FLAGS, code) ? FLAGS[code] : box(0, 0, 24, 16, WHITE)
  + `<text x="12" y="11.200" text-anchor="middle" font-family="system-ui, sans-serif" font-size="8.600" font-weight="700" fill="${NAVY}">${esc(String(code).slice(-3))}</text>`;

const SHIP = 'M6.200 14.300h11.600l-1.450 2.450h-8.700zM12 14.300V6.800l4.400 5.900H12M12 8.700 8.100 12.700H12';
const STAR = 'M12 5.900l1.750 3.850 4.200.55-3.100 2.900.780 4.150-3.630-2.020-3.630 2.020.780-4.150-3.100-2.900 4.200-.55Z';
let serial = 0;

/** One drawing in a 24 × 24 box, without the <svg>, so that charts can place it. kind: origin, crossing, service. */
export function glyph(kind, trait) {
  const solid = isConfirmed(trait);
  const dash = solid ? '' : ' stroke-dasharray="3.1 2.1"';
  if (kind === 'origin') {
    // An unproved flag is smaller, so that the gap makes the broken ring easy to see.
    const clip = `kit-flag-${++serial}`, r = solid ? 9.8 : 7.9, k = r / 8;
    return `<clipPath id="${clip}"><circle cx="12" cy="12" r="${r}"/></clipPath><g clip-path="url(#${clip})"><g transform="translate(${(12 - 12 * k).toFixed(2)} ${(12 - 8 * k).toFixed(2)}) scale(${k.toFixed(3)})">${flagArt(trait.code)}</g></g>`
      + `<circle cx="12" cy="12" r="10.400" fill="none" stroke="var(--${solid ? 'kit-ink' : 'kit-faint'})" stroke-width="1.500"${dash}/>`;
  }
  const color = `var(--kit-${kind === 'crossing' ? 'ship' : 'star'})`;
  const ink = solid ? `var(--kit-${kind === 'crossing' ? 'ship' : 'star'}-ink)` : color;
  return `<circle cx="12" cy="12" r="10.300" fill="${solid ? color : 'var(--kit-card)'}" stroke="${color}" stroke-width="1.700"${dash}/>`
    + (kind === 'crossing'
      ? `<path d="${SHIP}" fill="none" stroke="${ink}" stroke-width="1.550" stroke-linecap="round" stroke-linejoin="round"/>`
      : `<path d="${STAR}" fill="${solid ? ink : 'none'}" stroke="${solid ? 'none' : ink}" stroke-width="1.400" stroke-linejoin="round"/>`);
}

const KINDS = ['origin', 'crossing', 'service'];
/** The traits that a person has, always in the same order: origin, crossing, service. */
export const traitsOf = person => KINDS.filter(kind => person?.[kind]).map(kind => [kind, person[kind]]);

// A status that the kit does not know, such as "Confirmed" or "proved", must not be read aloud as proof.
const UNSURE = new Map([['inferred', 'Inferred'], ['tentative', 'Tentative'], ['probable', 'Probable']]);
const unsure = trait => UNSURE.get(trait.status) ?? 'Unconfirmed';
/** One plain sentence for a trait. Screen readers and tooltips use it. */
export function describe(kind, trait) {
  const sure = isConfirmed(trait);
  if (kind === 'origin') return `${sure ? 'Born in' : `${unsure(trait)} birthplace:`} ${trait.place || trait.code}`;
  if (kind === 'crossing') {
    const way = [trait.from && `from ${trait.from}`, trait.to && `to ${trait.to}`, trait.ship && `on the ${trait.ship}`].filter(Boolean).join(' ');
    return [`${sure ? 'Crossed' : `${unsure(trait)} crossing`}${way ? ' ' + way : ''}`, trait.when].filter(Boolean).join(', ');
  }
  return [`${sure ? '' : unsure(trait) + ' service: '}${trait.war || 'Military service'}`, trait.unit, trait.when].filter(Boolean).join(', ');
}

/** A single medallion as an SVG string. Give `label: ''` when the text beside it says the same. */
export function medallion(kind, trait, { size = 16, label = describe(kind, trait) } = {}) {
  if (!KINDS.includes(kind)) throw new Error(`Unknown medallion ${kind}`);
  const name = label ? `role="img" aria-label="${esc(label)}"` : 'aria-hidden="true"';
  return `<svg class="kit-medallion" width="${size}" height="${size}" viewBox="0 0 24 24" ${name}>${label ? `<title>${esc(label)}</title>` : ''}${glyph(kind, trait)}</svg>`;
}

/** All medallions of one person. Two or three share a capsule. Returns '' for a person without traits. */
export function capsule(person, { size = 16 } = {}) {
  const traits = traitsOf(person);
  if (!traits.length) return '';
  return `<span class="kit-medallions${traits.length > 1 ? ' kit-capsule' : ''}">${traits.map(([kind, trait]) => medallion(kind, trait, { size })).join('')}</span>`;
}

/** The same traits as pills with words. */
export function pills(person, { size = 16 } = {}) {
  return traitsOf(person).map(([kind, trait]) =>
    `<span class="kit-pill" data-kind="${kind}" data-sure="${isConfirmed(trait)}">${medallion(kind, trait, { size, label: '' })}<span>${esc(describe(kind, trait))}</span></span>`).join('');
}
