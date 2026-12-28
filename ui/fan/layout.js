// Where every cell of the fan goes. Pure geometry: no page is needed, so Node can test it.

const RAD = Math.PI / 180;
export const CENTER = 66;
const RINGS = [0, 66, 68, 74], OUTER = 98;

/**
 * Cells for the ancestors of `focus`: n → { n, g, a0, a1, r0, r1 }. Angles are degrees from the top.
 * Only known people get a cell, and a line with more known ancestors gets more room.
 */
export function layout(family, focus = 1, depth = 5) {
  const parents = (n, g) => g < depth ? family.parentsOf(n) : [];
  const known = new Map();
  const weigh = (n, g) => {
    if (!known.has(n)) {
      const up = parents(n, g);
      known.set(n, up.length ? up.reduce((sum, p) => sum + weigh(p, g + 1), 0) : [1, 5, 3.2, 2.2, 1.4][g] ?? 1);
    }
    return known.get(n);
  };
  const cells = new Map([[focus, { n: focus, g: 0, a0: -180, a1: 180, r0: 0, r1: CENTER }]]);
  const ends = family.ancestors(focus).filter(n => family.generation(n, focus) <= depth).length;
  const spread = ends <= 1 ? 80 : ends === 2 ? 130 : ends <= 4 ? 170 : 206;
  (function place(n, g, a0, a1, r0) {
    const up = parents(n, g), sum = up.reduce((s, p) => s + weigh(p, g + 1), 0), r1 = r0 + (RINGS[g + 1] ?? OUTER);
    let from = a0;
    for (const p of up) {
      const to = from + (a1 - a0) * weigh(p, g + 1) / sum;
      cells.set(p, { n: p, g: g + 1, a0: from, a1: to, r0, r1 });
      place(p, g + 1, from, to, r1);
      from = to;
    }
  })(focus, 0, -spread / 2, spread / 2, CENTER);
  return cells;
}

export const point = (angle, r) => [r * Math.sin(angle * RAD), -r * Math.cos(angle * RAD)];
export const xy = (angle, r) => point(angle, r).map(v => v.toFixed(2)).join(' ');
export const arc = (a0, a1, r) => `M${xy(a0, r)}A${r.toFixed(2)} ${r.toFixed(2)} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${xy(a1, r)}`;

/** The outline of one cell as an SVG path. */
export function sector({ a0, a1, r0, r1 }) {
  if (a1 - a0 >= 359.9) return `M${xy(0, r1)}A${r1} ${r1} 0 1 1 ${xy(180, r1)}A${r1} ${r1} 0 1 1 ${xy(360, r1)}Z`;
  const big = a1 - a0 > 180 ? 1 : 0;
  return `M${xy(a0, r0)}L${xy(a0, r1)}A${r1} ${r1} 0 ${big} 1 ${xy(a1, r1)}L${xy(a1, r0)}A${r0} ${r0} 0 ${big} 0 ${xy(a0, r0)}Z`;
}

/** The box around all cells, with room for the arrow outside a cell: [left, top, width, height]. */
export function bounds(cells, pad = 13) {
  let [l, t, r, b] = [-CENTER, -CENTER, CENTER, CENTER];
  for (const c of cells.values()) if (c.g) for (let i = 0; i <= 12; i++) for (const radius of [c.r0, c.r1]) {
    const [x, y] = point(c.a0 + (c.a1 - c.a0) * i / 12, radius);
    l = Math.min(l, x); r = Math.max(r, x); t = Math.min(t, y); b = Math.max(b, y);
  }
  return [l - pad, t - pad, r - l + pad * 2, b - t + pad * 2];
}

/** Every way to break words over `count` lines. */
function breaks(words, count) {
  if (count === 1) return [[words.join(' ')]];
  const found = [];
  for (let i = 1; i <= words.length - count + 1; i++) for (const rest of breaks(words.slice(i), count - 1)) found.push([words.slice(0, i).join(' '), ...rest]);
  return found;
}
/** The largest lettering that fits in a cell, along the arc or along the ray. `measure(text)` is the width at size 1. */
export function fit(cell, name, dates, measure) {
  const words = name.split(' '), most = [17, 17, 15.5, 14.5, 13.5][cell.g] ?? 13;
  const deep = cell.r1 - cell.r0, turn = (cell.a1 - cell.a0) * RAD;
  let best = null;
  const attempt = (lines, date, curved) => {
    const tall = lines.length + (date ? .86 : 0), wide = Math.max(...lines.map(measure), date ? measure(date) * .86 : 0);
    const size = curved
      ? Math.min(most, (deep - 13) / (tall * 1.14), (turn * (cell.r0 + deep * .42) - 14) / wide)
      : Math.min(most, (deep - 13) / wide, (turn * (cell.r0 + 10) - 5) / (tall * 1.1));
    const score = size + (date ? (cell.g < 3 ? 2.2 : .9) : 0) + (curved ? 1.4 : 0) - lines.length * .12;
    if (size > 0 && (!best || score > best.score)) best = { lines, date, curved, size, score };
  };
  for (let count = 1; count <= Math.min(4, words.length); count++) for (const lines of breaks(words, count)) for (const date of dates ? [dates, ''] : ['']) {
    if (cell.g < 5) attempt(lines, date, true);
    attempt(lines, date, false);
  }
  return best;
}
