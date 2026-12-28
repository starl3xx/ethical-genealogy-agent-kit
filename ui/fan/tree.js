// The tree: the same family as cards from left to right. A button opens or closes the parents of a card.
import { esc, isLead } from '../core/dom.js';
import { capsule, describe, traitsOf } from '../medallions/medallions.js';

const W = 226, H = 66, GAP = 58, ROW = 14;

export class Tree {
  constructor(root, family, { onPick = () => {} } = {}) {
    Object.assign(this, { root, family, open: new Set(), fill: () => 'var(--kit-line)' });
    root.classList.add('kit-tree');
    root.addEventListener('click', e => {
      const button = e.target.closest('button'), n = +(button?.closest('[data-n]')?.dataset.n ?? 0);
      if (!n) return;
      if (!button.matches('.kit-toggle')) { onPick(n); return; }
      if (!this.open.delete(n)) this.open.add(n);
      this.render();
      root.querySelector(`[data-n="${n}"] .kit-toggle`).focus({ preventScroll: true });
    });
  }
  draw(focus = 1, depth = 3) {
    const typing = this.root.contains(document.activeElement);
    this.focus = focus;
    this.open = new Set([focus, ...this.family.ancestors(focus)].filter(n => this.family.generation(n, focus) < depth));
    this.render();
    if (typing) this.root.querySelector(`[data-n="${focus}"] .kit-who`).focus({ preventScroll: true });
  }
  recolor(fill) {
    this.fill = fill;
    for (const card of this.root.querySelectorAll('[data-n]')) card.style.setProperty('--kit-tone', fill(+card.dataset.n));
  }
  select(n) {
    this.picked = n;
    for (const card of this.root.querySelectorAll('[data-n]')) card.classList.toggle('kit-picked', +card.dataset.n === n);
  }
  render() {
    const cards = [], wires = [];
    let y = 0;
    const place = (n, g) => {
      const up = this.open.has(n) ? this.family.parentsOf(n) : [], rows = up.map(p => [p, place(p, g + 1)]);
      let middle;
      if (rows.length) middle = (rows[0][1] + rows.at(-1)[1]) / 2;
      else { middle = y + H / 2; y += H + ROW; }
      const x = g * (W + GAP);
      for (const [p, to] of rows) {
        const x0 = x + W, x1 = x + W + GAP, bend = x0 + GAP / 2 + 4, q = Math.min(12, Math.abs(to - middle) / 2), s = Math.sign(to - middle);
        wires.push(`<path data-lead="${isLead(this.family.get(p))}" d="${q ? `M${x0} ${middle}H${bend - q}Q${bend} ${middle} ${bend} ${middle + q * s}V${to - q * s}Q${bend} ${to} ${bend + q} ${to}H${x1}` : `M${x0} ${middle}H${x1}`}"/>`);
      }
      cards.push({ n, x, y: middle - H / 2 });
      return middle;
    };
    place(this.focus, 0);
    const width = Math.max(...cards.map(c => c.x)) + W + 24, height = y - ROW;
    this.root.style.cssText = `width:${width}px;height:${height}px`;
    this.root.innerHTML = `<svg aria-hidden="true" width="${width}" height="${height}">${wires.join('')}</svg>${cards.sort((a, b) => a.x - b.x || a.y - b.y).map(c => this.card(c)).join('')}`;
    this.select(this.picked);
  }
  card({ n, x, y }) {
    const person = this.family.get(n), years = this.family.years(n), open = this.open.has(n), lead = n !== this.focus && isLead(person);
    const label = [person.name, years, ...traitsOf(person).map(t => describe(...t)), lead && 'possible link'].filter(Boolean).join(', ');
    return `<div class="kit-card${lead ? ' kit-lead' : ''}" data-n="${n}" style="left:${x}px;top:${y}px;width:${W}px;height:${H}px;--kit-tone:${esc(this.fill(n))}">`
      + `<button type="button" class="kit-who" aria-label="${esc(label)}"><strong>${esc(person.name)}</strong><small>${esc(years || 'Dates unknown')}</small></button>${capsule(person, { size: 15 })}`
      + (this.family.parentsOf(n).length ? `<button type="button" class="kit-toggle" aria-expanded="${open}" aria-label="${open ? 'Hide' : 'Show'} the parents of ${esc(person.name)}">${open ? '−' : '+'}</button>` : '') + '</div>';
  }
}
