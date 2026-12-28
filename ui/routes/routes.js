// Journeys on the map. A solid line is a recorded trip: a source names both ends. A dashed line is reconstructed.
// Between two stops the curve shows the order of the stops, not the road. Give `via` points for a known path.
import { esc, webPage } from '../core/dom.js';
import { bend, toY } from '../maps/projection.js';

/** Only `recorded` counts. A missing or unknown word is shown as reconstructed. */
export const isRecorded = stop => stop?.trip === 'recorded';
const key = s => `${s.lon.toFixed(3)},${s.lat.toFixed(3)}`;

/** The legs of a route: { from, to, i, sure, points }. `i` is the number of the stop at the end. Points are projected degrees. */
export function legsOf(route) {
  return route.stops.slice(1).map((to, i) => {
    const from = route.stops[i], a = [from.lon, toY(from.lat)], b = [to.lon, toY(to.lat)];
    const points = to.via?.length ? [a, ...to.via.map(([lon, lat]) => [lon, toY(lat)]), b] : bend(a, b);
    return { from, to, i: i + 1, sure: isRecorded(to), points };
  });
}
/** Pins for the stops. Two visits to one place share a pin with both numbers. */
export function stopsOf(route) {
  const pins = new Map();
  route.stops.forEach((stop, i) => {
    const pin = pins.get(key(stop));
    if (pin) { pin.visits.push(i); pin.mark += `, ${i + 1}`; pin.detail += `; ${stop.when}`; }
    else pins.set(key(stop), { id: `stop-${i}`, name: stop.name, lon: stop.lon, lat: stop.lat, status: stop.status ?? 'confirmed', mark: `${i + 1}`, detail: stop.when, visits: [i], weight: 1000 - i });
  });
  return [...pins.values()];
}

/** A layer for PlaceMap. */
export class Journey {
  constructor(map, route, { onStop = () => {} } = {}) {
    Object.assign(this, { map, route, onStop, legs: legsOf(route), pins: stopsOf(route), now: null });
    map.setPlaces(this.pins);
    map.onPick = pin => this.go(pin.visits.find(i => i > (this.now ?? -1)) ?? pin.visits[0]); // a second click shows the second visit
    map.addLayer(this);
  }
  /** Show one stop, or all of them with null. The trip up to that stop stays bright. */
  go(i, { move = true } = {}) {
    this.now = i;
    const pin = this.pins.find(p => p.visits.includes(i));
    this.map.select(pin?.id ?? null);
    if (move) {
      const near = i == null ? this.route.stops : [this.route.stops[i - 1], this.route.stops[i]].filter(Boolean);
      this.map.fitPlaces(near, { home: i == null, pad: i == null ? 56 : 120, most: 90 });
    }
    this.onStop(i);
  }
  remove() { this.map.removeLayer(this); this.map.setPlaces([]); }

  draw({ ctx, tones, pan: { view: { x, y, k } } }) {
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (const leg of this.legs) {
      const points = leg.points.map(([px, py]) => [px * k + x, py * k + y]), done = this.now == null || leg.i <= this.now, here = leg.i === this.now;
      const way = new Path2D(); points.forEach((p, i) => i ? way.lineTo(...p) : way.moveTo(...p));
      ctx.globalAlpha = done ? 1 : .3;
      ctx.setLineDash([]); ctx.strokeStyle = tones.card; ctx.lineWidth = here ? 7 : 5; ctx.stroke(way);
      ctx.setLineDash(leg.sure ? [] : [2, 7]); ctx.strokeStyle = tones.accent; ctx.lineWidth = here ? 3.6 : 2.4; ctx.stroke(way);
      this.arrow(ctx, points, tones, here ? 6.5 : 5);
    }
  }
  /** An arrow in the middle, when the leg is long enough to show it. */
  arrow(ctx, points, tones, r) {
    const steps = points.slice(1).map((p, i) => Math.hypot(p[0] - points[i][0], p[1] - points[i][1])), all = steps.reduce((a, b) => a + b, 0);
    if (all < 52) return;
    let rest = all / 2, i = 0;
    while (rest > steps[i]) rest -= steps[i++];
    const [a, b] = [points[i], points[i + 1]], t = rest / steps[i], turn = Math.atan2(b[1] - a[1], b[0] - a[0]);
    ctx.save(); ctx.translate(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t); ctx.rotate(turn); ctx.setLineDash([]);
    ctx.beginPath(); ctx.moveTo(r * 1.2, 0); ctx.lineTo(-r, -r); ctx.lineTo(-r * .5, 0); ctx.lineTo(-r, r); ctx.closePath();
    ctx.lineWidth = 3; ctx.strokeStyle = tones.card; ctx.stroke(); ctx.fillStyle = tones.accent; ctx.fill(); ctx.restore();
  }
}

/** The stops as a list with dates. sources: { id: { title, url } }. */
export function itinerary(route, sources = {}) {
  return `<ol class="kit-stops">${route.stops.map((stop, i) => {
    const source = Object.hasOwn(sources, stop.source ?? '') ? sources[stop.source] : null, title = esc(source?.title ?? stop.source);
    const cite = webPage(source?.url) ? `<a href="${esc(source.url)}">${title}</a>` : title;
    return `<li data-trip="${i ? (isRecorded(stop) ? 'recorded' : 'reconstructed') : 'start'}"><button type="button" data-stop="${i}"><strong>${esc(stop.name)}</strong> <span>${esc(stop.when)}</span></button>`
      + `${stop.note ? `<p>${esc(stop.note)}</p>` : ''}${cite ? `<p class="kit-cite">Source: ${cite}</p>` : ''}</li>`;
  }).join('')}</ol>`;
}
