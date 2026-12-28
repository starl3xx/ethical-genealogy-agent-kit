// From people to places: who was born, lived or died where.
import { esc, isConfirmed } from '../core/dom.js';

const EVENTS = [['born', 'Born here'], ['died', 'Died here']];

/**
 * people: see ui/fan/schema.json. spots: { "Voss, Norway": { id, lon, lat, status } }.
 * Returns the places that somebody has, with { count, events: [{ n, name, kind, date }] }, largest first.
 * A place without a spot is not dropped in silence: it comes back in `missing`.
 */
export function placesOf(people, spots) {
  const found = new Map(), missing = new Set();
  for (const person of people) for (const [kind] of EVENTS) {
    const name = person[kind]?.place;
    if (!name) continue;
    if (!Object.hasOwn(spots, name)) { missing.add(name); continue; }
    if (!found.has(name)) found.set(name, { name, ...spots[name], events: [] });
    found.get(name).events.push({ n: person.n, name: person.name, kind, date: person[kind].date ?? '' });
  }
  const year = event => +(event.date.match(/\d{4}/)?.[0] ?? 9999);
  const places = [...found.values()].map(p => ({ ...p, count: p.events.length, detail: `${p.events.length} ${p.events.length === 1 ? 'event' : 'events'}`, events: p.events.sort((a, b) => year(a) - year(b)) }));
  return { places: places.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)), missing: [...missing] };
}

/** The page of one place, as HTML. link(n) may give an address for a person. */
export function placePage(place, { link = () => '' } = {}) {
  const row = e => { const name = esc(e.name), to = link(e.n); return `<li>${to ? `<a href="${esc(to)}">${name}</a>` : `<strong>${name}</strong>`} <span>${esc(e.date)}</span></li>`; };
  const part = ([kind, title]) => { const list = place.events.filter(e => e.kind === kind); return list.length ? `<h4>${title}</h4><ul>${list.map(row).join('')}</ul>` : ''; };
  return `<article class="kit-place"><h3>${esc(place.name)}</h3>${isConfirmed(place) ? '' : '<p class="kit-doubt">The exact spot is not known. The pin marks the area.</p>'}${EVENTS.map(part).join('')}</article>`;
}
