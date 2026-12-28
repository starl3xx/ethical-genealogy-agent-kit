// A map without a map service: outlines on a canvas, places as real buttons, and layers for journeys and old maps.
import { esc, isConfirmed } from '../core/dom.js';
import { PanZoom } from '../core/panzoom.js';
import { claim, declutter } from './labels.js';
import { boxOf, fitBox, toY } from './projection.js';

const TONES = ['sea', 'land', 'coast', 'border', 'ink', 'soft', 'faint', 'paper', 'card', 'accent', 'ship'];
/* Countries appear by size, and leave when the reader is close enough to see only one. */
const COUNTRY_FROM = [0, 0, 1, 3, 6, 10, 16, 24, 30], COUNTRY_TO = 70, STATES = [13, 150], COUNTIES = 60, COUNTY_NAMES = 190;
const CLOSEST = 900, LARGEST = 2600; // pixels for each degree: the scale of a click on merged pins, and the end of the zoom

/** Lines of whole numbers (see build_geography.py) → { points, box } with projected degrees. */
function unpack(line, scale) {
  const points = new Float64Array(line.length), box = [Infinity, Infinity, -Infinity, -Infinity];
  let x = 0, y = 0;
  for (let i = 0; i < line.length; i += 2) {
    x += line[i]; y += line[i + 1];
    const px = x / scale, py = toY(Math.max(-85, Math.min(85, y / scale)));
    points[i] = px; points[i + 1] = py;
    box[0] = Math.min(box[0], px); box[1] = Math.min(box[1], py); box[2] = Math.max(box[2], px); box[3] = Math.max(box[3], py);
  }
  return { points, box };
}
function trace(path, { points }, closed) {
  path.moveTo(points[0], points[1]);
  for (let i = 2; i < points.length; i += 2) path.lineTo(points[i], points[i + 1]);
  if (closed) path.closePath();
}
/** One path for each line, so that lines outside the view cost nothing. */
const strokes = (lines, scale) => lines.map(line => { const shape = unpack(line, scale), path = new Path2D(); trace(path, shape); return { path, box: shape.box }; });

export class PlaceMap {
  /**
   * root: an empty element with a height. world: the content of world.json.
   * counties: { index, load(code) } for the county lines of a state, or nothing. See counties/index.json.
   * still: true for a small picture without gestures or buttons. onPick(place): a click on a place.
   * area: a box [west, south, east, north] that the reader cannot leave. Without it, the whole world is open.
   */
  constructor(root, { world, counties = null, still = false, label = 'Map', onPick = () => {}, area = null }) {
    Object.assign(this, { root, world, counties, still, onPick, area, closest: LARGEST, ends: [-180, 180], places: [], layers: [], pins: new Map(), widths: new Map(), loaded: new Map() });
    root.classList.add('kit-map');
    root.innerHTML = '<canvas aria-hidden="true"></canvas><div class="kit-map-pins"></div>'
      + (still ? '' : '<div class="kit-map-tools" data-still role="group" aria-label="Zoom"><button type="button" data-do="in" aria-label="Zoom in">+</button><button type="button" data-do="out" aria-label="Zoom out">−</button><button type="button" data-do="all" aria-label="Show everything">◱</button></div>');
    root.setAttribute('role', still ? 'img' : 'region');
    root.setAttribute('aria-label', label);
    this.canvas = root.firstChild; this.ctx = this.canvas.getContext('2d'); this.box = root.querySelector('.kit-map-pins');
    const land = new Path2D();
    for (const line of world.land) trace(land, unpack(line, world.scale), true); // one path: a hole, such as the Caspian Sea, needs its coast
    this.shapes = { land, lakes: world.lakes.map(line => { const shape = unpack(line, world.scale), path = new Path2D(); trace(path, shape, true); return { path, box: shape.box }; }),
      borders: strokes(world.borders, world.scale), states: strokes(world.states, world.scale) };
    this.stop = new AbortController();
    const signal = this.stop.signal;
    this.pan = new PanZoom(root, {
      still, draw: () => this.later(), size: () => this.size,
      range: () => [area ? fitBox(area, this.size, { pad: 0 }).k : Math.max(this.size[0] / (this.ends[1] - this.ends[0]), this.size[1] / 300), this.closest],
      limits: () => area ? { l: area[0], r: area[2], t: toY(area[3]), b: toY(area[1]) } : { l: this.ends[0], r: this.ends[1], t: toY(83.5), b: toY(-66) }
    });
    if (!still) root.tabIndex = 0;
    if (!still) root.addEventListener('click', e => {
      const n = e.target.closest('.kit-pin')?.dataset.id, tool = e.target.closest('[data-do]')?.dataset.do;
      if (tool) tool === 'all' ? this.fit(this.home) : this.pan.zoom(tool === 'in' ? 2 : .5);
      if (n !== undefined) this.press(n);
    }, { signal });
    this.watch = new ResizeObserver(() => this.resize());
    this.watch.observe(root);
    const recolor = () => { this.tones = null; this.later(); };
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', recolor, { signal });
    this.theme = new MutationObserver(recolor);
    this.theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class', 'style'] });
    this.size = [root.clientWidth || 600, root.clientHeight || 400];
    this.home = area ?? [-170, -56, 180, 75];
    this.fit(this.home, { ms: 0 });
    this.resize();
  }
  destroy() { this.stop.abort(); this.watch.disconnect(); this.theme.disconnect(); this.pan.destroy(); cancelAnimationFrame(this.waiting); this.root.replaceChildren(); }

  /**
   * places: { id, name, lon, lat, count, status, mark }. Only the status "confirmed" gets a solid pin. See schema.json.
   * A longitude past 180 or -180 is fine: the map goes on there. A journey over the Pacific needs it.
   */
  setPlaces(places) {
    this.places = places.map(p => ({ ...p, id: String(p.id) }));
    const lons = places.map(p => p.lon), west = Math.min(...lons), east = Math.max(...lons);
    this.ends = [west < -180 ? west - 40 : -180, east > 180 ? east + 40 : 180];
    this.box.replaceChildren(); this.pins.clear();
    for (const place of this.places) {
      const pin = document.createElement(this.still ? 'span' : 'button'), sure = isConfirmed(place);
      if (!this.still) pin.type = 'button';
      pin.className = 'kit-pin'; pin.dataset.id = place.id; pin.dataset.sure = sure;
      pin.innerHTML = `<i>${esc(place.mark ?? '')}</i><span>${esc(place.name)}</span>`;
      place.label = [place.name, place.detail, !sure && 'the exact spot is not known'].filter(Boolean).join(', ');
      this.box.append(pin); this.pins.set(place.id, pin);
    }
    this.later();
  }
  /** layer: { under, draw(map), hides(x, y) }. `under: true` goes below the names, for example a sheet of an old map. `hides` is optional: true where the layer has its own names. */
  addLayer(layer) { this.layers.push(layer); this.later(); return layer; }
  removeLayer(layer) { this.layers = this.layers.filter(l => l !== layer); this.later(); }
  /** Show a box [west, south, east, north]. It also becomes the view of the button Show everything, if `home` is true. */
  fit(box, { home = false, pad = this.still ? 26 : 56, most = CLOSEST, ms } = {}) {
    if (home) this.home = box;
    this.shown = box; this.fitting = { pad, most };
    this.pan.go(fitBox(box, this.size, { pad, most }), ms);
  }
  fitPlaces(places = this.places, options) { if (places.length) this.fit(boxOf(places, 1.5), options); }
  select(id) { this.picked = id == null ? null : String(id); this.later(); }
  press(id) {
    const ids = [id, ...this.found?.get(id)?.with ?? []], group = this.places.filter(p => ids.includes(p.id));
    const [west, south, east, north] = boxOf(group, 0), wide = Math.max(east - west, toY(south) - toY(north)), most = Math.min(CLOSEST, this.closest);
    if (this.pan.view.k < most * .95 && wide * most > 24) this.fit(boxOf(group, .02), { pad: 110, most });
    else { // no zoom can part them, so each click opens the next one
      const last = group.findIndex(p => p.id === this.picked);
      this.onPick(last < 0 ? group.find(p => p.id === id) : group[(last + 1) % group.length]);
    }
  }
  /** Degrees → pixels in the frame. */
  at(lon, lat) { const { x, y, k } = this.pan.view; return [lon * k + x, toY(lat) * k + y]; }
  sees(box, turn = 0) { const { x, y, k } = this.pan.view, [w, h] = this.size; return (box[2] + turn) * k + x > 0 && (box[0] + turn) * k + x < w && box[3] * k + y > 0 && box[1] * k + y < h; }

  resize() {
    const size = [this.root.clientWidth, this.root.clientHeight];
    if (!size[0] || !size[1]) return;
    const { x, y, k } = this.pan.view, [w, h] = this.size, fitted = this.pan.settle(fitBox(this.shown, this.size, this.fitting));
    const stayed = Math.abs(fitted.k / k - 1) < .001 && Math.abs(fitted.x - x) < 1 && Math.abs(fitted.y - y) < 1; // the reader did not move the map
    this.size = size;
    this.ratio = Math.min(2, devicePixelRatio || 1);
    [this.canvas.width, this.canvas.height] = size.map(side => Math.round(side * this.ratio));
    this.pan.set(stayed ? fitBox(this.shown, size, this.fitting) : { k, x: x + (size[0] - w) / 2, y: y + (size[1] - h) / 2 });
    this.paint();
  }
  later() { this.waiting ||= requestAnimationFrame(() => { this.waiting = 0; this.paint(); }); }
  /** The tokens of theme.css as colors for the canvas, in the theme of this moment. */
  palette() {
    const probe = this.root.appendChild(document.createElement('i')), read = name => { probe.style.color = `var(--kit-${name})`; return getComputedStyle(probe).color; };
    this.tones = Object.fromEntries(TONES.map(name => [name, read(name)]));
    const look = getComputedStyle(this.root);
    this.fonts = { sans: look.getPropertyValue('--kit-sans') || 'sans-serif', serif: look.getPropertyValue('--kit-serif') || 'serif' };
    probe.remove();
    return this.tones;
  }
  wide(text, font) {
    const key = font + text;
    if (!this.widths.has(key)) { this.ctx.font = font; this.widths.set(key, this.ctx.measureText(text).width); }
    return this.widths.get(key);
  }

  paint() {
    const { ctx, ratio, size: [w, h] } = this, { x, y, k } = this.pan.view, tones = this.tones ?? this.palette();
    const turns = [0, -360, 360].filter(turn => this.sees([-180, toY(84), 180, toY(-84)], turn)), near = this.nearby(k, turns);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = tones.sea; ctx.fillRect(0, 0, w, h);
    for (const turn of turns) { ctx.setTransform(k * ratio, 0, 0, k * ratio, (x + turn * k) * ratio, y * ratio); this.outlines(turn, near); }
    this.pixels();
    for (const layer of this.layers) if (layer.under) { ctx.save(); layer.draw(this); ctx.restore(); }
    this.pixels();
    const boxes = this.setPins();
    this.names(boxes, near, turns);
    for (const layer of this.layers) if (!layer.under) { ctx.save(); layer.draw(this); ctx.restore(); this.pixels(); }
  }
  /** Land, water and borders of one turn of the globe. */
  outlines(turn, near) {
    const { ctx, tones, pan: { view: { k } } } = this, seen = shape => this.sees(shape.box, turn);
    const line = (list, color, wide, dash = []) => { ctx.strokeStyle = color; ctx.lineWidth = wide / k; ctx.setLineDash(dash.map(d => d / k)); for (const s of list) if (seen(s)) ctx.stroke(s.path); };
    ctx.lineJoin = 'round';
    ctx.fillStyle = tones.land; ctx.fill(this.shapes.land, 'evenodd');
    ctx.strokeStyle = tones.coast; ctx.lineWidth = .9 / k; ctx.setLineDash([]); ctx.stroke(this.shapes.land);
    ctx.fillStyle = tones.sea;
    for (const lake of this.shapes.lakes) if (seen(lake)) ctx.fill(lake.path);
    line(this.shapes.lakes, tones.coast, .8);
    ctx.globalAlpha = Math.max(0, Math.min(1, (k - COUNTIES) / 40));
    for (const c of near) line(c.lines, tones.border, .6);
    ctx.globalAlpha = 1;
    if (k > 5) line(this.shapes.states, tones.border, k > COUNTIES ? 1.5 : .8);
    line(this.shapes.borders, tones.faint, 1.2, k > 5 ? [5, 3] : []);
  }
  pixels() { this.ctx.setTransform(this.ratio, 0, 0, this.ratio, 0, 0); this.ctx.setLineDash([]); }

  /** County lines come from the server only when the reader is close to that state. */
  nearby(k, turns) {
    if (!this.counties || k < COUNTIES) return [];
    const out = [];
    for (const [code, [west, south, east, north]] of Object.entries(this.counties.index)) {
      if (!turns.some(turn => this.sees([west, toY(north), east, toY(south)], turn))) continue;
      const known = this.loaded.get(code);
      if (known) { if (known.lines) out.push(known); continue; }
      this.loaded.set(code, {});
      this.counties.load(code).then(data => {
        this.loaded.set(code, { lines: strokes(data.lines, data.scale), names: data.names });
        this.later();
      }, () => {}); // without the file the map still works, only without these lines
    }
    return out;
  }
  setPins() {
    const [w, h] = this.size, font = `500 13px ${this.fonts.sans}`, seen = [];
    for (const p of this.places) {
      const [x, y] = this.at(p.lon, p.lat);
      if (x < -20 || y < -20 || x > w + 20 || y > h + 20) continue;
      const r = p.mark != null ? Math.max(10, this.wide(p.mark, `700 10.5px ${this.fonts.sans}`) / 2 + 5) : Math.min(11, 4.5 + Math.sqrt(p.count ?? 1) * 1.3);
      seen.push({ id: p.id, x, y, r, wide: this.wide(p.name, font) + 8, weight: p.weight ?? p.count ?? 1, first: p.id === this.picked });
    }
    const { found, boxes } = declutter(seen, { near: this.still ? 10 : 15, frame: this.size, taken: this.still ? [] : [[w - 48, 0, w, 126]] }), at = new Map(seen.map(s => [s.id, s]));
    this.found = found;
    for (const [id, pin] of this.pins) {
      const spot = at.get(id), state = found.get(id);
      pin.hidden = !spot || !state.with;
      if (pin.hidden) continue;
      pin.style.transform = `translate(${spot.x.toFixed(1)}px, ${spot.y.toFixed(1)}px)`;
      pin.style.setProperty('--r', `${spot.r.toFixed(1)}px`);
      pin.dataset.side = state.side;
      pin.dataset.more = state.with.length ? `+${state.with.length}` : '';
      const label = this.places.find(p => p.id === id).label + (state.with.length ? `, and ${state.with.length} more close by` : '');
      if (pin.ariaLabel !== label) pin.ariaLabel = label;
      pin.classList.toggle('kit-picked', id === this.picked);
    }
    return boxes;
  }
  names(boxes, near, turns) {
    const { ctx, tones, size: [w, h], pan: { view: { k } } } = this;
    const write = (text, lon, lat, font, color, gap = 0) => { for (const turn of turns) put(text, lon + turn, lat, font, color, gap); };
    const put = (text, lon, lat, font, color, gap) => {
      const [x, y] = this.at(lon, lat), wide = this.wide(text, font) + gap * text.length;
      if (x < wide / 2 || y < 8 || x > w - wide / 2 || y > h - 8 || this.layers.some(l => l.hides?.(x, y)) || !claim(boxes, x, y, wide)) return;
      ctx.font = font; if ('letterSpacing' in ctx) ctx.letterSpacing = `${gap}px`;
      ctx.lineWidth = 3; ctx.strokeStyle = tones.land; ctx.fillStyle = color;
      ctx.globalAlpha = .75; ctx.strokeText(text, x, y); ctx.globalAlpha = 1; ctx.fillText(text, x, y);
    };
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    if (!this.still && k < COUNTRY_TO) for (const [name, lon, lat, rank] of this.world.names) if (k >= (COUNTRY_FROM[rank] ?? 30)) write(name.toUpperCase(), lon, lat, `600 10.5px ${this.fonts.sans}`, tones.soft, 1.2);
    if (k > STATES[0] && k < STATES[1]) for (const [name, lon, lat] of this.world.stateNames) write(name, lon, lat, `italic 500 13px ${this.fonts.serif}`, tones.soft);
    if (k > COUNTY_NAMES) for (const c of near) for (const [name, lon, lat] of c.names) write(name, lon, lat, `italic 500 12px ${this.fonts.serif}`, tones.faint);
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
  }
}
