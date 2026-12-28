// Drag, pinch, wheel and keys for one box. The view is { x, y, k }: a point p of the content is drawn at p * k + (x, y).
import { calm } from './dom.js';

const glide = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

/** Keep the content on the screen. limits: { l, t, r, b } of the content, before the scale. */
export function keep(view, [w, h], limits) {
  const side = (at, size, from, to) => {
    const lo = from * view.k, hi = to * view.k;
    return hi - lo <= size ? (size - lo - hi) / 2 : Math.min(0 - lo, Math.max(size - hi, at));
  };
  return { k: view.k, x: side(view.x, w, limits.l, limits.r), y: side(view.y, h, limits.t, limits.b) };
}
/** Change the scale and keep one point of the screen in place. */
export const zoomAt = (view, k, px, py) => ({ k, x: px - (px - view.x) * k / view.k, y: py - (py - view.y) * k / view.k });

export class PanZoom {
  /**
   * frame: the element that receives the gestures. draw(view): show the view. size(): [width, height].
   * range(): [smallest, largest] scale. limits(): the edges of the content, or null.
   * still: true for a picture that takes no gestures.
   * A plain wheel scrolls the page until the reader has clicked in the frame. Ctrl or Cmd with the wheel always zooms.
   */
  constructor(frame, { draw, size, range, limits = () => null, still = false }) {
    Object.assign(this, { frame, draw, size, range, limits, still, view: { x: 0, y: 0, k: 1 }, fingers: new Map(), active: false });
    this.stop = new AbortController();
    if (still) return;
    const on = (target, name, run, more) => target.addEventListener(name, run, { signal: this.stop.signal, ...more });
    on(frame, 'pointerdown', e => this.down(e));
    on(frame, 'pointermove', e => this.move(e));
    for (const name of ['pointerup', 'pointercancel']) on(window, name, e => this.up(e));
    on(window, 'pointerdown', e => { this.active = frame.contains(e.target); });
    on(frame, 'wheel', e => this.wheel(e), { passive: false });
    on(frame, 'dblclick', e => { if (!e.target.closest('button, a, input, [data-still]')) this.zoom(e.shiftKey ? .5 : 2, ...this.at(e)); });
    on(frame, 'keydown', e => this.key(e));
    // Two fingers belong to this box, not to the zoom of the page.
    on(frame, 'touchstart', e => { if (e.touches.length > 1) e.preventDefault(); }, { passive: false });
    on(frame, 'click', e => { if (this.dragged) { e.preventDefault(); e.stopPropagation(); this.dragged = false; } }, { capture: true });
  }
  at(e) { const box = this.frame.getBoundingClientRect(); return [e.clientX - box.left, e.clientY - box.top]; }
  within(k) { const [least, most] = this.range(); return Math.min(most, Math.max(least, k)); }
  /** The view that `set` would really show. */
  settle(view) { const k = this.within(view.k), limits = this.limits(); return limits ? keep({ ...view, k }, this.size(), limits) : { ...view, k }; }
  /** Zoom to a scale around one point. The limit comes first: with a scale that is too large, the point would run away. */
  around(k, px, py) { return zoomAt(this.view, this.within(k), px, py); }
  set(view) {
    this.view = this.settle(view);
    // One finger scrolls the page while the whole content is in view, and drags after that.
    if (!this.still) this.frame.style.touchAction = this.view.k > this.range()[0] * 1.02 ? 'none' : 'pan-y';
    this.draw(this.view);
  }
  /** Glide to a view. Without motion for readers who asked for less of it. */
  go(view, ms = 650) {
    cancelAnimationFrame(this.frameId);
    if (calm() || ms <= 0) { this.set(view); return; }
    const [w, h] = this.size(), a = { ...this.view }, start = performance.now();
    const middle = v => [(w / 2 - v.x) / v.k, (h / 2 - v.y) / v.k], [ax, ay] = middle(a), [bx, by] = middle(view);
    const step = now => {
      const t = Math.min(1, Math.max(0, (now - start) / ms)), s = glide(t);
      // The scale moves in equal ratios. The middle follows it, so that a zoom on one point keeps that point in place.
      const k = a.k * (view.k / a.k) ** s, along = Math.abs(view.k / a.k - 1) < .01 ? s : (1 - a.k / k) / (1 - a.k / view.k);
      const x = ax + (bx - ax) * along, y = ay + (by - ay) * along;
      this.set(t < 1 ? { k, x: w / 2 - x * k, y: h / 2 - y * k } : view);
      if (t < 1) this.frameId = requestAnimationFrame(step);
    };
    this.frameId = requestAnimationFrame(step);
  }
  zoom(by, px = this.size()[0] / 2, py = this.size()[1] / 2, ms = 260) {
    this.go(this.around(this.view.k * by, px, py), ms);
  }

  down(e) {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (e.target.closest('[data-still]')) return;
    cancelAnimationFrame(this.frameId);
    if (!this.fingers.size) { this.dragged = false; this.way = 0; }
    this.fingers.set(e.pointerId, this.at(e));
  }
  move(e) {
    const last = this.fingers.get(e.pointerId);
    if (!last) return;
    const now = this.at(e);
    this.fingers.set(e.pointerId, now);
    if (this.fingers.size === 1) {
      if (e.pointerType === 'touch' && this.frame.style.touchAction === 'pan-y') return;
      this.way += Math.hypot(now[0] - last[0], now[1] - last[1]);
      if (this.way > 4 && !this.dragged) { this.dragged = true; this.frame.setPointerCapture(e.pointerId); }
      if (this.dragged) this.set({ ...this.view, x: this.view.x + now[0] - last[0], y: this.view.y + now[1] - last[1] });
    } else if (this.fingers.size === 2) {
      const other = [...this.fingers].find(([id]) => id !== e.pointerId)[1], span = p => Math.hypot(p[0] - other[0], p[1] - other[1]) || 1;
      const mid = p => [(p[0] + other[0]) / 2, (p[1] + other[1]) / 2], [ax, ay] = mid(last), [bx, by] = mid(now);
      const view = this.around(this.view.k * span(now) / span(last), ax, ay);
      this.dragged = true;
      this.set({ ...view, x: view.x + bx - ax, y: view.y + by - ay });
    }
  }
  up(e) {
    this.fingers.delete(e.pointerId);
    if (this.dragged && !this.fingers.size) setTimeout(() => { this.dragged = false; }); // after the click that follows a drag
  }
  wheel(e) {
    if (!e.ctrlKey && !e.metaKey && !this.active) return;
    e.preventDefault();
    cancelAnimationFrame(this.frameId);
    const lines = e.deltaMode === 1 ? 16 : 1;
    this.set(this.around(this.view.k * Math.exp(-Math.max(-80, Math.min(80, e.deltaY * lines)) * (e.ctrlKey ? .012 : .0035)), ...this.at(e)));
  }
  key(e) {
    if (e.target !== this.frame || e.altKey || e.ctrlKey || e.metaKey) return;
    const { x, y } = this.view, run = {
      ArrowLeft: () => this.go({ ...this.view, x: x + 90 }, 160), ArrowRight: () => this.go({ ...this.view, x: x - 90 }, 160),
      ArrowUp: () => this.go({ ...this.view, y: y + 90 }, 160), ArrowDown: () => this.go({ ...this.view, y: y - 90 }, 160),
      '+': () => this.zoom(1.6), '=': () => this.zoom(1.6), '-': () => this.zoom(1 / 1.6)
    }[e.key];
    if (run) { e.preventDefault(); run(); }
  }
  destroy() { cancelAnimationFrame(this.frameId); this.stop.abort(); }
}
