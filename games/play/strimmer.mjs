// Strimmer as numbers: one million tufts of grass to cut, walking behind a strimmer, while viewers grow it back.
import { Walker, BODY, CROWDED, visitors, clamp, EVERY } from "./walker.mjs";
import { Lawn, ROUTE, EDGES } from "./route.mjs";
import { Hand, Key } from "./hand.mjs";
import { MAP_SENSES, senseMapFeatures, labeledFeatures } from "./map_features.mjs";
export { EVERY };

const WAYS = 12, RINGS = [[0.6, 1.5], [1.5, 3], [3, 6], [6, 12], [12, 26]], FLAGS = ["wide", "narrow", "triple", "fast", "slow", "stall", "trail", "reverse", "tall", "fog", "ride", "jail", "flip", "spin"];
export const ACTIONS = ["walk", "side", "run", "turn"];
export const SENSES = [...BODY, "blade_spin", "blade_reach", "riding", "mower_speed", "walk_speed", "lawn_left", "grass_ahead", "grass_right", "grass_near",
  ...Array.from({ length: 8 }, (_, d) => `room_${d * 45}deg`), ...RINGS.flatMap(([a, b]) => Array.from({ length: WAYS }, (_, d) => `grass_${a}to${b}m_${d * 30}deg`)),
  ...Array.from({ length: 15 }, (_, i) => `blade_path_${i}`), ...FLAGS.map((f) => `${f}_left`), ...visitors(2), ...CROWDED, ...ROUTE, ...EDGES, ...MAP_SENSES];
const ROUTE_AT = SENSES.length - MAP_SENSES.length - ROUTE.length - EDGES.length;
const MAP_AT = SENSES.length - MAP_SENSES.length;

// Where to look for grass, worked out once: a few spots in every slice of every ring.
const SPOTS = RINGS.flatMap(([a, b]) => Array.from({ length: WAYS }, (_, d) => [0.17, 0.5, 0.83].flatMap((u) => [-0.3, 0.3].map((v) => {
  const r = Math.sqrt(a * a + (b * b - a * a) * u), t = ((d + v) / WAYS) * 2 * Math.PI;
  return [Math.cos(t) * r, Math.sin(t) * r];
}))));

const UNDO = [["fast", "slow"], ["wide", "narrow"]];
export class Strimmer extends Walker {
  constructor(tap, input) {
    super(tap, input);
    this.turns = 2.7; this.mouse = new Hand(1, 8); this.keys.KeyA = new Key(0.25, 0.35); this.keys.KeyD = new Key(0.25, 0.35); // the owner turns round in 1.2 to 2.5 seconds, on the way to the next row
    this.cut = 0; // tufts this player cut itself, not the ones viewers' helpers did
    const field = tap.field, real = field.cutCircle.bind(field);
    field.cutCircle = (x, z, r) => { const n = real(x, z, r); this.cut += n; return n; };
  }
  rest() { super.rest(); this.cut = 0; }
  /** The engine stays on and Shift stays down, as the owner plays: there is never a reason to stop cutting, and running cuts more. So what a player says about running does not count. */
  act(a) {
    // The mower is on for 12 seconds and drives nothing like walking, so nobody gets good at it by practising. A few rules drive it, in the same rows.
    if (this.tap.riding && this.plan && !this.plan.given) a = this.plan.hint;
    super.act([a[0], a[1], 1, a[3], 1]);
  }
  look(dt) { for (const f of FLAGS) this.notice.look(f, this.tap.events.left[f] > 0 ? 1 : 0, dt); }
  get undo() { return UNDO; }
  left(f) { return this.notice.sees(f) ? Math.max(0.1, this.tap.events.left[f]) : 0; }
  blocked = (x, z) => Math.abs(x) > this.tap.HALF + 2 || Math.abs(z) > this.tap.HALF + 2 || this.tap.field.featureAt(x, z) === 3;

  sense(out) {
    const { tap } = this, { field, events } = tap, m = events.mods, s = Math.sin(this.yaw), c = Math.cos(this.yaw);
    let i = this.body(out, 0);
    out[i++] = tap.riding ? tap.mower.spin : tap.blade.spin; out[i++] = m.reach; out[i++] = tap.riding ? 1 : 0; out[i++] = tap.mower.speed / 8; out[i++] = m.speed; out[i++] = field.left / 1e6;
    const near = field.nearestGrass(this.x, this.z, 5), [ahead, right] = near ? this.toMe(near.x, near.z) : [0, 0], far = Math.hypot(ahead, right) || 1;
    out[i++] = ahead / far; out[i++] = right / far; out[i++] = near ? 1 / (1 + far / 3) : 0;
    for (const r of this.room(this.blocked)) out[i++] = r / 10;
    const mask = field.mask, side = tap.SIDE, half = tap.HALF, cell = tap.CELL;
    const grass = (f, r) => {
      const gx = Math.floor((this.x - s * f + c * r + half) / cell), gz = Math.floor((this.z - c * f - s * r + half) / cell);
      return gx >= 0 && gz >= 0 && gx < side && gz < side && mask[gz * side + gx] === 255 ? 1 : 0;
    };
    for (const spots of SPOTS) { let n = 0; for (const [f, r] of spots) n += grass(f, r); out[i++] = n / spots.length; }
    // Fine detail right where the blade is about to go. It sits about 3 m ahead.
    const reach = tap.CUT * m.reach;
    for (const f of [2.95, 3.6, 4.4]) for (const r of [-1.6, -0.8, 0, 0.8, 1.6]) out[i++] = grass(f, r * reach);
    for (const f of FLAGS) out[i++] = Math.min(1, this.left(f) / 5);
    this.crowdAround(out, this.company(out, i, 2), FLAGS);
    this.plan ??= new Lawn(`strimmer ${tap.map}`, half, { blocked: this.blocked, tap });
    this.plan.sense(out, ROUTE_AT, this);
    this._lastMap = senseMapFeatures(out, MAP_AT, "strimmer", this, tap, {
      goalDist: near ? far : 99,
      goalLabel: near ? "nearest_grass" : "none",
      goalAhead: near ? ahead / far : 0,
      goalRight: near ? right / far : 0,
    });
    return out;
  }
  facts() {
    const { tap } = this, m = tap.events.mods, near = tap.field.nearestGrass(this.x, this.z, 7), room = this.room(this.blocked);
    const goalVec = near ? this.toMe(near.x, near.z) : [0, 0];
    const goalDist = near ? Math.hypot(goalVec[0], goalVec[1]) : 99;
    const map = labeledFeatures("strimmer", this, tap, {
      goalDist,
      goalLabel: near ? "nearest_grass" : "none",
      goalAhead: near && goalDist > 1e-6 ? goalVec[0] / goalDist : 0,
      goalRight: near && goalDist > 1e-6 ? goalVec[1] / goalDist : 0,
    });
    return { game: "strimmer", map: tap.map, state: tap.finale.state === "idle" ? "playing" : tap.finale.state, ...this.whereabouts(),
      points: this.cut, progress: { tufts_left: tap.field.left, share_done: 1 - tap.field.left / 1e6 },
      machine: { blade_spin: tap.blade.spin, reach_metres: tap.CUT * m.reach, triple: m.triple, stalled: m.stalled, riding: tap.riding, mower_speed: tap.mower.speed },
      danger: { room_ahead: room[0], room_right: room[2], room_behind: room[4], room_left: room[6], in_jail: !!m.jail }, nearest_grass: near ? { x: near.x, z: near.z, metres: Math.hypot(near.x - this.x, near.z - this.z) } : null,
      map_features: map,
      ...this.happenings() };
  }
}
export { Strimmer as Player };
