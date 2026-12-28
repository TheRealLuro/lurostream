// Dropper as numbers. The player falls down a bending pipe, steers through holes in moving obstacles and dies on
// contact. This file runs both with drawing off and inside the real game on screen, so it must not use anything
// that only one of them has.
import { Hand, Key, Notice } from "./hand.mjs";
import { Streak } from "./streak.mjs";

const PIPE = 10, LOOK = 3, MAPS = 2, DIRS = 8, RINGS = [0.6, 1.3, 2.4, 4], NEAR = 2;
/** Every timed event, in the order the player is told about them. */
export const TIMED = ["slow_down", "speed_up", "freeze_obstacles", "spin_faster", "extra_leeway", "flip_controls", "black_fog", "blur", "wobble_camera"];
/** Events worth bracing for when they are next in the list on screen. */
const BRACE = ["flip_controls", "push", "speed_up", "slow_down", "spin_faster", "freeze_obstacles"];
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const deg = 180 / Math.PI;

export const ACTIONS = ["steer_left_right", "steer_up_down", "sprint"];
export const EVERY = 0.1; // seconds between decisions

export const SENSES = (() => {
  const n = ["x", "z", "from_centre", "speed_x", "speed_z", "hand_x", "hand_z", "hand_speed_x", "hand_speed_z", "sprinting", "way_down", "clock_speed", "obstacle_speed"];
  for (let k = 0; k < LOOK; k++) {
    n.push(`next${k}_there`, `next${k}_seconds`, `next${k}_safe_if_i_let_go`, `next${k}_drift_x`, `next${k}_drift_z`);
    for (let i = 0; i < NEAR; i++) n.push(`next${k}_gap${i}_x`, `next${k}_gap${i}_z`);
  }
  for (let k = 0; k < MAPS; k++) for (let r = 0; r < RINGS.length; r++) for (let d = 0; d < DIRS; d++) n.push(`next${k}_safe_${RINGS[r]}m_${(d * 360) / DIRS}deg`);
  for (const e of TIMED) n.push(`${e}_left`);
  n.push("shield", "push_coming", "flipped", ...BRACE.map((b) => `coming_${b}`), "coming_push_strength", "coming_in", "events_running", "events_waiting");
  return n;
})();

export class Dropper {
  constructor(tap, input) {
    this.tap = tap;
    this.input = input;
    this.hand = new Hand(2, 12);
    this.shift = new Key(0.3);
    this.notice = new Notice(0.25);
    this.streak = new Streak(tap);
    this.wantSprint = -1;
    this.steps = 0;
    this.compass = Array.from({ length: DIRS }, (_, d) => [Math.cos((d / DIRS) * 2 * Math.PI), Math.sin((d / DIRS) * 2 * Math.PI)]);
  }
  /** Lets go of everything, as at the start of a drop. */
  rest() {
    this.hand.rest();
    this.shift.rest();
    this.notice.rest();
    this.wantSprint = -1;
    this.input.key("Shift", false);
    this.input.press(0, 0);
    this.steps = 0;
  }
  get alive() { return this.tap.mode === "falling"; }
  /** How far down this drop, from 0 to 1. */
  get progress() { return this.tap.me.next / this.tap.plan.layers.length; }
  /** What the player decided. The hand carries it out over the next few frames. */
  act(a) {
    this.hand.want[0] = clamp(a[0], -1, 1);
    this.hand.want[1] = clamp(a[1], -1, 1);
    this.wantSprint = a[2] ?? -1;
    if (this.alive) this.steps++;
  }
  /** Call once before every frame of the game. */
  frame(dt) {
    this.tap.cancel();
    this.streak.frame(dt);
    for (const e of TIMED) this.notice.look(e, this.tap.effects.timers.has(e) ? 1 : 0, dt);
    this.notice.look("shield", this.tap.effects.shield, dt);
    this.notice.look("coming", this.tap.queue[0]?.seq ?? 0, dt);
    this.notice.look("push", this.tap.queue.some((e) => e.id === "push") ? 1 : 0, dt);
    if (!this.alive) { this.hand.want.fill(0); this.wantSprint = -1; }
    this.hand.move(dt);
    this.input.steer(this.hand.at[0], this.hand.at[1]);
    if (this.shift.move(this.wantSprint, dt)) this.input.key("Shift", this.shift.down);
  }

  /** Seconds left of an event, as far as the player has noticed. */
  left(event) { return this.notice.sees(event) ? Math.max(0.05, this.tap.effects.timers.get(event)?.left ?? 0) : 0; }
  /** How fast the obstacles seem to turn: 0 frozen, 1 normal, 2 sped up. */
  get turning() { return this.left("freeze_obstacles") ? 0 : this.left("spin_faster") ? 2 : 1; }
  /** Real seconds until something `game` game-seconds away happens. */
  real(game) { return game / this.tap.rate(); }
  /** How far the obstacles will have turned by then. Knows when a freeze or a spin is about to run out. */
  turnedBy(game) {
    const { tap } = this, now = tap.me.ot, rate = this.turning;
    if (rate === 1) return now + game;
    const left = this.left(rate === 0 ? "freeze_obstacles" : "spin_faster") * tap.rate();
    return now + Math.min(game, left) * rate + Math.max(0, game - left);
  }
  /** The next obstacle but `k`: when it comes, where letting go would put me, and where its gaps will be then. */
  ahead(k) {
    const { tap } = this, me = tap.me, layer = tap.plan.layers[me.next + k];
    if (!layer) return null;
    const game = tap.fall(me, layer.y + tap.THICK / 2), turned = this.turnedBy(game);
    // With the hand off the mouse, sideways speed fades by 9% a tick.
    const ticks = game / tap.STEP, slide = (1 - Math.pow(0.91, ticks)) / 0.09;
    let x = me.x + me.vx * slide, z = me.z + me.vz * slide;
    const out = Math.hypot(x, z), most = PIPE - tap.BODY;
    if (out > most) { x *= most / out; z *= most / out; }
    const gaps = tap.openings(layer, x, z, turned).map(([gx, gz]) => [gx - x, gz - z, Math.hypot(gx - x, gz - z)]).sort((a, b) => a[2] - b[2]);
    return { layer, number: me.next + k, seconds: this.real(game), metres: me.y - layer.y, turned, x, z, gaps };
  }

  /** Everything the player may look at, scaled to about -1..1, in the order of SENSES. */
  sense(out) {
    const { tap } = this, me = tap.me, h = this.hand;
    let i = 0;
    out[i++] = me.x / PIPE; out[i++] = me.z / PIPE; out[i++] = Math.hypot(me.x, me.z) / PIPE;
    out[i++] = me.vx * 2; out[i++] = me.vz * 2;
    out[i++] = h.at[0]; out[i++] = h.at[1]; out[i++] = clamp(h.speed[0] / 6, -2, 2); out[i++] = clamp(h.speed[1] / 6, -2, 2);
    out[i++] = this.shift.down ? 1 : 0;
    out[i++] = 1 - me.y / tap.plan.topY; out[i++] = tap.rate(); out[i++] = this.turning;
    const next = [];
    for (let k = 0; k < LOOK; k++) {
      const a = this.ahead(k);
      next.push(a);
      if (!a) { for (let j = 0; j < 5 + NEAR * 2; j++) out[i++] = 0; continue; }
      tap.forgive(a.number);
      out[i++] = 1; out[i++] = Math.min(3, a.seconds); out[i++] = tap.passes(a.layer, a.x, a.z, a.turned) ? 1 : -1;
      out[i++] = a.x / PIPE; out[i++] = a.z / PIPE;
      for (let g = 0; g < NEAR; g++) { const gap = a.gaps[g] ?? a.gaps[0]; out[i++] = gap ? clamp(gap[0] / 4, -3, 3) : 0; out[i++] = gap ? clamp(gap[1] / 4, -3, 3) : 0; }
    }
    for (let k = 0; k < MAPS; k++) {
      const a = next[k];
      if (a) tap.forgive(a.number);
      for (const r of RINGS) for (const [c, s] of this.compass) {
        if (!a) { out[i++] = 0; continue; }
        const x = a.x + c * r, z = a.z + s * r;
        out[i++] = Math.hypot(x, z) <= PIPE - tap.BODY && tap.passes(a.layer, x, z, a.turned) ? 1 : -1;
      }
    }
    tap.strict();
    for (const e of TIMED) out[i++] = Math.min(1, this.left(e) / 5);
    out[i++] = Math.min(3, this.notice.sees("shield")); out[i++] = this.notice.sees("push"); out[i++] = this.left("flip_controls") > 0 ? 1 : 0;
    const coming = tap.queue.find((e) => e.seq === this.notice.sees("coming"));
    for (const b of BRACE) out[i++] = coming?.id === b ? 1 : 0;
    out[i++] = coming?.id === "push" ? coming.amount / 3 : 0; out[i++] = coming ? Math.min(1, tap.wait) : 0;
    out[i++] = TIMED.reduce((n, e) => n + (this.notice.sees(e) ? 1 : 0), 0) / TIMED.length; out[i++] = Math.min(1, tap.queue.length / 10);
    return out;
  }

  /** Every number in the game, by name, in metres, seconds and degrees. For the screen, the log and Luro. */
  facts() {
    const { tap } = this, me = tap.me, plan = tap.plan, tick = tap.rate() / tap.STEP;
    const [x0, z0] = tap.bend(plan, me.y), [x1, z1] = tap.bend(plan, Math.max(0, me.y - 28)), drop = Math.min(28, Math.max(1, me.y));
    const obstacles = [];
    for (let k = 0; k < LOOK; k++) {
      const a = this.ahead(k);
      if (!a) break;
      tap.forgive(a.number);
      const safe = tap.passes(a.layer, a.x, a.z, a.turned);
      obstacles.push({ kind: a.layer.kind, number: a.number + 1, metres: a.metres, seconds: a.seconds, turn_speed: (a.layer.spin ?? 0) * tap.effects.obstacleRate() * deg, safe_if_i_let_go: safe,
        nearest_gap: a.gaps[0] ? { x: a.gaps[0][0], z: a.gaps[0][1], metres: a.gaps[0][2] } : null, gaps: a.gaps.length });
    }
    tap.strict();
    const events = {};
    for (const e of TIMED) { const t = tap.effects.timers.get(e); events[e] = { on: !!t, seconds_left: t?.left ?? 0, seconds_total: t?.total ?? 0 }; }
    const out = Math.hypot(me.x, me.z);
    return {
      game: "dropper", state: tap.mode, level: tap.level + 1, level_name: plan.name, tries: tap.drops,
      position: { x: me.x, y: me.y, z: me.z, from_centre: out, to_wall: PIPE - tap.BODY - out, angle_round_pipe: Math.atan2(me.z, me.x) * deg, map_x: me.x + x0, map_z: me.z + z0 },
      speed: { x: me.vx * tick, y: me.vy * tick, z: me.vz * tick, sideways: Math.hypot(me.vx, me.vz) * tick, heading: Math.atan2(me.vz, me.vx) * deg },
      view: { tilt_x: Math.atan2(z1 - z0, drop) * deg, tilt_z: Math.atan2(x1 - x0, drop) * deg, sway: Math.sin(this.input.now() / 420) * 0.32 * tap.sway * deg },
      hand: { x: this.hand.at[0], y: this.hand.at[1], sprint: this.shift.down },
      progress: { metres_left: me.y, share_done: 1 - me.y / plan.topY, obstacles_passed: me.next, obstacles_total: plan.layers.length, decisions: this.steps, drop_seconds: tap.time, run_seconds: tap.run, clock_speed: tap.rate() },
      streak: { now: this.streak.now, best: this.streak.best, last_ended: this.streak.over && { levels: this.streak.over.levels, by: this.streak.over.by } },
      danger: obstacles, events, shields: tap.effects.shield, waiting_events: tap.queue.map((e) => ({ id: e.id, amount: e.amount })), reset_in: tap.countdown?.left ?? null,
    };
  }
}
export { Dropper as Player };
