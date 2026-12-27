// Where to go next, decided the way a person does it: look around for a patch with a lot left to do that is not far off, walk there
// around whatever is in the way, and stay with it until it is done. The trained player gets the way there as senses, and does the
// walking, turning and working itself.
const WIDE = 7, STEP = 1.5, DONE = 0.22, ENOUGH = 0.3;
export const PLAN = ["way_ahead", "way_right", "way_metres", "way_straight", "patch_ahead", "patch_right", "patch_full"];
const AROUND = [-0.7, -0.35, 0, 0.35, 0.7];
/** What can be walked on is the same in every garden of a game, so it is worked out once. */
const grounds = new Map();

function ground(name, half, blocked) {
  const known = grounds.get(name);
  if (known) return known;
  const n = Math.ceil((2 * half) / STEP), free = new Uint8Array(n * n);
  for (let j = 0, i = 0; j < n; j++) for (let k = 0; k < n; k++, i++) {
    const x = (k + 0.5) * STEP - half, z = (j + 0.5) * STEP - half;
    free[i] = AROUND.every((a) => AROUND.every((b) => !blocked(x + a, z + b))) ? 1 : 0; // close enough together to notice a thin post
  }
  const made = { n, free };
  grounds.set(name, made);
  return made;
}

export class Plan {
  /** `much` says how much is left to do at a spot, from 0 to 1. `pull` gives extra metres for a patch that is a poor choice. */
  constructor(name, half, { blocked, much, pull = () => 0 }) {
    Object.assign(this, { half, much, pull }, ground(name, half, blocked));
    this.wide = Math.ceil((2 * half) / WIDE);
    this.full = new Float32Array(this.wide * this.wide);
    this.away = new Float32Array(this.n * this.n); // metres to walk to the patch, from everywhere
    this.trip = new Float32Array(this.n * this.n); // metres to walk from here, to everywhere
    this.line = new Int32Array(this.n * this.n);
    this.waits = new Uint8Array(this.n * this.n);
    this.reset();
  }
  reset() { this.target = -1; this.turn = 0; this.since = 0; this.stale = true; }
  middle(k) { return [((k % this.wide) + 0.5) * WIDE - this.half, (Math.floor(k / this.wide) + 0.5) * WIDE - this.half]; }
  cell(x, z) { const at = (v) => Math.max(0, Math.min(this.n - 1, Math.floor((v + this.half) / STEP))); return at(z) * this.n + at(x); }
  /** The closest cell somebody can stand on. */
  stand(x, z) {
    const c = this.cell(x, z), { n, free } = this;
    if (free[c]) return c;
    const cx = c % n, cz = Math.floor(c / n);
    for (let r = 1; r < 6; r++) for (let b = -r; b <= r; b++) for (let a = -r; a <= r; a++) {
      if (Math.max(Math.abs(a), Math.abs(b)) !== r) continue;
      const i = cx + a, j = cz + b;
      if (i >= 0 && j >= 0 && i < n && j < n && free[j * n + i]) return j * n + i;
    }
    return c;
  }
  /** Fills `out` with the metres to walk from cell `from` to every other one. */
  spread(from, out) {
    const { n, free, line, waits } = this, size = line.length;
    out.fill(1e6); out[from] = 0; line[0] = from; waits[from] = 1;
    for (let a = 0, b = 1, held = 1; held > 0; held--) {
      const c = line[a]; a = (a + 1) % size; waits[c] = 0;
      const x = c % n, z = Math.floor(c / n);
      for (let dz = -1; dz <= 1; dz++) for (let dx = -1; dx <= 1; dx++) {
        const i = x + dx, j = z + dz;
        if ((!dx && !dz) || i < 0 || j < 0 || i >= n || j >= n) continue;
        const to = j * n + i, far = out[c] + STEP * (dx && dz ? 1.414 : 1);
        if (!free[to] || far >= out[to] - 1e-3 || (dx && dz && (!free[z * n + i] || !free[j * n + x]))) continue;
        out[to] = far;
        if (!waits[to]) { waits[to] = 1; line[b] = to; b = (b + 1) % size; held++; }
      }
    }
  }
  look(k) {
    const [x, z] = this.middle(k);
    let n = 0;
    for (const a of [-2.6, 0, 2.6]) for (const b of [-2.6, 0, 2.6]) n += this.much(x + a, z + b);
    this.full[k] = n / 9;
  }
  /** How good a patch is: what is left there for every metre it takes to get to it. */
  value(k) {
    if (this.full[k] < ENOUGH / 3) return 0;
    const [x, z] = this.middle(k), far = this.trip[this.stand(x, z)];
    return far > 1e5 ? 0 : this.full[k] / (far + this.pull(x, z) + 9);
  }
  /** Call once for every decision. */
  think(x, z) {
    const all = this.full.length;
    if (this.stale) { for (let k = 0; k < all; k++) this.look(k); this.stale = false; }
    else for (let i = 0; i < 24; i++) this.look((this.turn = (this.turn + 1) % all));
    if (this.target >= 0) this.look(this.target);
    if (this.target >= 0 && this.full[this.target] >= DONE && ++this.since % 20) return;
    this.spread(this.stand(x, z), this.trip);
    let best = -1, top = 0;
    for (let k = 0; k < all; k++) { const v = this.value(k); if (v > top) { top = v; best = k; } }
    // It only leaves a patch that is not done for one that is clearly better.
    if (best < 0 || best === this.target || (this.target >= 0 && this.full[this.target] >= DONE && this.value(this.target) * 1.8 > top)) return;
    this.target = best; this.since = 0;
    [this.x, this.z] = this.middle(best);
    this.spread(this.stand(this.x, this.z), this.away);
  }
  /** Metres to walk to the patch. */
  metres(x, z) { return this.target < 0 ? 0 : Math.min(150, Math.max(Math.hypot(this.x - x, this.z - z), this.away[this.stand(x, z)])); }
  open(x, z, tx, tz) {
    const far = Math.hypot(tx - x, tz - z), steps = Math.ceil(far / 0.25);
    for (let i = 1; i < steps; i++) if (!this.free[this.cell(x + ((tx - x) * i) / steps, z + ((tz - z) * i) / steps)]) return false;
    return true;
  }
  /** The point to walk to now: the patch itself, or the furthest corner on the way there that can be reached in a straight line. */
  way(x, z) {
    if (this.target < 0) return [x, z, true];
    if (this.open(x, z, this.x, this.z)) return [this.x, this.z, true];
    const { n, away } = this, at = (c) => [((c % n) + 0.5) * STEP - this.half, (Math.floor(c / n) + 0.5) * STEP - this.half];
    let c = this.stand(x, z), seen = c;
    for (let i = 0; i < 60 && away[c] > 0; i++) {
      let next = c;
      const cx = c % n, cz = Math.floor(c / n);
      for (let b = Math.max(0, cz - 1); b <= Math.min(n - 1, cz + 1); b++) for (let a = Math.max(0, cx - 1); a <= Math.min(n - 1, cx + 1); a++) if (away[b * n + a] < away[next]) next = b * n + a;
      if (next === c) break;
      c = next;
      if (!this.open(x, z, ...at(c))) break; // then the middle of its own cell comes first, and from there the next one is free
      seen = c;
    }
    return [...at(seen), false];
  }
  /** The senses above, seen from the player. `toMe` turns a place into metres ahead and to the right. */
  sense(out, i, x, z, toMe) {
    this.think(x, z);
    const [wx, wz, straight] = this.way(x, z), [ahead, right] = toMe(wx, wz), far = Math.hypot(ahead, right) || 1, has = this.target >= 0, [pa, pr] = has ? toMe(this.x, this.z) : [0, 0];
    out[i++] = has ? ahead / far : 0; out[i++] = has ? right / far : 0; out[i++] = Math.min(3, this.metres(x, z) / 20); out[i++] = straight ? 1 : 0;
    out[i++] = Math.max(-2, Math.min(2, pa / 8)); out[i++] = Math.max(-2, Math.min(2, pr / 8)); out[i++] = has ? this.full[this.target] : 0;
    return i;
  }
}
