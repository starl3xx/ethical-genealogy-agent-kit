// The fan chart: one person in the middle, their ancestors in rings around them.
import { calm, esc, isConfirmed, isLead } from '../core/dom.js';
import { describe, glyph, traitsOf } from '../medallions/medallions.js';
import { arc, bounds, fit, layout, point, sector, xy } from './layout.js';

const NS = 'http://www.w3.org/2000/svg';
const swing = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
let serial = 0;

export class Fan {
  /** svg: an empty <svg>. onPick(n) runs on a click, Enter or Space. */
  constructor(svg, family, { onPick = () => {}, onTrace = () => {} } = {}) {
    Object.assign(this, { svg, family, onPick, onTrace, id: `kit-fan-${++serial}`, nodes: new Map(), cells: new Map(), fill: () => 'var(--kit-line)' });
    svg.classList.add('kit-fan');
    svg.setAttribute('role', 'group');
    this.pen = document.createElement('canvas').getContext('2d');
    this.widths = new Map();
    this.rim = document.createElementNS(NS, 'path'); // the outline of one cell, above its neighbors
    const at = e => +(e.target.closest?.('[data-n]')?.dataset.n ?? 0);
    svg.addEventListener('click', e => { if (at(e)) onPick(at(e)); });
    svg.addEventListener('keydown', e => this.key(e, at(e)));
    svg.addEventListener('pointerover', e => { if (e.pointerType !== 'touch') this.trace(at(e)); });
    svg.addEventListener('pointerleave', () => this.trace(0));
    svg.addEventListener('focusin', e => { this.trace(at(e)); this.outline(e.target.matches(':focus-visible') ? at(e) : this.picked); });
    svg.addEventListener('focusout', () => { this.trace(0); this.outline(this.picked); });
  }

  /** Draw the ancestors of `focus`. Cells that stay glide to their new place. */
  draw(focus = 1, depth = 5) {
    cancelAnimationFrame(this.frame);
    const before = this.cells, cells = layout(this.family, focus, depth), moving = before.size > 0 && !calm();
    const typing = this.svg.contains(document.activeElement);
    Object.assign(this, { focus, cells });
    for (const [n, node] of this.nodes) if (!cells.has(n)) { node.remove(); this.nodes.delete(n); }
    for (const cell of [...cells.values()].sort((a, b) => a.g - b.g || a.a0 - b.a0)) this.dress(cell);
    this.svg.append(this.rim);
    this.outline(this.picked);
    this.trace(0);
    if (typing) this.nodes.get(focus).focus({ preventScroll: true }); // a cell that moves in the page loses the focus
    const from = new Map([...cells.values()].map(c => [c.n, before.get(c.n) ?? this.seed(c, before)]));
    const boxes = [this.box ?? bounds(cells), bounds(cells)], start = performance.now();
    const step = now => {
      const t = moving ? swing(Math.min(1, (now - start) / 620)) : 1, mix = (a, b) => a + (b - a) * t;
      for (const c of cells.values()) {
        const a = from.get(c.n);
        this.nodes.get(c.n).firstChild.setAttribute('d', sector({ a0: mix(a.a0, c.a0), a1: mix(a.a1, c.a1), r0: mix(a.r0, c.r0), r1: mix(a.r1, c.r1) }));
      }
      this.box = boxes[0].map((v, i) => mix(v, boxes[1][i]));
      this.svg.setAttribute('viewBox', this.box.map(v => v.toFixed(1)).join(' '));
      this.svg.classList.toggle('kit-moving', t < 1);
      if (t < 1) this.frame = requestAnimationFrame(step);
    };
    step(start);
  }
  /** A new cell grows out of the edge of its child. */
  seed(c, before) {
    const child = before.get(this.family.childOf(c.n)), middle = child?.g ? (child.a0 + child.a1) / 2 : (c.a0 + c.a1) / 2, r = child?.g ? child.r1 : c.r0;
    return { a0: middle, a1: middle, r0: r, r1: r };
  }

  /** fill(n) gives a CSS color. See colors.js. */
  recolor(fill) {
    this.fill = fill;
    for (const [n, node] of this.nodes) node.firstChild.style.fill = n === this.focus ? '' : fill(n);
  }
  select(n) {
    this.picked = n;
    this.outline(n);
  }
  outline(n) {
    const cell = this.cells.get(n);
    this.rim.setAttribute('class', `kit-rim${cell?.g && isLead(this.family.get(n)) ? ' kit-lead' : ''}`);
    this.rim.setAttribute('d', cell ? sector(cell) : '');
  }
  /** Light up the line from one ancestor down to the person in the middle. */
  trace(n) {
    if (this.traced === n) return;
    this.traced = n;
    const line = new Set(n && n !== this.focus ? this.family.lineTo(n, this.focus) : []);
    this.svg.classList.toggle('kit-tracing', line.size > 0);
    for (const [k, node] of this.nodes) node.classList.toggle('kit-lit', line.has(k));
    this.onTrace(n);
  }

  dress(cell) {
    const { n, g } = cell, person = this.family.get(n), lead = g > 0 && isLead(person);
    let node = this.nodes.get(n);
    if (!node) {
      node = document.createElementNS(NS, 'g');
      node.dataset.n = n;
      node.setAttribute('role', 'button');
      node.innerHTML = '<path></path><g aria-hidden="true"></g>';
      this.nodes.set(n, node);
    }
    this.svg.append(node); // the order on the page is the order of the Tab key and of the drawing
    node.setAttribute('class', `kit-cell${g ? '' : ' kit-center'}${lead ? ' kit-lead' : ''}`);
    node.setAttribute('tabindex', g ? '-1' : '0');
    node.setAttribute('aria-label', [person.name, this.family.years(n), ...traitsOf(person).map(t => describe(...t)), lead && 'possible link'].filter(Boolean).join(', '));
    node.firstChild.style.fill = g ? this.fill(n) : '';
    node.lastChild.innerHTML = g ? this.letters(cell, person) + this.marks(cell, person) : `<text class="kit-initials" y="9">${esc(this.family.initials(n))}</text>`;
  }
  measure(text) {
    if (!this.widths.has(text)) {
      this.pen.font = `500 20px ${getComputedStyle(this.svg).fontFamily}`;
      this.widths.set(text, this.pen.measureText(text).width / 20);
    }
    return this.widths.get(text);
  }
  letters(cell, person) {
    const count = traitsOf(person).length, room = { ...cell, r0: cell.r0 + (count > 1 ? 16 : count ? 13 : 0) };
    const best = fit(room, person.name, this.family.years(cell.n), t => this.measure(t));
    if (!best || best.size < 5) return '';
    const middle = (cell.a0 + cell.a1) / 2, r = (room.r0 + room.r1) / 2, { size } = best;
    const rows = [...best.lines.map(text => ({ text, size })), ...(best.date ? [{ text: best.date, size: size * .84, date: true }] : [])];
    const tall = rows.reduce((sum, row) => sum + row.size * 1.14, 0);
    let y = -tall / 2;
    const drawn = rows.map((row, i) => {
      y += row.size * 1.14;
      const base = y - row.size * .3, look = `font-size="${row.size.toFixed(2)}"${row.date ? ' class="kit-years"' : ''}`;
      if (!best.curved) return `<text ${look} y="${base.toFixed(2)}">${esc(row.text)}</text>`;
      const half = (cell.a1 - cell.a0) / 2 + 8, id = `${this.id}-${cell.n}-${i}`;
      return `<path id="${id}" fill="none" d="${arc(middle - half, middle + half, r - base)}"/><text ${look}><textPath href="#${id}" startOffset="50%">${esc(row.text)}</textPath></text>`;
    }).join('');
    return best.curved ? drawn : `<g transform="translate(${xy(middle, r)}) rotate(${(middle < 0 ? middle + 90 : middle - 90).toFixed(2)})">${drawn}</g>`;
  }
  marks(cell, person) {
    const traits = traitsOf(person), span = cell.a1 - cell.a0, middle = (cell.a0 + cell.a1) / 2;
    const hidden = this.family.parentsOf(cell.n).filter(p => !this.cells.has(p)).length;
    let out = hidden ? `<path class="kit-more" d="M-4.500 2.500 0-2 4.500 2.500" transform="translate(${xy(middle, cell.r1 + 9)}) rotate(${middle.toFixed(2)})"/>` : '';
    if (!traits.length) return out;
    const width = span * Math.PI / 180 * (cell.r0 + 5), many = traits.length > 1;
    const r = Math.max(2.8, Math.min(many ? 6.2 : 6.6, (width - 5) / (traits.length * 2.3 + .4)));
    const step = r * 2.35, [x, y] = point(middle, cell.r0 + r + 2.6), wide = traits.length * step + 2.2, tall = r * 2 + 3.4;
    // An unbroken or a broken line on the inner edge repeats the ring, for a chart that is seen from far away.
    const [sea] = traits.filter(([kind]) => kind !== 'origin'), pad = Math.min(span * .12, 140 / cell.r0);
    if (sea) out += `<path class="kit-edge" data-kind="${sea[0]}" data-sure="${isConfirmed(sea[1])}" d="${arc(cell.a0 + pad, cell.a1 - pad, cell.r0 + 2)}"/>`;
    return `${out}<g transform="translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${middle.toFixed(2)})">`
      + (many ? `<rect class="kit-band" x="${(-wide / 2).toFixed(2)}" y="${(-tall / 2).toFixed(2)}" width="${wide.toFixed(2)}" height="${tall.toFixed(2)}" rx="${(tall / 2).toFixed(2)}"/>` : '')
      + traits.map(([kind, trait], i) => `<g transform="translate(${((i - (traits.length - 1) / 2) * step).toFixed(2)} 0) scale(${(r / 11).toFixed(3)}) translate(-12 -12)">${glyph(kind, trait)}</g>`).join('') + '</g>';
  }

  /** Up goes to a parent, down to the child, left and right along the ring. */
  key(e, n) {
    if (!n || e.altKey || e.ctrlKey || e.metaKey) return; // leave the shortcuts of the browser alone
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.onPick(n); return; }
    const cell = this.cells.get(n), ring = [...this.cells.values()].filter(c => c.g === cell.g).sort((a, b) => a.a0 - b.a0).map(c => c.n), i = ring.indexOf(n);
    const next = { ArrowUp: this.family.parentsOf(n).find(p => this.cells.has(p)), ArrowDown: n === this.focus ? 0 : this.family.childOf(n), ArrowLeft: ring[i - 1], ArrowRight: ring[i + 1], Home: this.focus };
    if (!(e.key in next)) return;
    e.preventDefault();
    if (!next[e.key]) return;
    for (const node of this.nodes.values()) node.setAttribute('tabindex', '-1');
    const node = this.nodes.get(next[e.key]);
    node.setAttribute('tabindex', '0');
    node.focus({ preventScroll: true });
  }
}
