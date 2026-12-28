// Where to walk, laid out the way a person does a garden: one section after the other, in clean lines right next to each other.
// Both are how the owner plays. Strimmer: long straight rows, half the lawn long, one right beside the other. Leaf Blower: circles around a
// shredder that push the leaves in, and then the shredder is carried to the next patch.
// The trained player gets the line as senses, and does the walking and turning itself.
import { Plan } from "./plan.mjs";

export const ROUTE = ["row_ahead", "row_right", "row_next_ahead", "row_next_right", "row_along", "row_across", "row_off", "row_work", "row_far", ...["walk", "side", "run", "turn", "blow"].map((k) => `drive_${k}`)];
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a)), turnTo = (me, x, z) => -wrap(Math.atan2(-(x - me.x), -(z - me.z)) - me.yaw);

export class Route extends Plan {
  constructor(name, half, { blocked }) { super(name, half, blocked); this.hint = [0, 0, 0, 0, 0]; this.reset(); }
  reset() { this.now = null; this.target = -1; this.goal = null; }
  rest_(me) { const { KeyD, KeyA } = me.keys; return KeyD.down ? -0.2 : KeyA.down ? 0.2 : 0; } // lets go of the side keys
  free_(x, z) { return Math.abs(x) < this.half + 1 && Math.abs(z) < this.half + 1 && this.free[this.cell(x, z)]; }
  /** Sends it to a place away from the line, around whatever is in the way. */
  head(x, z) { if (this.goal && Math.hypot(this.goal[0] - x, this.goal[1] - z) < 0.6) return; this.goal = [x, z]; this.x = x; this.z = z; this.target = 0; this.spread(this.stand(x, z), this.away); }
  /** The senses above, seen from the player `me`. The last ones are what the owner would do, as far as a few rules can tell. */
  sense(out, i, me) {
    const t = this.now, clip = (v) => Math.max(-2, Math.min(2, v));
    if (t) {
      const [a, r] = me.toMe(t.x, t.z), [na, nr] = me.toMe(t.nx, t.nz), s = Math.sin(me.yaw), c = Math.cos(me.yaw), d = Math.hypot(a, r) || 1;
      out[i++] = a / d; out[i++] = r / d; out[i++] = clip(na / 6); out[i++] = clip(nr / 6);
      out[i++] = -s * t.dx - c * t.dz; out[i++] = c * t.dx - s * t.dz; out[i++] = clip(t.off); out[i++] = t.work; out[i++] = Math.min(3, t.far / 20);
    } else for (let k = 0; k < 9; k++) out[i++] = 0;
    for (const v of this.hint) out[i++] = v;
    return i;
  }
}

/** What a person looks at while mowing: how far the blade's middle is off its line, where the standing grass begins next to it now and further on, on which side it stands, and what was left behind. */
export const EDGES = ["blade_off", "edge_here", "edge_2m", "edge_5m", "uncut_side", "strip_left"];
const LAP = 0.12, LEAST = 3, RUN_UP = 0.5, SIGHT = 1.6, LATE_TURN = 0.2;
// Metres: how far one part of the front may get ahead of another, how far behind it grass that grew back still counts, and from what length on a row is more than a leftover bit.
const DEEP = 10, BACK = 8, WHOLE = 8, BIT = 15; // BIT in square metres
const clip1 = (v, m = 1) => Math.max(-m, Math.min(m, v));
/**
 * Strimmer the way the owner mows: from one end of the lawn to the other, in long rows that all lie the same way, half the lawn wide. Both
 * halves grow from the same end, and a row only ever lies right beside grass that is already cut, so the mown part is one piece without gaps.
 * Every row is laid from where the standing grass really begins, 0.12 m over the last one, so nothing is left between two rows, however the
 * last one turned out. At the end of a row the owner keeps running and turns round on the way, so the blade is in line when the next row begins.
 */
export class Lawn extends Route {
  /** `tap` is the game. Its mask says for every spot of a tenth of a metre whether grass stands there. */
  constructor(name, half, o) {
    super(name, half, o);
    this.tap = o.tap;
    this.backing = true;
    this.blocks = [0, 1].map((i) => ({ x0: -half + i * half, x1: i * half, z0: -half, z1: half, way: 1, front: -half }));
  }
  reset() { super.reset(); this.row = this.block = null; this.least = 0; this.stood = 1e9; this.on = this.given = false; this.spun = this.tick = 0; }
  /** Half the width that is cut in one pass, and where the middle of the blade is, seen from the walker. */
  get blade() { const { tap } = this, reach = tap.events.mods.reach; return tap.riding ? { r: tap.RIDE.cut * reach, ahead: 0.15, right: 0 } : { r: tap.CUT * reach, ahead: 2.95, right: -0.08 }; }
  stands(x, z) { const { tap, half } = this, i = Math.floor((x + half) / tap.CELL), j = Math.floor((z + half) / tap.CELL); return i >= 0 && j >= 0 && i < tap.SIDE && j < tap.SIDE && tap.field.mask[j * tap.SIDE + i] === 255; }
  /** Where standing grass begins in a block, going `way` from `from`: the first line with `least` metres of it in one piece. Single tufts do not count. */
  edge(b, from, way, least) {
    const { tap, half } = this, { mask } = tap.field, side = tap.SIDE, at = (v) => Math.max(0, Math.min(side - 1, Math.floor((v + half) / tap.CELL))), i0 = at(b.x0), i1 = at(b.x1 - 0.01), need = Math.round(least / tap.CELL);
    for (let j = at(from), end = way > 0 ? at(b.z1 - 0.01) : at(b.z0); way > 0 ? j <= end : j >= end; j += way) {
      let run = 0, gap = 0;
      for (let i = i0, k = j * side + i0; i <= i1; i++, k++) {
        if (mask[k] === 255) { run += gap + 1; gap = 0; if (run >= need) return (way > 0 ? j : j + 1) * tap.CELL - half; } else if (++gap > 3) run = gap = 0;
      }
    }
    return null;
  }
  /** The edge of a lawn is never quite straight. This is where most of it begins, but no further in than one pass still takes the first bits along. */
  fair(b, e, way, r, lap) {
    const count = (z) => { let n = 0; for (let x = b.x0 + 0.1; x < b.x1; x += 0.3) if (this.stands(x, z)) n++; return n; }, all = count(e + way * 0.5);
    for (let u = 0; u < 0.5; u += 0.1) if (count(e + way * (u + 0.05)) >= 0.7 * all) return Math.min(u + r - lap, r - 0.05);
    return r - lap;
  }
  /** Where a row has grass: [from, to] in metres along x. Grass that is far apart gives two rows. */
  spans(b, e, way, r, lap) {
    const { tap } = this, out = [], lines = [0.15, 0.4, 0.65, 0.9].map((f) => e + way * f * (2 * r - lap));
    let from = null, last = 0;
    for (let x = b.x0 + 0.1; x < b.x1; x += 0.2) {
      if (lines.reduce((n, z) => n + (this.stands(x, z) ? 1 : 0), 0) < 2) continue;
      if (from !== null && x - last > 6) { if (last - from > 0.7) out.push([from, last]); from = null; }
      from ??= x; last = x;
    }
    if (from !== null && last - from > 0.4) out.push([from - 0.1, last + 0.1]);
    return out;
  }
  /** Square metres of standing grass in a piece of the lawn. */
  area(x0, x1, z0, z1) { let n = 0; const [a, b] = z0 < z1 ? [z0, z1] : [z1, z0]; for (let z = a + 0.25; z < b; z += 0.5) for (let x = x0 + 0.25; x < x1; x += 0.5) if (this.stands(x, z)) n++; return n / 4; }
  /** Whether a row that begins at `e` lies beside cut grass, and does not leave a strip standing between. */
  beside(a, c, e, way) { let n = 0, all = 0; for (let x = a + 0.2; x < c; x += 0.4) for (const u of [0.15, 0.35]) { all++; if (this.stands(x, e - way * u)) n++; } return n < 0.35 * all; }
  /** The best next row in one half: long, close by, and right beside what is cut. Null when nothing is left there but bits. */
  lay(b, me, least) {
    const { r, ahead, right } = this.blade, lap = Math.min(LAP, 0.47 * r), { way } = b, speed = this.tap.riding ? 7 : 5.5, bits = least < LEAST;
    let start = bits ? b.front : Math.max(b.z0, Math.min(b.z1 - 0.01, b.front - way * BACK)), first = null, best = null;
    for (let n = 0; n < 400; n++) {
      const e = this.edge(b, start, way, least);
      if (e === null || (first !== null && !bits && (e - first) * way > DEEP)) break;
      start = e + way * 0.15;
      for (const [a, c] of this.spans(b, e, way, r, lap)) {
        if (first === null && (e - b.front) * way > -0.2 && (bits || c - a > WHOLE || this.area(a - 1, c + 1, e, e + way * 4) > BIT)) first = e;
        if (!this.beside(a, c, e, way)) continue;
        const v = clip1(e + way * this.fair({ x0: a, x1: c }, e, way, r, lap), this.half - r + 0.25);
        // Getting on or off the mower, or a wider blade, happens in the middle of a row. Then it just goes on.
        const s0 = Math.abs(Math.sin(me.yaw)) > 0.85 ? -Math.sign(Math.sin(me.yaw)) : 0, head = me.x + s0 * ahead, rest = s0 > 0 ? c - head : head - a;
        if (s0 && head > a - 1 && head < c + 1 && rest > 4 && Math.abs(me.z - v) < 0.9) {
          const worth = rest / (rest / speed + 0.5);
          if (!best || worth > best.worth) best = { x: me.x, z: v - s0 * right, dx: s0, dz: 0, long: rest + 0.1, v, way, r, lap, worth, riding: this.tap.riding };
        }
        for (const s of [1, -1]) {
          const from = s > 0 ? a : c, x = Math.max(-this.half - 1.3, Math.min(this.half + 1.3, from - s * (ahead + RUN_UP))), z = v - s * right, far = Math.hypot(x - me.x, z - me.z);
          const worth = (c - a) / ((c - a) / speed + 1.6 + far / 7);
          if (!best || worth > best.worth * 1.05) best = { x, z, dx: s, dz: 0, long: Math.abs((s > 0 ? c : a) - x) - ahead + 0.1, v, way, r, lap, worth, riding: this.tap.riding };
        }
      }
    }
    if (first !== null && !bits) b.front = first;
    return first === null ? null : best;
  }
  /** Both halves are begun from the end that is closest. */
  begin(me) { const way = me.z > 0 ? -1 : 1; for (const b of this.blocks) { b.way = way; b.front = way > 0 ? b.z0 : b.z1 - 0.01; } }
  /** The next row. It stays in one half as long as that is about as good, and the leftover bits come at the very end. */
  next(me) {
    const { left } = this.tap.field;
    if (!this.least || left > this.stood + 1e5) { this.begin(me); this.least = LEAST; } // the very first row, or all the grass came back
    this.stood = left;
    for (let k = 0; k < 3; k++) {
      const some = this.blocks.map((b) => ({ b, row: this.lay(b, me, this.least) })).filter((o) => o.row).sort((p, q) => q.row.worth - p.row.worth), same = some.find((o) => o.b === this.block);
      const one = same && same.row.worth > 0.6 * some[0].row.worth ? same : some[0];
      if (one) { this.block = one.b; if (this.least < LEAST) this.least = LEAST; return one.row; }
      if (k === 0) this.begin(me); else this.least = k === 1 ? 0.8 : LEAST;
    }
    return null;
  }
  /** Ends a row early when nobody left anything at the end of it. */
  trim(row, along) {
    const { ahead } = this.blade;
    for (let a = row.long; a > along; a -= 0.4) for (const u of [-0.6, 0, 0.6]) if (this.stands(row.x + row.dx * (a + ahead), row.v + u * row.r)) { row.long = Math.min(row.long, a + 0.4); return; }
    row.long = along;
  }
  /** Where the owner would be, which way they would look, and what their hands would do. */
  think(me) {
    this.tick++;
    const { tap } = this, b = this.blade;
    if (this.row && !this.given && (this.row.riding !== tap.riding)) this.row = null;
    let t = this.row && this.place(me);
    if (t && !this.given) {
      if (Math.abs(b.r - this.row.r) > 0.04) { const lap = Math.min(LAP, 0.47 * b.r), more = this.row.way * (b.r - lap - this.row.r + this.row.lap); this.row.z += more; this.row.v += more; this.row.r = b.r; this.row.lap = lap; t = this.place(me); } // a wider or a smaller blade
      if (this.on && this.tick % 5 === 0) this.trim(this.row, t.along);
      if (this.on && (t.along >= this.row.long || Math.abs(t.off) > 2.5)) { t = null; }
      else if (!this.on && t.far > 25 && this.tick % 40 === 0) t = null; // it was sent somewhere else
    }
    if (!t && !this.given) { this.row = this.next(me); this.on = false; this.spun = 0; t = this.row && this.place(me); }
    if (!t) { this.now = null; this.hint = [this.still(me), this.rest_(me), 1, 0, -1]; return; }
    const { row } = this;
    // The row begins once the blade is on its line, wherever the feet are.
    if (!this.on && t.along > -0.9 && t.along < row.long && Math.abs(t.off) < 1.2 && (tap.riding || t.along > 1.5 ? Math.abs(t.angle) < 0.5 : Math.abs(t.angle) < 0.45 && Math.abs(t.blade) < 0.25)) this.on = true;
    t.work = this.on ? 1 : 0;
    const to = this.on ? t.along + 6 : 0, after = this.on ? Math.min(row.long, t.along + 9) : 3;
    this.now = { ...t, x: row.x + row.dx * to, z: row.z + row.dz * to, nx: row.x + row.dx * after, nz: row.z + row.dz * after, dx: row.dx, dz: row.dz, far: this.on ? 0 : t.far };
    this.hint = this.on ? this.mow(me, t) : this.swing(me, t);
  }
  /** Where the walker is on a row: metres along it, metres to the right of it, how far it looks to the right of where the row goes, and the same for the blade. */
  place(me) {
    const { row } = this, px = me.x - row.x, pz = me.z - row.z, along = px * row.dx + pz * row.dz, off = -px * row.dz + pz * row.dx, hx = -Math.sin(me.yaw), hz = -Math.cos(me.yaw), angle = Math.atan2(-hx * row.dz + hz * row.dx, hx * row.dx + hz * row.dz);
    return { row, along, off, angle, blade: off + this.blade.ahead * Math.sin(angle), far: Math.hypot(px, pz) };
  }
  still(me) { return me.keys.KeyS.down ? 0 : -0.75; } // lets go of both
  /** In a row: straight on, and the blade is what has to be on the line, not the feet. */
  mow(me, t) {
    const flip = this.tap.events.mods.reverse ? -1 : 1, { ahead } = this.blade, aim = ahead > 1 ? -Math.asin(clip1(t.off / ahead, 0.45)) : -clip1(t.off / 3.5, 0.6), soon = t.angle - me.speed.turn * LATE_TURN, rate = (3.5 * (aim - soon)) / me.turns;
    const brake = this.tap.riding && t.along > this.row.long - 2.2 && Math.hypot(me.speed.x, me.speed.z) > 4.5; // the mower needs room to slow down for the turn
    return [Math.abs(t.angle) < 0.9 && !brake ? flip : this.still(me), this.rest_(me), 1, Math.abs(rate) < 0.03 ? 0 : clip1(rate) * flip, 1];
  }
  /**
   * On the mower there are no feet: it only goes where it looks, at up to 7.8 m/s, and turns in a curve. So it rides past the end of its row,
   * slows down like anyone would, and comes round in one curve onto the next row. Far away, it first drives there.
   */
  ride(me, t) {
    const { row } = this, flip = this.tap.events.mods.reverse ? -1 : 1, pace = Math.hypot(me.speed.x, me.speed.z);
    if (t.far > 14) { this.spun = 0; return this.go(me, row.x, row.z); }
    // Onto the line in a curve: the further beside it, the more straight towards it, and the last bit along it.
    const short = Math.max(0, -t.along - 1), aim = -Math.atan2(t.off, 1.6 + 0.5 * short), soon = t.angle - me.speed.turn * LATE_TURN;
    let rest = wrap(aim - soon);
    if (Math.abs(rest) > 2.2) { this.spun ||= Math.sign(t.off) || Math.sign(rest) || 1; if (Math.sign(rest) !== this.spun) rest += this.spun * 2 * Math.PI; } else this.spun = 0;
    const turn = clip1((3.5 * rest) / me.turns) * flip, late = t.along > 0.5 && Math.abs(rest) > 0.5, fast = Math.abs(rest) > 0.7 || late ? 3.6 : Math.abs(rest) > 0.35 ? 5 : 9;
    return [pace > fast ? this.still(me) : flip, this.rest_(me), 1, turn, 1];
  }
  /** Between two rows: the feet go straight to where the next one begins, and on the way the body turns towards the grass. */
  swing(me, t) {
    if (this.tap.riding) return this.ride(me, t);
    const { row } = this, flip = this.tap.events.mods.reverse ? -1 : 1;
    if (t.far > 9 || !this.open(me.x, me.z, row.x, row.z)) { this.spun = 0; return this.go(me, row.x, row.z); }
    if (!this.spun) this.spun = this.row.round || (Math.abs(t.angle) > 2 ? Math.sign(t.off) || 1 : -Math.sign(t.angle) || 1);
    const aim = this.blade.ahead > 1 ? -Math.asin(clip1(t.off / this.blade.ahead, 0.35)) : 0, soon = t.angle - me.speed.turn * LATE_TURN; let rest = ((((aim - soon) * this.spun) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
    if (rest > 5) rest -= 2 * Math.PI;
    const turn = clip1((this.spun * 3.5 * rest) / me.turns) * flip, [a, r] = me.toMe(row.x - me.speed.x * 0.12, row.z - me.speed.z * 0.12), d = Math.hypot(a, r) || 1;
    if (d < 0.35) return [this.still(me), this.rest_(me), 1, turn, 1];
    // A key goes down for a metre at least, so it is only pressed for more than half of one.
    const { KeyW, KeyS, KeyA, KeyD } = me.keys, go = (v, held) => (Math.abs(v) / d < 0.38 || Math.abs(v) < (held ? 0.2 : 0.8) ? 0 : Math.sign(v)), f = go(a, KeyW.down || KeyS.down), s = go(r, KeyA.down || KeyD.down);
    return [f ? f * flip : this.still(me), s ? s * flip : this.rest_(me), 1, turn, 1];
  }
  /** Walks somewhere further away, facing where it goes. */
  go(me, x, z) {
    this.head(x, z);
    const [wx, wz] = this.way(me.x, me.z), err = turnTo(me, wx, wz), flip = this.tap.events.mods.reverse ? -1 : 1;
    return [Math.abs(err) >= 1 ? this.still(me) : flip, this.rest_(me), 1, clip1((err * 3 + me.speed.turn * 0.5) / me.turns) * flip, 1];
  }
  sense(out, i, me) {
    this.think(me);
    i = super.sense(out, i, me);
    const { r, ahead, right } = this.blade, t = this.now, side = (f, u) => { const [x, z] = me.fromMe(f, right + u); return this.stands(x, z) ? 1 : 0; };
    out[i++] = t?.work ? clip1(t.blade, 2) : 0;
    let grows = 0;
    const at = [0, 2, 5].map((f) => {
      const row = []; for (let u = -SIGHT; u <= SIGHT + 1e-6; u += 0.1) row.push(side(ahead + f + 0.3, u));
      const half = (row.length - 1) / 2, sum = (a, b) => row.slice(a, b).reduce((n, v) => n + v, 0), more = (sum(half + 3) - sum(0, half - 2)) / (half - 2);
      if (!f) grows = Math.abs(more) > 0.2 ? Math.sign(more) : 0;
      const seen = grows < 0 ? row.reverse() : row; // from the cut side to the standing one
      for (let k = 0; k < seen.length; k++) if (seen[k] && seen.slice(k, k + 5).reduce((n, v) => n + v, 0) >= Math.min(3, seen.length - k)) return -SIGHT + k * 0.1;
      return SIGHT;
    });
    for (const v of at) out[i++] = v;
    out[i++] = grows; out[i++] = this.strip = grows ? this.behind(side, ahead, r, -grows) : 0;
    return i;
  }
  /** How much of a strip stands next to what was just cut, with cut grass on its other side as well. */
  behind(side, ahead, r, way) {
    let near = 0, out = 0;
    for (const f of [-0.3, -0.7, -1.1]) { for (const u of [0.1, 0.25, 0.4]) near += side(ahead + f, way * (r + u)); for (const u of [0.8, 1.1]) out += side(ahead + f, way * (r + u)); }
    return out < 3 ? near / 9 : 0;
  }
  mark() { return { row: this.row, on: this.on, along: this.now?.along ?? 0, far: this.now?.far ?? 0 }; }
  since(was, me) {
    if (!this.row) return { line: 0, closer: 0, off: 0, work: 0, facing: 1 };
    const t = this.place(me), same = was.row === this.row;
    if (this.on) return { line: same && was.on ? clip1(Math.max(0, t.along - was.along), 0.8) : 0, closer: 0, off: 2 * t.blade, work: 1, facing: Math.cos(t.angle), strip: this.strip };
    return { line: 0, closer: same ? clip1(was.far - t.far, 0.8) : 0, off: 0, work: 0, facing: 1 };
  }
}

export const HERD = ROUTE.map((n) => n.replace(/^row_/, "ring_"));
const REACH = 8, THICK = 12, BEHIND = 0.8, BLOCK = 2, NEAR = 3.1;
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
  stay(me) { this.now = null; this.hint = [me.keys.KeyS.down ? 0 : -0.75, this.rest_(me), -1, 0, -1]; }
  /** Walks somewhere, around whatever is in the way, facing where it goes. */
  go(me, x, z) {
    this.head(x, z);
    const [wx, wz, straight] = this.way(me.x, me.z), err = turnTo(me, wx, wz), flip = this.tap.events.mods.reverse ? -1 : 1, d = Math.hypot(wx - me.x, wz - me.z) || 1, turning = Math.abs(err) >= 1;
    this.now = { x: wx, z: wz, nx: x, nz: z, dx: (wx - me.x) / d, dz: (wz - me.z) / d, off: 0, work: 0, far: d + (straight ? 0 : this.away[this.stand(wx, wz)]) };
    this.hint = [turning ? (flip > 0 ? -0.75 : 0) : flip, this.rest_(me), Math.abs(err) < 0.4 ? 1 : -1, Math.max(-1, Math.min(1, err * 1.6 + me.speed.turn * 0.1)) * flip, -1];
  }
  sense(out, i, me) { this.think(me); return super.sense(out, i, me); }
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
