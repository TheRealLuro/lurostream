// The smallest game the trainer can learn, made to be copied. Catch the stars and dodge the bombs, while viewers
// interfere. It needs no download. To add your own game, copy this file to lib/<name>.mjs and change the parts marked
// 1 to 5. Then: node games/check.mjs <name>, and uv run --script games/train.py <name>
import { Hand, Notice } from "../play/hand.mjs";
import { Viewers, crowdFor, lasting, counted } from "../play/viewers.mjs";
import { dice } from "./page.mjs";

const FRAME = 1 / 60, FRAMES = 6; // the player decides once every 6 frames, so ten times a second
const LONG = 30, LOOK = 4; // seconds in a try, and how many falling things the player looks at

// ---- 1. What viewers can do. Name, side, least, most and usual amount.
export const EVENTS = [
  lasting("Slow Time", "help", 3, 20, 6), lasting("Wide Basket", "help", 3, 20, 8),
  lasting("Flip Controls", "hinder", 3, 20, 6), lasting("Wind", "hinder", 3, 20, 6), counted("Bombs", "hinder", 1, 6, 3),
];
const TIMED = EVENTS.filter((e) => e.unit === "seconds").map((e) => e.gift);

// ---- 2. The game. Yours is probably somewhere else already: then this part only has to read it and pass on the controls.
class Catch {
  constructor(random) { this.random = random; this.begin(); }
  begin() {
    Object.assign(this, { x: 0, speed: 0, clock: 0, wait: 0, things: [], stars: 0, caught: 0, missed: 0, hit: 0, wind: 1 });
    this.left = Object.fromEntries(TIMED.map((e) => [e, 0]));
  }
  get reach() { return this.left["Wide Basket"] > 0 ? 0.26 : 0.14; }
  drop(bomb) { this.things.push({ x: this.random() * 2 - 1, y: 1, bomb }); }
  gift(g) {
    if (g.giftName === "Bombs") for (let i = 0; i < g.amount; i++) this.drop(true);
    else this.left[g.giftName] += g.amount;
    if (g.giftName === "Wind") this.wind = this.random() < 0.5 ? -1 : 1;
  }
  /** `steer` runs from -1 (left) to 1 (right). */
  frame(dt, steer) {
    this.clock += dt;
    for (const e of TIMED) this.left[e] = Math.max(0, this.left[e] - dt);
    this.speed = 1.7 * steer * (this.left["Flip Controls"] > 0 ? -1 : 1) + (this.left.Wind > 0 ? 0.6 * this.wind : 0);
    this.x = Math.max(-1, Math.min(1, this.x + this.speed * dt));
    if ((this.wait -= dt) <= 0) { this.wait = 0.75; this.drop(this.random() < 0.25); }
    for (const t of this.things) t.y -= 0.5 * (this.left["Slow Time"] > 0 ? 0.5 : 1) * dt;
    for (const t of this.things.filter((t) => t.y <= 0)) {
      const got = Math.abs(t.x - this.x) < this.reach;
      if (t.bomb) this.hit += got ? 1 : 0;
      else { this.stars++; got ? this.caught++ : this.missed++; }
    }
    this.things = this.things.filter((t) => t.y > 0);
  }
}

// ---- 3. What the player knows and does. Senses are numbers of about -3 to 3, and only things a person could see.
export const ACTIONS = ["steer"];
export const SENSES = ["x", "speed", "hand", "hand_speed", "flipped", "windy", "wide", "slow"];
for (let i = 0; i < LOOK; i++) SENSES.push(`thing${i}_there`, `thing${i}_off_to_the_side`, `thing${i}_height`, `thing${i}_is_a_bomb`);

class Player {
  constructor(game) { this.game = game; this.hand = new Hand(1, 14); this.notice = new Notice(0.25); }
  rest() { this.hand.rest(); this.notice.rest(); }
  /** What it wants. The hand gets there over the next frames, the way an arm does. */
  act(a) { this.hand.want[0] = Math.max(-1, Math.min(1, a[0])); }
  frame(dt) {
    // A viewer's surprise takes a quarter of a second to notice.
    for (const e of TIMED) this.notice.look(e, this.game.left[e] > 0 ? 1 : 0, dt);
    this.hand.move(dt);
  }
  sense(out) {
    const g = this.game, sees = (e) => this.notice.sees(e);
    let i = 0;
    for (const v of [g.x, g.speed, this.hand.at[0], this.hand.speed[0] / 5, sees("Flip Controls"), sees("Wind") * g.wind, sees("Wide Basket"), sees("Slow Time")]) out[i++] = v;
    const next = [...g.things].sort((a, b) => a.y - b.y);
    for (let k = 0; k < LOOK; k++) {
      const t = next[k];
      out[i++] = t ? 1 : 0; out[i++] = t ? t.x - g.x : 0; out[i++] = t ? t.y : 1; out[i++] = t?.bomb ? 1 : 0;
    }
    return out;
  }
}

// ---- 4. What is written down about each try, and which of these says how good it was.
export const EXTRA = ["ended", "won", "caught", "missed", "hit", "seconds", "jolt"];
export const SCORE = "won";

const MIX = [["none", 0.25], ["normal", 0.25], ["busy", 0.25], ["raid", 0.25]];
export class Practice {
  /** The same seed must always give the same game. `crowd` is "mixed" or "upto4" in training (see crowdFor), or one of CROWDS. */
  constructor(seed, { crowd = "mixed" } = {}) {
    this.random = dice(seed);
    this.crowd = crowd;
    this.game = new Catch(this.random);
    this.me = new Player(this.game);
    this.extra = new Float32Array(EXTRA.length);
    this.begin();
  }
  /** Starts the next try. */
  begin() {
    this.viewers = new Viewers("starter", { crowd: crowdFor(this.crowd, this.random, MIX), random: this.random, events: EVENTS });
    this.game.begin();
    this.me.rest();
    this.extra.fill(0);
  }
  /** One decision: a tenth of a second of play, and what it was worth. */
  step(action) {
    const { game, me, extra } = this, was = { caught: game.caught, missed: game.missed, hit: game.hit }, old = me.hand.want[0];
    me.act(action);
    for (let f = 0; f < FRAMES; f++) {
      for (const g of this.viewers.wait(FRAME)) game.gift(g);
      me.frame(FRAME);
      game.frame(FRAME, me.hand.at[0]);
    }
    // ---- 5. The reward. Say what you want, not how to get it. The last part makes nervous, jerky play cost something.
    const jolt = Math.abs(me.hand.want[0] - old);
    const reward = (game.caught - was.caught) - 0.5 * (game.missed - was.missed) - (game.hit - was.hit) - 0.05 * jolt * jolt;
    const ended = game.clock >= LONG - 1e-6 ? 1 : 0;
    extra.set([ended, Math.max(0, game.caught - game.hit) / Math.max(1, game.stars), game.caught, game.missed, game.hit, game.clock, extra[6] + jolt]);
    return { reward, ended };
  }
}
