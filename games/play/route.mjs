// Where to walk, laid out the way a person does a garden: one section after the other, in clean lines right next to each other.
// Both are how the owner plays. Strimmer: long straight rows, half the lawn long, one right beside the other. Leaf Blower: circles around a
// shredder that push the leaves in, and then the shredder is carried to the next patch.
// The trained player gets the line as senses, and does the walking and turning itself.
import { Plan } from "./plan.mjs";

export const ROUTE = ["row_ahead", "row_right", "row_next_ahead", "row_next_right", "row_along", "row_across", "row_off", "row_work", "row_far", ...["walk", "side", "run", "turn", "blow"].map((k) => `drive_${k}`)];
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
/** Rows along the long side of a rectangle of 2a by 2b metres, each right beside the last one. `wide` is what one pass clears. */
export function rows(a, b, wide, reach) {
  const line = [], n = Math.max(1, Math.ceil((2 * b) / wide));
  for (let k = 0; k < n; k++) { const v = -b + ((k + 0.5) * 2 * b) / n, way = k % 2 ? -1 : 1; line.push(...draw([[way * (-a - reach), v], [way * (a - reach + 0.6), v]])); }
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
  sense(out, i, me, hint) {
    const t = (this.now = this.follow(me.x, me.z)), clip = (v) => Math.max(-2, Math.min(2, v));
    this.hint = hint ?? drive(me, this);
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
/** Sections of a lawn, half its length each, in rows. */
export class Lawn extends Route {
  constructor(name, half, o) {
    super(name, half, o);
    const { wide = 1.2, reach = 2.95 } = o;
    this.ahead = 6; // looking less far ahead makes it swing from side to side on a long row
    this.reach = reach;
    if (lawns.has(name)) { this.sections = lawns.get(name); return; }
    lawns.set(name, (this.sections = []));
    for (const [nx, nz] of [[2, 6], [6, 2]]) for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
      const a = half / nx, b = half / nz, cx = -half + (2 * i + 1) * a, cz = -half + (2 * j + 1) * b, along = a >= b;
      const line = rows(Math.max(a, b), Math.min(a, b), wide, reach).map((p) => (along ? { ...p, x: cx + p.x, z: cz + p.z } : { x: cx + p.z, z: cz + p.x, dx: p.dz, dz: p.dx, work: p.work }));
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

export const HERD = ROUTE.map((n) => n.replace(/^row_/, "ring_"));
const REACH = 8, THICK = 12, BEHIND = 0.8, BLOCK = 2, NEAR = 3.1, turnTo = (me, x, z) => -wrap(Math.atan2(-(x - me.x), -(z - me.z)) - me.yaw);
/**
 * Leaf Blower the way the owner plays it: go round a shredder close by, face it, and push the leaves in from outside. When most of them
 * are gone, pick the shredder up, carry it into the next thick patch, and go round it there. Everything within 3 m of it gets pulled in and
 * the blower reaches 8 m, so close circles shred about three times as much as long lanes do.
 */
export class Herd extends Route {
  /** `tap` is the game, and `thick` says how many leaves lie on a square metre at a place. */
  constructor(name, half, o) { super(name, half, o); this.tap = o.tap; this.thick = o.thick; this.backing = true; this.blocks = new Float32Array(Math.ceil((2 * half) / BLOCK) ** 2); }
  reset() { super.reset(); this.mode = "pick"; this.mill = this.site = null; this.dir = 1; this.press = false; this.spot = this.poor = null; this.in = this.stuck = this.held = this.tick = this.idle = 0; this.least = 1e9; }
  /** How far out from the shredder there are still leaves, in one direction. */
  edge(t) {
    const { x, z } = this.mill.group.position, c = Math.cos(t), s = Math.sin(t);
    for (let r = REACH; r >= 3; r -= 0.75) if (this.thick(x + c * r, z + s * r) > THICK) return r;
    return 0;
  }
  /** Which shredder to use next, and where to put it: whatever clears the most leaves for the time it takes. */
  pick(me) {
    const { count } = this.tap.field, side = this.tap.SIDE, n = Math.ceil((2 * this.half) / BLOCK), each = Math.round(BLOCK / this.tap.CELL), b = this.blocks.fill(0), wide = Math.ceil(REACH / BLOCK);
    for (let j = 0; j < side; j++) { const row = Math.floor(j / each) * n; for (let i = 0; i < side; i++) b[row + Math.floor(i / each)] += count[j * side + i]; }
    const around = (x, z) => {
      const cx = Math.floor((x + this.half) / BLOCK), cz = Math.floor((z + this.half) / BLOCK);
      let sum = 0;
      for (let q = -wide; q <= wide; q++) for (let a = -wide; a <= wide; a++) if (a * a + q * q <= wide * wide && cx + a >= 0 && cz + q >= 0 && cx + a < n && cz + q < n) sum += b[(cz + q) * n + cx + a];
      return sum;
    };
    const roomy = (x, z) => this.free_(x, z) && this.free_(x + 2, z) && this.free_(x - 2, z) && this.free_(x, z + 2) && this.free_(x, z - 2), sites = [], edge = this.half - 12;
    for (let x = -edge; x <= edge; x += 4) for (let z = -edge; z <= edge; z += 4) if (roomy(x, z)) sites.push([x, z, around(x, z)]);
    this.spread(this.stand(me.x, me.z), this.trip);
    let top = 0; this.mill = this.site = null;
    for (const m of this.tap.shredders) {
      if (m.away) continue;
      const { x, z } = m.group.position, trip = this.trip[this.stand(x, z)];
      if (trip > 1e5) continue;
      const sum = this.poor && this.tick < this.poor.until && Math.hypot(x - this.poor.x, z - this.poor.z) < 3 ? 0 : around(x, z), v = sum / (trip / 6 + 4 + (m.jammed ? 3 : 0) + sum / 900);
      if (v > top) { top = v; this.mill = m; this.site = null; }
      if (m.jammed || trip > 40 || this.tap.events.mods.jail) continue;
      for (const [sx, sz, leaves] of sites) {
        const far = Math.hypot(sx - x, sz - z);
        if (far < 6 || far > 34) continue;
        const w = leaves / (trip / 6 + far / 4.5 + 5 + leaves / 900);
        if (w > top * 1.02) { top = w; this.mill = m; this.site = [sx, sz]; }
      }
    }
    this.mode = !this.mill ? "pick" : this.site ? "fetch" : "round"; this.begin();
  }
  begin() { this.spot = null; this.in = this.stuck = this.held = this.idle = 0; this.least = 1e9; }
  /** What the owner would do now: where to be, which way to look, and what the hands do. */
  think(me) {
    const { tap } = this, mine = tap.carrying;
    this.tick++;
    if (this.mill && (this.mill.away || !tap.shredders.includes(this.mill))) this.mode = "pick";
    if (this.mode === "fetch" && mine) { this.mode = "carry"; this.held = 0; }
    if (this.mode === "carry" && !mine) { this.mode = this.mill.jammed || Math.hypot(this.mill.group.position.x - this.site[0], this.mill.group.position.z - this.site[1]) > 8 ? "pick" : "round"; this.begin(); }
    if (this.mode === "fetch" && (this.mill.jammed || tap.events.mods.jail)) this.mode = "pick";
    if (this.mode === "pick" && !mine && this.tick % 3 === 0) this.pick(me);
    this.press = false;
    if (!this.mill || this.mode === "pick") { this.press = !!mine; return this.stay(me); }
    const { x, z } = this.mill.group.position, far = Math.hypot(me.x - x, me.z - z);
    if (this.mode === "fetch") { this.press = far < NEAR; return this.go(me, x, z); }
    if (this.mode === "carry") { this.press = Math.hypot(me.x - this.site[0], me.z - this.site[1]) < 2.6 || ++this.held > 120; return this.go(me, ...this.site); }
    if (this.mill.jammed) return far < NEAR - 0.4 ? this.stay(me) : this.go(me, x, z); // the hand clears it as soon as it is close enough
    const t = Math.atan2(me.z - z, me.x - x);
    if (this.tick % 4 === 0) {
      let left = 0; for (let i = 0; i < 24; i++) { const e = this.edge((i / 24) * 2 * Math.PI); left += e > 4 ? e * e : 0; }
      if (left < this.least * 0.9) { this.least = left; this.idle = 0; } else this.idle++;
      // Most of it is in, or it stopped getting less, as when something is in the way of the last ones.
      if (left / 24 < 0.32 * REACH * REACH || this.idle > 30) { this.poor = this.idle > 30 ? { x, z, until: this.tick + 400 } : null; this.mode = "pick"; return this.stay(me); }
    }
    if (far > REACH + 6) return this.go(me, x, z);
    let out = 0; for (let i = 0; i <= 3; i++) out = Math.max(out, this.edge(t + (this.dir * 1.75 * i) / Math.max(4, far)));
    const want = out ? out + BEHIND : Math.max(5, far), off = want - far, on = (step, r) => [x + Math.cos(t + (this.dir * step) / Math.max(4, far)) * r, z + Math.sin(t + (this.dir * step) / Math.max(4, far)) * r];
    // Far inside the ring it turns round and walks out, all the way, before it faces the shredder again.
    if (this.spot && Math.hypot(this.spot[0] - me.x, this.spot[1] - me.z) < 1.2) this.spot = null;
    if (!this.spot && off > 3.2) { const spot = on(3, want); if (this.free_(...spot)) { this.spot = spot; this.held = 0; } }
    if (this.spot && ++this.held < 50) return this.go(me, ...this.spot);
    this.spot = null;
    const next = on(1.5, far);
    if (!this.free_(...next) || Math.max(Math.abs(next[0]), Math.abs(next[1])) > this.half - 1.5) { if (++this.stuck > 6) { this.dir = -this.dir; this.stuck = 0; } } else this.stuck = 0;
    const err = turnTo(me, x, z), flip = tap.events.mods.reverse ? -1 : 1, { KeyW, KeyS } = me.keys, side = Math.sign(me.toMe(...next)[1]) || 1, in_ = (this.in = Math.abs(err) > 0.9 ? 0 : off < -1.4 || (this.in > 0 && off < -0.3) ? 1 : off > 1.4 || (this.in < 0 && off > 0.3) ? -1 : 0);
    const walk = in_ ? in_ * flip : KeyS.down ? 0 : -0.72; // neither forward nor back: one of the two keys may still have to come up
    this.now = { x: next[0], z: next[1], nx: x, nz: z, dx: (x - me.x) / (far || 1), dz: (z - me.z) / (far || 1), off: off * 0.4, work: 1, far: 0 };
    this.hint = [KeyW.down && !in_ ? -0.72 : walk, side * flip, -1, Math.max(-1, Math.min(1, err * 2)) * flip, Math.abs(err) < 0.6 ? 1 : -1];
  }
  rest_(me) { const { KeyD, KeyA } = me.keys; return KeyD.down ? -0.2 : KeyA.down ? 0.2 : 0; }
  stay(me) { this.now = null; this.hint = [me.keys.KeyS.down ? 0 : -0.75, this.rest_(me), -1, 0, -1]; }
  /** Walks somewhere, around whatever is in the way, facing where it goes. */
  go(me, x, z) {
    this.head(x, z);
    const [wx, wz, straight] = this.way(me.x, me.z), err = turnTo(me, wx, wz), flip = this.tap.events.mods.reverse ? -1 : 1, d = Math.hypot(wx - me.x, wz - me.z) || 1, turning = Math.abs(err) >= 1;
    this.now = { x: wx, z: wz, nx: x, nz: z, dx: (wx - me.x) / d, dz: (wz - me.z) / d, off: 0, work: 0, far: d + (straight ? 0 : this.away[this.stand(wx, wz)]) };
    this.hint = [turning ? (flip > 0 ? -0.75 : 0) : flip, this.rest_(me), Math.abs(err) < 0.4 ? 1 : -1, Math.max(-1, Math.min(1, err * 1.6 + me.speed.turn * 0.1)) * flip, -1];
  }
  follow() { return this.now; }
  sense(out, i, me) { this.think(me); return super.sense(out, i, me, this.hint); }
  mark() { return { goal: this.goal, far: this.now?.far ?? 0, mode: this.mode, mill: this.mill }; }
  since(was, me) {
    const m = this.mill?.group.position, t = this.now;
    if (!t || !m) return { line: 0, closer: 0, off: 0, work: 0, facing: 1 };
    const d = Math.hypot(me.x - m.x, me.z - m.z) || 1, facing = (-Math.sin(me.yaw) * (m.x - me.x) - Math.cos(me.yaw) * (m.z - me.z)) / d;
    if (t.work) return { line: Math.max(0, Math.min(0.5, (this.dir * ((m.z - me.z) * me.speed.x - (m.x - me.x) * me.speed.z)) / d * 0.1)), closer: 0, off: t.off, work: 1, facing };
    const goal = this.goal, now = goal ? Math.hypot(goal[0] - me.x, goal[1] - me.z) : 0, open = this.open(me.x, me.z, ...(goal ?? [me.x, me.z])), far = open ? now : Math.max(now, this.away[this.stand(me.x, me.z)]);
    return { line: 0, closer: was.goal === goal && was.far > 0 ? Math.max(-0.8, Math.min(0.8, was.far - far)) : 0, off: 0, work: 0, facing: 1 };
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
