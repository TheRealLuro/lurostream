// Where to walk, laid out the way a person does a garden: one section after the other, in clean lines right next to each other.
// Strimmer: laps around the edge of a section, closing in, then straight rows up and down what is left in the middle, with the turns on
// grass that is cut already. Leaf Blower: get behind the leaves, face the shredder, and sweep straight towards it, one lane beside the next.
// The trained player gets the line as senses, and does the walking and turning itself.
import { Plan } from "./plan.mjs";

export const ROUTE = ["line_ahead", "line_right", "line_next_ahead", "line_next_right", "line_along", "line_across", "line_off", "line_work", "line_far", ...["walk", "side", "run", "turn", "blow"].map((k) => `drive_${k}`)];
const GAP = 0.5; // metres between the points of a line
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/** Joins places into a line of points `GAP` apart that know which way they go. */
function draw(places, work = 1) {
  const out = [];
  for (let k = 1; k < places.length; k++) {
    const [x, z] = places[k - 1], [tx, tz] = places[k], far = Math.hypot(tx - x, tz - z), n = Math.max(1, Math.round(far / GAP));
    if (far < 1e-6) continue;
    for (let i = 0; i < n; i++) out.push({ x: x + ((tx - x) * i) / n, z: z + ((tz - z) * i) / n, dx: (tx - x) / far, dz: (tz - z) / far, work });
  }
  return out;
}
/** Laps around a rectangle of 2a by 2b metres, closing in, and then rows along its long side. `wide` is what one pass clears. */
export function laps(a, b, wide, reach, bend = 4) {
  const places = [];
  let inset = wide / 2;
  for (; Math.min(a, b) - inset > bend + wide / 2; inset += wide) {
    const p = a - inset, q = b - inset, corner = (cx, cz, from) => { for (let i = 0; i <= 6; i++) { const t = from + (i / 6) * (Math.PI / 2); places.push([cx + bend * Math.cos(t), cz + bend * Math.sin(t)]); } };
    corner(p - bend, -(q - bend), -Math.PI / 2); corner(p - bend, q - bend, 0); corner(-(p - bend), q - bend, Math.PI / 2); corner(-(p - bend), -(q - bend), Math.PI);
  }
  const line = draw(places), core = b - inset + wide / 2, long = a - inset + wide / 2, n = Math.max(1, Math.ceil((2 * core) / wide)), skip = Math.ceil(n / 2), order = [];
  // Every other row, so that a turn is a wide half circle and not a spin on the spot.
  for (let k = 0; k < skip; k++) { order.push(k); if (k + skip < n) order.push(k + skip); }
  order.forEach((row, k) => { const v = -core + ((row + 0.5) * 2 * core) / n, way = k % 2 ? -1 : 1; line.push(...draw([[way * (-long - reach), v], [way * (long - reach + 0.6), v]])); });
  return line;
}

export class Route extends Plan {
  /** `left` says how much there is to do at a spot, from 0 to 1. */
  constructor(name, half, { blocked, left }) {
    super(name, half, blocked);
    this.walked = 0; // metres of line it has done
    this.hint = [0, 0, 0, 0, 0];
    this.reset();
    this.left = left;
    this.ahead = 4.5; // metres it looks ahead along the line. Less makes it swing from side to side
  }
  reset() { this.now = null; this.around = false; this.path = []; this.i = 0; this.target = -1; this.goal = null; this.begun = false; }
  free_(x, z) { return Math.abs(x) < this.half + 1 && Math.abs(z) < this.half + 1 && this.free[this.cell(x, z)]; }
  /** Sends it to a place away from the line, around whatever is in the way. */
  head(x, z) { if (this.goal && Math.hypot(this.goal[0] - x, this.goal[1] - z) < 0.6) return; this.goal = [x, z]; this.x = x; this.z = z; this.target = 0; this.spread(this.stand(x, z), this.away); }
  /** The line itself: where to be a bit further on. It gives the next point, one further on, and how far off the line this is. */
  follow(x, z, ahead = this.ahead) {
    this.choose(x, z);
    const { path } = this;
    if (this.i >= path.length) return null;
    // How far along it is: the closest point just ahead of the last one.
    let near = this.i, best = 1e9;
    for (let k = this.i; k < Math.min(path.length, this.i + (this.begun || !this.square ? 14 : path[this.i].work ? 3 : 7)); k++) { const d = Math.hypot(path[k].x - x, path[k].z - z); if (d < best - 1e-6) { best = d; near = k; } if (path[k + 1]?.gap) break; }
    // Pushed off the line, it joins it again further on. It only walks back to the start of a piece it has not begun.
    const on = best < (this.begun ? 3.5 : path[this.i].work ? 1 : 2);
    this.begun = on;
    if (on) { this.walked += (near - this.i) * GAP; this.i = near; }
    const p = path[this.i], off = (x - p.x) * -p.dz + (z - p.z) * p.dx;
    let to = Math.min(path.length - 1, this.i + Math.round(ahead / GAP)), next = Math.min(path.length - 1, to + Math.round(3 / GAP));
    for (let k = this.i + 1; k <= next; k++) if (path[k].gap) { to = Math.min(to, k - 1); next = Math.min(next, k - 1); break; }
    const far = Math.hypot(path[to].x - x, path[to].z - z);
    if (!on && (far > 5 || !this.open(x, z, path[to].x, path[to].z))) {
      this.head(p.x, p.z);
      const [wx, wz, straight] = this.way(x, z);
      return { x: wx, z: wz, nx: p.x, nz: p.z, dx: p.dx, dz: p.dz, off: 0, work: 0, far: Math.hypot(wx - x, wz - z) + (straight ? 0 : this.away[this.stand(wx, wz)]) };
    }
    if (on && (this.i >= to || path[this.i + 1]?.gap)) { this.i++; this.begun = false; } // the end of a piece
    const last = path[to];
    // At the very end of a piece it looks past it, along the way it goes, so it does not turn on the last step.
    const more = Math.max(0, ahead - (to - this.i) * GAP);
    return { x: last.x + last.dx * more, z: last.z + last.dz * more, nx: path[next].x, nz: path[next].z, dx: p.dx, dz: p.dz, off, work: p.work, far: 0 };
  }
  /** The senses above, seen from the player `me`. The last ones are what the plain driver below would do. */
  sense(out, i, me) {
    const t = (this.now = this.follow(me.x, me.z)), clip = (v) => Math.max(-2, Math.min(2, v));
    this.hint = drive(me, this);
    if (t) {
      const [a, r] = me.toMe(t.x, t.z), [na, nr] = me.toMe(t.nx, t.nz), s = Math.sin(me.yaw), c = Math.cos(me.yaw), d = Math.hypot(a, r) || 1;
      out[i++] = a / d; out[i++] = r / d; out[i++] = clip(na / 6); out[i++] = clip(nr / 6);
      out[i++] = -s * t.dx - c * t.dz; out[i++] = c * t.dx - s * t.dz; out[i++] = clip(t.off); out[i++] = t.work; out[i++] = Math.min(3, t.far / 20);
    } else for (let k = 0; k < 9; k++) out[i++] = 0;
    for (const v of this.hint) out[i++] = v;
    return i;
  }
  /** For practice: what a decision did for the plan. Take a mark before it, and ask afterwards. */
  mark() { return { walked: this.walked, goal: this.goal, far: this.now?.far ?? 0 }; }
  since(was, me) {
    const t = this.follow(me.x, me.z);
    if (!t) return { line: 0, closer: 0, off: 0, work: 0, facing: 1 };
    const facing = -Math.sin(me.yaw) * t.dx - Math.cos(me.yaw) * t.dz;
    return { line: Math.min(0.8, this.walked - was.walked), closer: !t.work && was.far > 0 && was.goal === this.goal ? Math.max(-0.8, Math.min(0.8, was.far - t.far)) : 0, off: t.work ? t.off : 0, work: t.work, facing };
  }
}

const lawns = new Map(); // the lines are the same for every player on a map
/** Sections of a lawn, in laps and rows. */
export class Lawn extends Route {
  constructor(name, half, o) {
    super(name, half, o);
    const { wide = 1.2, reach = 2.95 } = o;
    this.reach = reach;
    if (lawns.has(name)) { this.sections = lawns.get(name); return; }
    lawns.set(name, (this.sections = []));
    for (const [nx, nz] of [[4, 6], [6, 4]]) for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
      const a = half / nx, b = half / nz, cx = -half + (2 * i + 1) * a, cz = -half + (2 * j + 1) * b, along = a >= b;
      const line = laps(Math.max(a, b), Math.min(a, b), wide, reach).map((p) => (along ? { ...p, x: cx + p.x, z: cz + p.z } : { x: cx + p.z, z: cz + p.x, dx: p.dz, dz: p.dx, work: p.work }));
      this.sections.push({ cx, cz, line });
    }
  }
  /** What is left to cut at a point of a line. The blade is ahead of the walker. */
  need(p) { let n = 0; for (const r of [-0.35, 0, 0.35]) n += this.left(p.x + p.dx * this.reach - p.dz * r, p.z + p.dz * this.reach + p.dx * r); return this.free_(p.x, p.z) ? n / 3 : 0; }
  /** The parts of a line that still have work, without bits too short to bother with. */
  pieces(line) {
    const need = line.map((p) => this.need(p)), out = [];
    let from = -1, idle = 0;
    for (let k = 0; k <= line.length; k++) {
      const jump = k > 0 && k < line.length && Math.hypot(line[k].x - line[k - 1].x, line[k].z - line[k - 1].z) > 1.5;
      if (from >= 0 && (k === line.length || jump || !this.free_(line[k].x, line[k].z) || (idle = need[k] > 0.3 ? 0 : idle + 1) > 14)) {
        const to = k - idle; if (to - from >= 5) out.push([from, to]); from = -1; idle = 0;
      }
      if (from < 0 && k < line.length && need[k] > 0.3 && this.free_(line[k].x, line[k].z)) { from = k; idle = 0; }
    }
    return { out, need };
  }
  choose(x, z) {
    // Grass that somebody else has cut meanwhile is left out.
    while (this.i < this.path.length) {
      let k = this.i, n = 0; for (; k < this.path.length && k < this.i + 16; k++) if (this.need(this.path[k]) > 0.3) n++;
      if (n > 1) break;
      this.i = k;
    }
    if (this.i < this.path.length) return;
    this.spread(this.stand(x, z), this.trip);
    let best = null, top = 0;
    for (const s of this.sections) {
      const { out, need } = this.pieces(s.line);
      if (!out.length) continue;
      let work = 0, metres = 0, at = null;
      for (const [a, b] of out) { for (let k = a; k < b; k++) work += need[k]; metres += (b - a) * GAP + (at ? Math.hypot(s.line[a].x - at.x, s.line[a].z - at.z) : 0) + 1; at = s.line[b - 1]; }
      const first = s.line[out[0][0]], trip = this.trip[this.stand(first.x, first.z)];
      const v = trip > 1e5 ? 0 : (work * GAP) / (metres + trip * 1.3 + 12);
      if (v > top) { top = v; best = { s, out }; }
    }
    this.path = []; this.i = 0; this.goal = null; this.begun = false;
    if (!best) return;
    for (const [a, b] of best.out) { const part = best.s.line.slice(a, b).map((p) => ({ ...p })); part[0].gap = this.path.length > 0; this.path.push(...part); }
  }
}

/** Lanes that end at a shredder. */
export class Sweep extends Route {
  constructor(name, half, o) { super(name, half, o); this.mills = o.mills; this.wide = o.wide ?? 3.2; this.last = null; this.square = true; this.ahead = 3; }
  reset() { super.reset(); this.last = null; }
  choose(x, z) {
    if (this.i < this.path.length) return;
    this.spread(this.stand(x, z), this.trip);
    let best = null, top = 0;
    for (const m of this.mills()) for (let k = 0; k < 32; k++) {
      const t = (k / 32) * 2 * Math.PI, ox = Math.cos(t), oz = Math.sin(t);
      let sum = 0;
      for (let r = 2.5; r <= 20; r += 1) {
        const px = m.x + ox * r, pz = m.z + oz * r;
        if (!this.free_(px, pz) && r > 3.5) break;
        for (const s of [-1.3, 0, 1.3]) sum += this.left(px - oz * s, pz + ox * s);
        if (r < 6) continue;
        const sx = m.x + ox * (r + 1.5), sz = m.z + oz * (r + 1.5);
        if (!this.free_(sx, sz)) continue;
        const trip = this.trip[this.stand(sx, sz)]; if (trip > 1e5) continue;
        // The lane beside the last one comes first, so that it works its way around the shredder.
        const beside = this.last && this.last.m === m.id ? Math.abs(wrap(t - this.last.t)) * r : 99, v = (sum / (r + trip + 6)) * (beside < 5 && beside > 1 ? 1.8 : 1);
        if (v > top) { top = v; best = { m, t, r: r + 1.5, ox, oz }; }
      }
    }
    this.path = []; this.i = 0; this.goal = null; this.begun = false;
    if (!best || top < 0.02) return;
    const { m, t, r, ox, oz } = best;
    this.last = { m: m.id, t };
    // It comes round in a half circle onto the lane, from the side it is on, if there is room for that.
    const sx = m.x + ox * r, sz = m.z + oz * r, ROUND = 2.8, turns = [1, -1].map((side) => {
      const cx = sx - oz * side * ROUND, cz = sz + ox * side * ROUND;
      return Array.from({ length: 9 }, (_, i) => { const a = Math.PI * (1 - i / 8); return [cx + oz * side * ROUND * Math.cos(a) + ox * ROUND * Math.sin(a), cz - ox * side * ROUND * Math.cos(a) + oz * ROUND * Math.sin(a)]; });
    }).filter((arc) => arc.every(([px, pz]) => this.free_(px, pz))).sort((p, q) => this.trip[this.stand(...p[0])] - this.trip[this.stand(...q[0])]);
    this.path = [...(turns.length ? draw(turns[0], 0) : []), ...draw([[sx, sz], [m.x + ox * 2.6, m.z + oz * 2.6]])];
  }
}

/** A plain hand-written driver along the line: a yardstick for the trained player, and its first teacher. */
export function drive(me, plan) {
  const t = plan.now;
  if (!t) return [0, 0, 0, 0, -1];
  // A hand is a little late, so it steers for where it will be in a moment.
  const LATE = 0.3, { x: vx, z: vz, turn } = me.speed, yaw = me.yaw + turn * LATE, s = Math.sin(yaw), c = Math.cos(yaw), dx = t.x - me.x - vx * LATE, dz = t.z - me.z - vz * LATE;
  const a = -s * dx - c * dz, r = c * dx - s * dz, err = Math.atan2(r, a), far = Math.max(1.5, Math.hypot(a, r)), fast = Math.max(2, Math.hypot(vx, vz)), flip = me.tap.events.mods.reverse ? -1 : 1;
  // It curves round while it walks. Only for a place inside its own turning circle, or right behind it, it stops and turns on the spot.
  const most = plan.square && t.work ? 0.7 : 1.9, around = (plan.around = Math.abs(err) > (plan.around ? 0.3 : most) || (!t.work && far < 5 * Math.abs(Math.sin(err)) && Math.abs(err) > 0.5));
  const facing = -Math.sin(me.yaw) * t.dx - Math.cos(me.yaw) * t.dz; // it never blows the wrong way
  const rate = around ? Math.sign(err) * Math.min(1, Math.abs(err) * 1.5) : (2 * fast * Math.sin(err)) / far / 1.8;
  const hand = Math.abs(rate) < 0.05 ? 0 : Math.max(-1, Math.min(1, rate)); // small errors are left alone
  return [around ? (flip > 0 ? -0.75 : 0) : flip, 0, Math.abs(err) < 0.25 ? 1 : Math.abs(err) > 0.6 ? -1 : 0, hand * flip, !t.work ? -1 : !plan.square ? 1 : facing > 0.9 && !around ? 1 : facing < 0.75 ? -1 : 0]; // -0.75 and 0 let go of the walking key, which holds on in between
}
