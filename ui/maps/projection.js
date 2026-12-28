// Web Mercator, in degrees. x is the longitude. y grows to the south, so that it can be a screen direction.

const RAD = Math.PI / 180;
export const toY = lat => -Math.asinh(Math.tan(lat * RAD)) / RAD;
export const toLat = y => Math.atan(Math.sinh(-y * RAD)) / RAD;

/** [west, south, east, north] around points with lon and lat. `least` is the smallest width and height in degrees. */
export function boxOf(points, least = 1) {
  const span = values => { const lo = Math.min(...values), hi = Math.max(...values), more = Math.max(0, least - (hi - lo)) / 2; return [lo - more, hi + more]; };
  const [w, e] = span(points.map(p => p.lon)), [s, n] = span(points.map(p => p.lat));
  return [w, Math.max(-84, s), e, Math.min(84, n)];
}
/** The view { x, y, k } that shows a whole box in a frame of w × h pixels. k is pixels for each degree of longitude. */
export function fitBox([west, south, east, north], [w, h], { pad = 40, most = Infinity } = {}) {
  const top = toY(north), low = toY(south), room = side => Math.max(20, side - pad * 2);
  const k = Math.min(most, room(w) / (east - west), room(h) / (low - top));
  return { k, x: w / 2 - (west + east) / 2 * k, y: h / 2 - (top + low) / 2 * k };
}
/** Points of a gentle curve from a to b ([x, y] pairs). It bends to the left of the way, so there and back do not overlap. */
export function bend(a, b, bow = .12, steps = 24) {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]], [cx, cy] = [(a[0] + b[0]) / 2 + dy * bow, (a[1] + b[1]) / 2 - dx * bow];
  return Array.from({ length: steps + 1 }, (_, i) => {
    const t = i / steps, u = 1 - t;
    return [u * u * a[0] + 2 * u * t * cx + t * t * b[0], u * u * a[1] + 2 * u * t * cy + t * t * b[1]];
  });
}
