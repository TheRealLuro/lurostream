import { Walk, EXTRA, SCORE, LEVELS } from "./walk.mjs";
import { LeafBlower, SENSES, ACTIONS } from "../play/leaf-blower.mjs";
export { SENSES, ACTIONS, EXTRA, SCORE, LEVELS };

/** Maps of how far every spot is from a shredder. All games in a process share them, because the shredders mostly stand in the same places. */
const maps = new Map();
/** How far every spot is from the nearest working shredder, in metres. */
function distances(w) {
  const { tap } = w, on = tap.shredders.filter((s) => s.working && !s.away).map((s) => [s.group.position.x, s.group.position.z]), key = on.map((p) => p.map((v) => v.toFixed(1))).join();
  if (w.key === key) return w.far;
  w.key = key;
  const known = maps.get(key);
  if (known) return (w.far = known);
  if (maps.size > 40) maps.delete(maps.keys().next().value);
  maps.set(key, (w.far = new Float32Array(tap.SIDE * tap.SIDE)));
  for (let j = 0, i = 0; j < tap.SIDE; j++) for (let k = 0; k < tap.SIDE; k++, i++) {
    const x = (k + 0.5) * tap.CELL - tap.HALF, z = (j + 0.5) * tap.CELL - tap.HALF;
    let best = 8;
    for (const [sx, sz] of on) best = Math.min(best, Math.hypot(x - sx, z - sz));
    w.far[i] = 6 + 0.75 * best; // most of it is for the shredding itself
  }
  return w.far;
}
/**
 * Counts what the player's own blower does: the leaves it shreds, and on the last 8 metres how much closer they came to a shredder. What viewers dump, what the
 * wind moves and what other machines clear is not the player's doing, so it does not count either way.
 */
function credit(w) {
  const { field, events } = w.tap, set = field.set.bind(field), blow = field.blow.bind(field), suck = field.suck.bind(field);
  let mine = false;
  w.moved = 0;
  distances(w);
  const own = (f) => (...a) => { mine = true; try { return f(...a); } finally { mine = false; } };
  field.set = (cell, n) => { if (mine) w.moved += (field.count[cell] - n) * w.far[cell]; set(cell, n); };
  field.blow = own(blow);
  // The blower takes leaves in itself while it is a vacuum or a flamethrower. Everything else that does so is a machine.
  field.suck = (x, z, r, n) => ((events.mods.vacuum || events.mods.flame) && Math.hypot(x - w.me.x, z - w.me.z) < 9 ? own(suck) : suck)(x, z, r, n);
}
const points = {
  before(w) { distances(w); return { moved: w.moved, removed: w.tap.field.removed }; },
  after(w, was) {
    const reward = Math.max(-1.5, Math.min(1.5, (w.moved - was.moved) / 1500));
    return { count: Math.max(0, w.tap.field.removed - was.removed), own: reward * 100, reward };
  },
};
function spoil(tap, random) {
  const f = tap.field;
  if (random() < 0.7) for (let n = Math.floor(random() * 90); n > 0; n--) f.suck((random() * 2 - 1) * 52, (random() * 2 - 1) * 52, 2 + random() * 11, 1e5);
  // The shredders stand somewhere else every time, so it has to look for them. A fifth of the time they are where the game puts them.
  if (random() < 0.8) {
    const put = [];
    for (const s of tap.shredders) for (let i = 0; i < 40; i++) {
      const p = f.openNear((random() * 2 - 1) * 50, (random() * 2 - 1) * 50);
      if (put.every((o) => Math.hypot(o.x - p.x, o.z - p.z) > 9)) { put.push(p); s.place(p.x, p.z, random() * 2 * Math.PI); break; }
    }
  }
  // Half the time it starts a few steps from a shredder, where what it does pays off soon.
  const s = tap.shredders[Math.floor(random() * tap.shredders.length)].group.position, near = random() < 0.5, way = random() * 2 * Math.PI, far = 4 + random() * 10;
  const p = near ? f.openNear(s.x + Math.cos(way) * far, s.z + Math.sin(way) * far) : f.openNear((random() * 2 - 1) * 52, (random() * 2 - 1) * 52);
  tap.body.position.set(p.x, 0, p.z);
  tap.body.rotation.y = random() * 2 * Math.PI;
}
/** For the small picture: from 10, no leaves, to 250, a deep pile. */
const cellAt = (tap, x, z) => 10 + Math.min(240, Math.round(tap.field.at(x, z) * 4));
export class Practice extends Walk { constructor(seed, o = {}) { super("leaf-blower", LeafBlower, seed, { ...o, points, spoil, cellAt, good: [0.5, 50] }); credit(this); } }
