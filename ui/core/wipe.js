// A line that the reader moves from side to side, to compare two pictures of the same place.
import { esc } from './dom.js';

const hold = at => Math.min(1, Math.max(0, at));

/**
 * frame: the element with both pictures. It must have a position. left and right: short names of the two sides.
 * onMove(at): the place of the line, from 0 (left edge) to 1 (right edge).
 */
export class Wipe {
  constructor(frame, { left, right, at = .5, onMove }) {
    Object.assign(this, { frame, left, onMove });
    this.line = document.createElement('div');
    this.line.className = 'kit-wipe'; this.line.dataset.still = ''; // PanZoom leaves this element alone
    this.line.innerHTML = `<span>${esc(left)}</span><div role="slider" tabindex="0" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(`Line between ${left} and ${right}`)}"></div><span>${esc(right)}</span>`;
    this.knob = this.line.querySelector('[role]');
    this.stop = new AbortController();
    const on = (name, run) => this.line.addEventListener(name, run, { signal: this.stop.signal });
    on('pointerdown', e => { if (e.button) return; e.preventDefault(); this.line.setPointerCapture(e.pointerId); this.held = e.pointerId; this.knob.focus({ preventScroll: true }); });
    on('pointermove', e => { if (this.held === e.pointerId) { const box = frame.getBoundingClientRect(); this.move((e.clientX - box.left) / box.width); } });
    for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) on(name, () => { this.held = null; });
    on('keydown', e => {
      const to = { ArrowLeft: this.at - .02, ArrowDown: this.at - .02, ArrowRight: this.at + .02, ArrowUp: this.at + .02, PageDown: this.at - .1, PageUp: this.at + .1, Home: 0, End: 1 }[e.key];
      if (to === undefined || e.altKey || e.ctrlKey || e.metaKey) return;
      e.preventDefault(); e.stopPropagation(); this.move(to);
    });
    frame.append(this.line);
    this.move(at);
  }
  move(at) {
    this.at = hold(at);
    const part = Math.round(this.at * 100);
    this.line.style.left = `${this.at * 100}%`;
    this.knob.setAttribute('aria-valuenow', part);
    this.knob.setAttribute('aria-valuetext', `${part}% ${this.left}`);
    this.onMove(this.at);
  }
  remove() { this.stop.abort(); this.line.remove(); }
}
