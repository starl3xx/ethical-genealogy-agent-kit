// Which pins and names have room. Pure, so Node can test it.

const hit = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/**
 * items: { id, x, y, r, wide, weight, first }, in pixels. `wide` is the width of the name. `first` always gets its name.
 * frame: [width, height], so that no name is cut off at the edge. taken: boxes that are in use, such as the zoom buttons.
 * Returns id → { into } for a pin that is too close to a stronger pin, or id → { with: [ids], side } where side is
 * right, left, above, below, or '' when the name has no room. Heavier pins choose first.
 */
export function declutter(items, { near = 15, tall = 17, frame = [Infinity, Infinity], taken = [] } = {}) {
  const found = new Map(), boxes = [], kept = [];
  const order = [...items].sort((a, b) => !!b.first - !!a.first || b.weight - a.weight || a.x - b.x);
  for (const it of order) {
    const host = kept.find(k => Math.hypot(k.x - it.x, k.y - it.y) < Math.max(near, (k.r + it.r) * .72));
    if (host) { found.set(it.id, { into: host.id }); found.get(host.id).with.push(it.id); continue; }
    kept.push(it);
    found.set(it.id, { with: [], side: '' });
    boxes.push([it.x - it.r, it.y - it.r, it.x + it.r, it.y + it.r]);
  }
  kept.forEach((it, i) => {
    const gap = it.r + 4, up = tall / 2;
    const sides = {
      right: [it.x + gap, it.y - up, it.x + gap + it.wide, it.y + up], left: [it.x - gap - it.wide, it.y - up, it.x - gap, it.y + up],
      above: [it.x - it.wide / 2, it.y - gap - tall, it.x + it.wide / 2, it.y - gap], below: [it.x - it.wide / 2, it.y + gap, it.x + it.wide / 2, it.y + gap + tall]
    };
    if (found.get(it.id).with.length) delete sides.above; // the number of merged pins is there
    const inside = Object.keys(sides).filter(side => { const [l, t, r, b] = sides[side]; return l >= 2 && t >= 0 && r <= frame[0] - 2 && b <= frame[1]; });
    const free = inside.find(side => boxes.every((box, j) => j === i || !hit(sides[side], box)) && !taken.some(box => hit(sides[side], box))) ?? (it.first ? inside[0] ?? 'right' : '');
    if (free) { found.get(it.id).side = free; boxes.push(sides[free]); }
  });
  return { found, boxes: [...boxes, ...taken] };
}
/** True when a name fits between the boxes. It then takes its own box. */
export function claim(boxes, x, y, wide, tall = 12) {
  const box = [x - wide / 2 - 3, y - tall / 2 - 2, x + wide / 2 + 3, y + tall / 2 + 2];
  if (boxes.some(other => hit(box, other))) return false;
  boxes.push(box);
  return true;
}
