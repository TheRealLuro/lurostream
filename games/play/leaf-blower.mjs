// Leaf Blower as numbers: one million leaves to herd into the shredders, while viewers tip more out of the sky.
import { Walker, BODY, CROWDED, visitors, clamp, EVERY } from "./walker.mjs";
import { Herd, HERD } from "./route.mjs";
import { MAP_SENSES, senseMapFeatures, labeledFeatures } from "./map_features.mjs";
export { EVERY };

const WAYS = 12, RINGS = [[0.8, 2], [2, 4], [4, 7], [7, 12], [12, 26]], MILLS = 4;
const FLAGS = ["flame", "suck", "big", "small", "vacuum", "quick", "magnet", "fast", "slow", "stall", "wind", "rain", "reverse", "fog", "flip", "spin", "jail"];
export const ACTIONS = ["walk", "side", "run", "turn", "blow"];
export const SENSES = [...BODY, "blower_spin", "blower_reach", "walk_speed", "push", "leaves_left", "in_trees", "depth_here", "wind_ahead", "wind_right", "carrying",
  ...Array.from({ length: 8 }, (_, d) => `room_${d * 45}deg`), ...RINGS.flatMap(([a, b]) => Array.from({ length: WAYS }, (_, d) => `leaves_${a}to${b}m_${d * 30}deg`)),
  ...Array.from({ length: MILLS }, (_, k) => ["ahead", "right", "near", "working", "jammed"].map((n) => `shredder${k}_${n}`)).flat(), ...FLAGS.map((f) => `${f}_left`), ...visitors(2), ...CROWDED, ...HERD, ...MAP_SENSES];
const HERD_AT = SENSES.length - MAP_SENSES.length - HERD.length;
const MAP_AT = SENSES.length - MAP_SENSES.length;

const SPOTS = RINGS.flatMap(([a, b]) => Array.from({ length: WAYS }, (_, d) => [0.12, 0.37, 0.62, 0.87].flatMap((u) => [-0.33, 0, 0.33].map((v) => {
  const r = Math.sqrt(a * a + (b * b - a * a) * u), t = ((d + v) / WAYS) * 2 * Math.PI;
  return [Math.cos(t) * r, Math.sin(t) * r];
}))));

const UNDO = [["fast", "slow"], ["big", "small"]];
export class LeafBlower extends Walker {
  /** The blower stays on, as the owner plays. Only a shredder in the hands switches it off. */
  act(a) { super.act([a[0], a[1], a[2], a[3], this.tap.carrying ? -1 : 1]); }
  look(dt) {
    for (const f of FLAGS) this.notice.look(f, this.tap.events.left[f] > 0 ? 1 : 0, dt);
    // Clearing a jam is just holding F next to the shredder, so the hand does it whenever it can.
    const s = this.tap.nearest(), near = s.jammed && !this.tap.carrying && Math.hypot(this.x - s.group.position.x, this.z - s.group.position.z) < this.tap.TOUCH;
    // Picking a shredder up and putting it down is one press, when the plan says so.
    this.press("KeyF", near || this.plan?.press ? 1 : -1, dt);
  }
  get undo() { return UNDO; }
  left(f) { return this.notice.sees(f) ? Math.max(0.1, this.tap.events.left[f]) : 0; }
  blocked = (x, z) => this.tap.field.blockedAt(x, z);
  mills() {
    return this.tap.shredders.filter((s) => !s.away).map((s) => ({ s, x: s.group.position.x, z: s.group.position.z, metres: Math.hypot(s.group.position.x - this.x, s.group.position.z - this.z) })).sort((a, b) => a.metres - b.metres);
  }
  sense(out) {
    const { tap } = this, { field, events } = tap, m = events.mods, s = Math.sin(this.yaw), c = Math.cos(this.yaw);
    let i = this.body(out, 0);
    out[i++] = tap.blower.spin; out[i++] = m.reach; out[i++] = m.speed; out[i++] = m.push; out[i++] = field.left / 1e6; out[i++] = field.canopy / 1e6; out[i++] = Math.min(2, field.at(this.x, this.z) / 40);
    out[i++] = (-s * (m.windX ?? 0) - c * (m.windZ ?? 0)) * (m.wind ?? 0); out[i++] = (c * (m.windX ?? 0) - s * (m.windZ ?? 0)) * (m.wind ?? 0); out[i++] = tap.carrying ? 1 : 0;
    for (const r of this.room(this.blocked)) out[i++] = r / 10;
    const count = field.count, side = tap.SIDE, half = tap.HALF, cell = tap.CELL;
    for (const spots of SPOTS) {
      let n = 0;
      for (const [f, r] of spots) { const gx = Math.floor((this.x - s * f + c * r + half) / cell), gz = Math.floor((this.z - c * f - s * r + half) / cell); if (gx >= 0 && gz >= 0 && gx < side && gz < side) n += count[gz * side + gx]; }
      out[i++] = Math.log1p(n / spots.length) / 4;
    }
    const mills = this.mills().sort((a, b) => (b.s.working ? 1 : 0) - (a.s.working ? 1 : 0) || a.metres - b.metres);
    for (let k = 0; k < MILLS; k++) {
      const mill = mills[k];
      if (!mill) { for (let j = 0; j < 5; j++) out[i++] = 0; continue; }
      const [ahead, right] = this.toMe(mill.x, mill.z), d = mill.metres || 1;
      out[i++] = ahead / d; out[i++] = right / d; out[i++] = 1 / (1 + d / 8); out[i++] = mill.s.working ? 1 : 0; out[i++] = mill.s.jammed ? 1 : 0;
    }
    for (const f of FLAGS) out[i++] = Math.min(1, this.left(f) / 5);
    this.crowdAround(out, this.company(out, i, 2), FLAGS);
    this.plan ??= new Herd("leaf-blower", half, { blocked: this.blocked, tap, thick: (x, z) => {
      const gx = Math.floor((x + half) / cell), gz = Math.floor((z + half) / cell);
      let n = 0;
      for (let b = Math.max(0, gz - 2); b <= Math.min(side - 1, gz + 2); b++) for (let a = Math.max(0, gx - 2); a <= Math.min(side - 1, gx + 2); a++) n += count[b * side + a];
      return n / (25 * cell * cell);
    } });
    this.plan.sense(out, HERD_AT, this);
    senseMapFeatures(out, MAP_AT, "leaf-blower", this, tap, this._goalExtra(field.deepest(this.x, this.z, 8), mills));
    return out;
  }
  _goalExtra(pile, mills) {
    const mill = mills[0];
    if ((this.tap.carrying || !pile) && mill) {
      const [ga, gr] = this.toMe(mill.x, mill.z), gd = mill.metres || 1;
      return { goalDist: gd, goalLabel: "shredder", goalAhead: ga / gd, goalRight: gr / gd };
    }
    if (pile) {
      const [ga, gr] = this.toMe(pile.x, pile.z), gd = Math.hypot(ga, gr) || 1;
      return { goalDist: gd, goalLabel: "deepest_pile", goalAhead: ga / gd, goalRight: gr / gd };
    }
    return { goalDist: 99, goalLabel: "none", goalAhead: 0, goalRight: 0 };
  }
  facts() {
    const { tap } = this, { field } = tap, m = tap.events.mods, room = this.room(this.blocked), pile = field.deepest(this.x, this.z, 8);
    const mills = this.mills().sort((a, b) => (b.s.working ? 1 : 0) - (a.s.working ? 1 : 0) || a.metres - b.metres);
    const map_features = labeledFeatures("leaf-blower", this, tap, this._goalExtra(pile, mills));
    return { game: "leaf-blower", state: tap.finale.state === "idle" ? "playing" : tap.finale.state, ...this.whereabouts(),
      points: field.removed, progress: { leaves_left: field.left, on_ground: field.ground, in_trees: field.canopy, in_the_air: field.held, share_done: 1 - field.left / 1e6 },
      machine: { spin: tap.blower.spin, reach: m.reach, push: m.push, stalled: m.stalled, vacuum: m.vacuum, flame: m.flame, pulls_in: m.pullIn, carrying_shredder: !!tap.carrying },
      shredders: this.mills().map((k) => ({ x: k.x, z: k.z, metres: k.metres, working: !!k.s.working, jammed: !!k.s.jammed })), wind: { strength: m.wind ?? 0, x: m.windX ?? 0, z: m.windZ ?? 0 },
      danger: { room_ahead: room[0], room_right: room[2], room_behind: room[4], room_left: room[6], in_jail: !!m.jail }, deepest_pile: pile ? { x: pile.x, z: pile.z, leaves: pile.n, metres: Math.hypot(pile.x - this.x, pile.z - this.z) } : null,
      map_features,
      ...this.happenings() };
  }
}
export { LeafBlower as Player };
