import { Walk, EXTRA, SCORE } from "./walk.mjs";
import { LeafBlower, SENSES, ACTIONS } from "../play/leaf-blower.mjs";
export { SENSES, ACTIONS, EXTRA, SCORE };

const AROUND = 48; // cells each way, 12 m: further than the blower reaches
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
    let best = 30;
    for (const [sx, sz] of on) best = Math.min(best, Math.hypot(x - sx, z - sz));
    w.far[i] = best + 3;
  }
  return w.far;
}
/** The work still to do nearby: leaves times metres to go. Blowing leaves toward a shredder makes it smaller. */
function work(w, far, box) {
  const { count } = w.tap.field, side = w.tap.SIDE;
  let sum = 0;
  for (let z = box[2]; z <= box[3]; z++) for (let i = z * side + box[0], end = z * side + box[1]; i <= end; i++) if (count[i]) sum += count[i] * far[i];
  return sum;
}
const points = {
  before(w) {
    const { tap, me } = w, gx = Math.floor((me.x + tap.HALF) / tap.CELL), gz = Math.floor((me.z + tap.HALF) / tap.CELL), most = tap.SIDE - 1;
    const box = [Math.max(0, gx - AROUND), Math.min(most, gx + AROUND), Math.max(0, gz - AROUND), Math.min(most, gz + AROUND)], far = distances(w);
    return { box, far, key: w.key, work: work(w, far, box), removed: tap.field.removed };
  },
  after(w, was) {
    const gone = Math.max(0, w.tap.field.removed - was.removed);
    distances(w);
    const less = w.key === was.key ? was.work - work(w, w.far, was.box) : 0;
    const reward = Math.max(-1.5, Math.min(1.5, less / 2500));
    // Machines that viewers send clear leaves all over the garden, so the score is about what happens around the player.
    return { count: gone, own: reward * 100, reward };
  },
};
function spoil(tap, random) {
  const f = tap.field;
  if (random() < 0.5) for (let n = Math.floor(random() * 40); n > 0; n--) f.suck((random() * 2 - 1) * 52, (random() * 2 - 1) * 52, 2 + random() * 8, 1e5);
  // Half the time it starts a few steps from a shredder, where what it does pays off soon.
  const s = tap.shredders[Math.floor(random() * tap.shredders.length)].group.position, near = random() < 0.5, way = random() * 2 * Math.PI, far = 4 + random() * 10;
  const p = near ? f.openNear(s.x + Math.cos(way) * far, s.z + Math.sin(way) * far) : f.openNear((random() * 2 - 1) * 52, (random() * 2 - 1) * 52);
  tap.body.position.set(p.x, 0, p.z);
  tap.body.rotation.y = random() * 2 * Math.PI;
}
export class Practice extends Walk { constructor(seed, o = {}) { super("leaf-blower", LeafBlower, seed, { ...o, points, spoil }); } }
