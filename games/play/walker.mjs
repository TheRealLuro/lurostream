// What Strimmer and Leaf Blower have in common: a person walking a square garden with WASD and a mouse.
// Runs with drawing off and inside the real game, so it uses nothing that only one of them has.
import { Hand, Key, Notice } from "./hand.mjs";

export const EVERY = 0.1; // seconds between decisions
export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
export const deg = 180 / Math.PI;
const PIXEL = 0.0023; // how far one mouse pixel turns the view, from the game

/**
 * Our own rule, which the games do not have: two events that undo each other cancel out. The longer one keeps the difference, and
 * two of the same length are both gone. `left` holds the seconds left of every event.
 */
export function cancelOut(left, pairs) {
  for (const [a, b] of pairs) {
    if (!(left[a] > 0 && left[b] > 0)) continue;
    const more = Math.abs(left[a] - left[b]) < 0.05 ? 0 : left[a] - left[b];
    left[a] = Math.max(0, more);
    left[b] = Math.max(0, -more);
  }
}

export class Walker {
  constructor(tap, input) {
    this.tap = tap;
    this.input = input;
    this.turns = 1.8; // the fastest a relaxed hand turns, in radians a second
    this.mouse = new Hand(1, 5); // turns start and end gently
    this.keys = { KeyW: new Key(0.4, 0.35), KeyS: new Key(0.4, 0.35), KeyA: new Key(0.4, 0.35), KeyD: new Key(0.4, 0.35), ShiftLeft: new Key(0.8, 0.35), Space: new Key(0.5, 0.35), KeyF: new Key(0.2) };
    this.fuss = { keys: 0, swings: 0 }; // keys pressed or let go, and turns that changed sides
    this.side = 0;
    this.want = [0, 0, 0, 0, 1];
    this.notice = new Notice(0.25);
    this.speed = { x: 0, z: 0, turn: 0 };
    this.old = { x: 0, z: 0, yaw: 0 };
    this.pinned = this.free = 0; // seconds it has pushed without moving, and seconds left of stepping free
    this.part = 0; // a mouse moves in whole pixels, so the rest is carried over
    this.decisions = 0;
    this.plan = null; // made by the game's own player
    this.scenery = new Set(tap.scene.children);
    this.movers = [];
  }
  rest() {
    this.mouse.rest();
    this.notice.rest();
    for (const [code, k] of Object.entries(this.keys)) { if (k.down) this.input.key(code, false); k.rest(); }
    this.plan?.reset();
    this.want = [0, 0, 0, 0, 1];
    this.part = this.decisions = this.side = this.pinned = this.free = 0;
    this.fuss = { keys: 0, swings: 0 };
    const b = this.tap.body;
    this.old = { x: b.position.x, z: b.position.z, yaw: b.rotation.y };
    this.speed = { x: 0, z: 0, turn: 0 };
    this.movers = [];
  }
  get alive() { return this.tap.finale.state === "idle"; }
  get progress() { return 1 - this.tap.field.left / 1e6; }
  get x() { return this.tap.body.position.x; }
  get z() { return this.tap.body.position.z; }
  get yaw() { return this.tap.body.rotation.y; }
  /** walk: -1 back to 1 forward, side: -1 left to 1 right, run, turn: -1 left to 1 right, and the machine's trigger. */
  act(a) {
    this.want = Array.from(a, (v) => clamp(v, -1, 1));
    this.mouse.want[0] = this.want[3];
    this.decisions++;
  }
  press(code, want, dt) { if (this.keys[code].move(want, dt)) { if (code !== "KeyF") this.fuss.keys++; this.input.key(code, this.keys[code].down); } }
  /** Call once before every frame of the game. */
  frame(dt) {
    cancelOut(this.tap.events.left, this.undo);
    const [wantWalk, wantStrafe, run, , fire = 1] = this.want, [walk, strafe] = this.stepFree(wantWalk, wantStrafe, dt);
    // Unsure means walking on. Stopping takes a clear decision, or it could stand there undecided for ever.
    this.press("KeyW", walk + 0.25, dt); this.press("KeyS", -walk - 0.5, dt);
    this.press("KeyD", strafe - 0.25, dt); this.press("KeyA", -strafe - 0.25, dt);
    this.press("ShiftLeft", run, dt); this.press("Space", fire, dt);
    this.mouse.move(dt);
    const side = Math.abs(this.mouse.at[0]) > 0.08 ? Math.sign(this.mouse.at[0]) : 0;
    if (side && side !== this.side) { if (this.side) this.fuss.swings++; this.side = side; }
    this.part += (this.mouse.at[0] * this.turns * dt) / PIXEL;
    const pixels = Math.trunc(this.part);
    if (pixels) { this.input.turn(pixels); this.part -= pixels; }
    // Speed as it really turned out, whatever the viewers did to it.
    if (dt > 0) {
      const soft = 1 - Math.exp(-dt * 12);
      this.speed.x += ((this.x - this.old.x) / dt - this.speed.x) * soft; this.speed.z += ((this.z - this.old.z) / dt - this.speed.z) * soft;
      this.speed.turn += ((this.yaw - this.old.yaw) / dt - this.speed.turn) * soft;
    }
    this.old = { x: this.x, z: this.z, yaw: this.yaw };
    this.watch(dt);
    this.look(dt);
  }
  /**
   * Keys held for half a second without getting anywhere mean that something is in the way, like a tree behind its back. Then it steps
   * towards the most open side for a moment, as anyone would. Without this it can push against a tree for ever.
   */
  stepFree(walk, strafe, dt) {
    if (this.free > 0) { this.free -= dt; return this.out; }
    const pushing = ["KeyW", "KeyS", "KeyA", "KeyD"].some((k) => this.keys[k].down), caged = this.tap.events.left.jail > 0 || !!this.tap.events.mods.jail;
    this.pinned = pushing && !caged && Math.hypot(this.speed.x, this.speed.z) < 0.3 ? this.pinned + dt : 0;
    if (this.pinned < 0.5) return [walk, strafe];
    const room = this.room((x, z) => this.blocked(x, z), 5), open = room.map((m, d) => m + room[(d + 1) % 8] / 2 + room[(d + 7) % 8] / 2), turn = (open.indexOf(Math.max(...open)) / 8) * 2 * Math.PI;
    const part = (v) => (Math.abs(v) < 0.3 ? 0 : Math.sign(v));
    this.out = [part(Math.cos(turn)), part(Math.sin(turn))];
    this.pinned = 0; this.free = 0.9;
    return this.out;
  }
  /** Follows everything a viewer has brought into the garden: machines, animals, storms. */
  watch(dt) {
    const known = new Map(this.movers.map((m) => [m.thing, m])), now = [];
    for (const thing of this.tap.scene.children) {
      if (this.scenery.has(thing) || !thing.visible) continue;
      const p = thing.position, m = known.get(thing) ?? { thing, x: p.x, y: p.y, z: p.z, vx: 0, vz: 0, age: 0 };
      if (dt > 0) { const soft = 1 - Math.exp(-dt * 8); m.vx += ((p.x - m.x) / dt - m.vx) * soft; m.vz += ((p.z - m.z) / dt - m.vz) * soft; }
      m.x = p.x; m.y = p.y; m.z = p.z; m.age += dt;
      now.push(m);
    }
    this.movers = now;
  }
  look() {}
  /** Pairs of events that undo each other. */
  get undo() { return []; }
  /** Turns a place in the garden into "ahead of me" and "to my right", in metres. */
  toMe(x, z) {
    const dx = x - this.x, dz = z - this.z, s = Math.sin(this.yaw), c = Math.cos(this.yaw);
    return [-s * dx - c * dz, c * dx - s * dz];
  }
  fromMe(ahead, right) {
    const s = Math.sin(this.yaw), c = Math.cos(this.yaw);
    return [this.x - s * ahead + c * right, this.z - c * ahead - s * right];
  }
  /** Metres I can walk before something is in the way, for 8 directions, clockwise from straight ahead. */
  room(blocked, most = 10) {
    return Array.from({ length: 8 }, (_, d) => {
      const turn = (d / 8) * 2 * Math.PI, f = Math.cos(turn), r = Math.sin(turn);
      for (let m = 0.5; m <= most; m += 0.5) { const [x, z] = this.fromMe(f * m, r * m); if (blocked(x, z)) return m - 0.5; }
      return most;
    });
  }
  /** The parts of a walker every game shares, for the model. */
  body(out, i) {
    const { tap, keys } = this, s = Math.sin(this.yaw), c = Math.cos(this.yaw), { x, z, turn } = this.speed;
    out[i++] = this.x / tap.HALF; out[i++] = this.z / tap.HALF; out[i++] = s; out[i++] = c;
    out[i++] = (-s * x - c * z) / 6; out[i++] = (c * x - s * z) / 6; out[i++] = turn / 3; out[i++] = this.mouse.at[0]; out[i++] = clamp(this.mouse.speed[0] / 5, -2, 2);
    for (const k of ["KeyW", "KeyS", "KeyA", "KeyD", "ShiftLeft", "Space"]) out[i++] = keys[k].down ? 1 : 0;
    return i;
  }
  /** The nearest things viewers brought, for the model: where they are and where they are going. */
  company(out, i, most) {
    const near = this.movers.filter((m) => m.age > 0.25).map((m) => ({ m, d: Math.hypot(m.x - this.x, m.z - this.z) })).sort((a, b) => a.d - b.d);
    for (let k = 0; k < most; k++) {
      const n = near[k];
      if (!n) { for (let j = 0; j < 5; j++) out[i++] = 0; continue; }
      const [ahead, right] = this.toMe(n.m.x, n.m.z), s = Math.sin(this.yaw), c = Math.cos(this.yaw);
      out[i++] = 1; out[i++] = clamp(ahead / 15, -3, 3); out[i++] = clamp(right / 15, -3, 3);
      out[i++] = clamp((-s * n.m.vx - c * n.m.vz) / 8, -3, 3); out[i++] = clamp((c * n.m.vx - s * n.m.vz) / 8, -3, 3);
    }
    return i;
  }
  /** Everything viewers brought, however many there are: how crowded it is in 8 directions, clockwise from straight ahead, and how much is going on. */
  crowdAround(out, i, flags) {
    const start = i;
    for (let k = 0; k < 8; k++) out[i++] = 0;
    let n = 0;
    for (const m of this.movers) {
      if (m.age <= 0.25) continue;
      const [ahead, right] = this.toMe(m.x, m.z), way = Math.round((Math.atan2(right, ahead) / (2 * Math.PI)) * 8 + 8) % 8;
      out[start + way] += 1 / (1 + Math.hypot(ahead, right) / 4);
      n++;
    }
    out[i++] = n / 10;
    out[i++] = flags.reduce((sum, f) => sum + (this.notice.sees(f) ? 1 : 0), 0) / 10;
    return i;
  }
  /** Position, turning and movement by name, in metres, seconds and degrees. */
  whereabouts() {
    const { tap } = this, wrap = (a) => ((((a * deg) % 360) + 540) % 360) - 180, m = tap.events.mods;
    return {
      position: { x: this.x, y: 0, z: this.z, to_edge: tap.HALF - Math.max(Math.abs(this.x), Math.abs(this.z)) },
      rotation: { yaw: wrap(this.yaw), pitch: (tap.pitch ?? 0) * deg, roll: wrap(m.roll ?? 0), turning: this.speed.turn * deg },
      speed: { x: this.speed.x, z: this.speed.z, metres_a_second: Math.hypot(this.speed.x, this.speed.z) },
      hand: { mouse: this.mouse.at[0], keys: Object.keys(this.keys).filter((k) => this.keys[k].down) },
      steps_taken: Math.floor(tap.stride / Math.PI), decisions: this.decisions,
      visitors: this.movers.map((v) => ({ x: v.x, y: v.y, z: v.z, metres: Math.hypot(v.x - this.x, v.z - this.z), speed: Math.hypot(v.vx, v.vz) })),
    };
  }
  /** Every event's seconds left, what is queued, and the run's reset clock. */
  happenings() {
    const { tap } = this, e = tap.events;
    return { events: Object.fromEntries(Object.entries(e.left).map(([k, v]) => [k, Math.max(0, v)])), effects_running: e.effects.length, waiting_events: (tap.bridge?.held?.length ?? 0) + (e.waiting?.length ?? 0) + (e.queue?.length ?? 0),
      jail_seconds: e.mods.jailLeft, reset_in: tap.reset.left > 0 ? tap.reset.left : null, shields: tap.reset.shields };
  }
}
export const BODY = ["x", "z", "yaw_sin", "yaw_cos", "speed_ahead", "speed_right", "turning", "hand", "hand_speed", "key_w", "key_s", "key_a", "key_d", "key_run", "key_fire"];
export const visitors = (most) => Array.from({ length: most }, (_, k) => ["there", "ahead", "right", "coming_ahead", "coming_right"].map((n) => `visitor${k}_${n}`)).flat();
export const CROWDED = [...Array.from({ length: 8 }, (_, d) => `things_${d * 45}deg`), "things_there", "events_running"];
