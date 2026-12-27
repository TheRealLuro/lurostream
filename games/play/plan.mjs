// Finds the way through a garden, around whatever stands in it. Where to go is decided in route.mjs.
const STEP = 1.5;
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
  constructor(name, half, blocked) {
    Object.assign(this, { half }, ground(name, half, blocked));
    const all = this.n * this.n;
    this.away = new Float32Array(all); // metres to walk to where it is going, from everywhere
    this.trip = new Float32Array(all); // metres to walk from here, to everywhere
    this.line = new Int32Array(all);
    this.waits = new Uint8Array(all);
    this.target = -1;
  }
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
  /** Metres to walk to where it is going. */
  metres(x, z) { return this.target < 0 ? 0 : Math.min(150, Math.max(Math.hypot(this.x - x, this.z - z), this.away[this.stand(x, z)])); }
  open(x, z, tx, tz) {
    const far = Math.hypot(tx - x, tz - z), steps = Math.ceil(far / 0.25);
    for (let i = 1; i < steps; i++) if (!this.free[this.cell(x + ((tx - x) * i) / steps, z + ((tz - z) * i) / steps)]) return false;
    return true;
  }
  /** The point to walk to now: the place itself, or the furthest corner on the way there that can be reached in a straight line. */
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
}
