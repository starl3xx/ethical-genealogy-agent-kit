// A scan as a map: pins, a journey, and a line to compare two pictures of the same place.
// The scan is a small world of its own, so everything for maps/map.js works on it. A place is a pixel of the scan.
import { esc, webPage } from '../core/dom.js';
import { Wipe } from '../core/wipe.js';
import { PlaceMap } from '../maps/map.js';
import { toLat } from '../maps/projection.js';
import { Sheet } from '../overlays/sheets.js';

const NOTHING = { scale: 1, land: [], lakes: [], borders: [], states: [], names: [], stateNames: [] };
const REAL = 900; // pixels for each degree when the scan has its real size

/** A pixel of the scan as the degrees of its small world. The middle of the scan is 0, 0. */
export const spot = ([x, y], [wide, high]) => ({ lon: (x - wide / 2) / REAL, lat: toLat((y - high / 2) / REAL) });

export class Scan extends PlaceMap {
  /**
   * picture: { address, name }. size: [width, height] of the scan on which the pixels were counted. The picture itself
   * may be a smaller copy. other: { address, name }, a second picture of the same rectangle, to compare the two.
   * label, still and onPick: see PlaceMap.
   */
  constructor(root, { picture, other = null, size, at = .5, ...options }) {
    const nw = spot([0, 0], size), se = spot(size, size), bounds = [nw.lon, se.lat, se.lon, nw.lat];
    super(root, { ...options, world: NOTHING, area: bounds });
    root.classList.add('kit-scan');
    this.scanSize = size;
    const lay = ({ address }) => new Sheet(this, { bounds }, address, { strength: 1 });
    if (other) this.right = lay(other);
    this.left = lay(picture);
    if (other) this.wipe = new Wipe(root, { left: picture.name, right: other.name, at, onMove: split => this.left.set({ split }) });
    /** Resolves when every picture is there, and fails when one cannot be loaded. */
    this.ready = Promise.all([this.left.ready, this.right?.ready]).then(() => { this.closest = 2.5 * REAL * this.left.picture.width / size[0]; });
  }
  /** Places or stops with `at: [x, y]`, and `via: [[x, y]]`, in pixels of the scan → the same with degrees, for setPlaces() and Journey. */
  spots(list) {
    const pair = at => { const { lon, lat } = spot(at, this.scanSize); return [lon, lat]; };
    return list.map(({ at, via, ...rest }) => ({ ...rest, ...spot(at, this.scanSize), ...(via && { via: via.map(pair) }) }));
  }
  destroy() { this.wipe?.remove(); super.destroy(); }
}

/** What the picture is, who made it, and who keeps it. */
export function scanCredit({ title, year, credit, url }) {
  const name = esc([title, year].filter(Boolean).join(', '));
  return `${webPage(url) ? `<a href="${esc(url)}">${name}</a>` : name}. ${esc(credit)}.`;
}
