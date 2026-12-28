// A family as Ahnentafel numbers: person 1 is the start, the father of n is 2n, the mother is 2n + 1.

// Also reads the short forms of GEDCOM files (ABT, EST, CAL, BET, BEF, AFT) and a range, such as 1700–1710.
// A double year, such as 1731/1732, is one exact year in two calendars.
const DOUBT = [['before', /\bbef/i], ['after', /\baft/i], ['about', /\b(abt|about|est|cal|bet|circa|from|ca?\.?\s*(?=\d))|[?~]|\d{4}\s*[^\d\s/].*\d{4}/i]];

export class Family {
  /** data: see ui/fan/schema.json */
  constructor(data) {
    this.data = data;
    this.people = new Map(data.people.map(p => [p.n, p]));
    if (this.people.size !== data.people.length) throw new Error('Two people have the same number n');
  }
  get(n) { return this.people.get(n); }
  has(n) { return this.people.has(n); }
  childOf(n) { return n >> 1; }
  parentsOf(n) { return [n * 2, n * 2 + 1].filter(p => this.people.has(p)); }
  generation(n, from = 1) { return Math.floor(Math.log2(n)) - Math.floor(Math.log2(from)); }
  /** Everyone above `from` whose line down to `from` has no gap. */
  ancestors(from = 1) {
    const found = [];
    for (let row = this.parentsOf(from); row.length; row = row.flatMap(n => this.parentsOf(n))) found.push(...row);
    return found;
  }
  /** The numbers from an ancestor down to `from`, both included. */
  lineTo(n, from = 1) {
    const line = [n];
    while (line.at(-1) > from) line.push(line.at(-1) >> 1);
    return line;
  }
  depth(from = 1) { return Math.max(0, ...this.ancestors(from).map(n => this.generation(n, from))); }
  /** "1896–1983", "about 1812–1870" or "died before 1700". A doubt in the date stays in the text. */
  years(n) {
    const { born, died } = this.get(n);
    const year = event => {
      const found = event?.date?.match(/\d{4}/)?.[0], doubt = DOUBT.find(([, words]) => words.test(event?.date));
      return found && [doubt?.[0], found].filter(Boolean).join(' ');
    };
    const [b, d] = [year(born), year(died)];
    return b && d ? `${b}–${d}` : b ? `born ${b}` : d ? `died ${d}` : '';
  }
  initials(n) {
    const words = this.get(n).name.split(/\s+/).filter(w => /^\p{L}/u.test(w));
    return (words[0]?.[0] ?? '') + (words.length > 1 ? words.at(-1)[0] : '');
  }
}
