// Practice in the two walking games: a minute somewhere in the garden, with viewers interfering.
import { start } from "./load.mjs";
import { controls } from "./quiet.mjs";
import { dice } from "./page.mjs";
import { Viewers, crowdFor, varies } from "../play/viewers.mjs";
import { named } from "../live.mjs";

/** The small picture the hub shows: this many cells of a metre each way, with the player in the middle. */
const VIEW = 24;
const DECISION = 0.1; // seconds
export const EXTRA = ["ended", "done", "seconds", "turned", "stood_still", "score"];
export const SCORE = "score";
/** These would only end or pause the practice, so they are left out here. Tests cover them. */
const SKIP = ["Reset Game", "Reset Game Timer", "Reset Game Save"];

/** How often each kind of crowd turns up in practice. Raids cost the most time to play out, so they come least. */
const MIX = [["none", 0.25], ["normal", 0.3], ["busy", 0.25], ["raid", 0.1], ["storm", 0.1]];

export class Walk {
  /**
   * `points` measures what the last decision earned. `spoil` puts the garden in some state other than brand new.
   * Practice runs at 30 pictures a second, which is twice as fast. The hand and the games go by the clock, so it
   * plays the same at 60, which is what the tests and the real screen use.
   */
  constructor(game, Player, seed, { crowd = "mixed", points, spoil, cellAt, seconds = 45, fps = varies(crowd) ? 30 : 60 }) {
    this.dt = 1 / fps;
    this.frames = Math.round(DECISION * fps);
    this.random = dice(seed ^ 0x5bd1e995);
    Object.assign(this, start(game, { seed }));
    this.game = game;
    this.crowd = crowd;
    this.long = seconds;
    this.points = points;
    this.cellAt = cellAt;
    this.spoil = spoil;
    this.extra = new Float32Array(EXTRA.length);
    this.tap.play();
    this.me = new Player(this.tap, controls(this.page, this.tap));
  }
  /** Pictures and models are given up on in the background. Events that bring machines wait until that is done. */
  async ready() {
    for (let i = 0; i < 200 && this.tap.events.modelsReady === false; i++) await new Promise((r) => setTimeout(r, 5));
    if (this.tap.events.modelsReady === false) throw new Error(`${this.game} never finished loading`);
    this.page.refresh(1);
    this.begin();
  }
  begin({ crowd, fresh = false } = {}) {
    const { tap, random } = this;
    tap.calm();
    for (const child of [...tap.scene.children]) if (!this.me.scenery.has(child)) tap.scene.remove(child);
    if (!fresh) this.spoil(tap, random);
    this.viewers = new Viewers(this.game, { crowd: crowd ?? crowdFor(this.crowd, random, MIX), random, skip: SKIP });
    this.me.rest();
    this.extra.fill(0);
    this.clock = this.own = 0;
  }
  frame() {
    for (const g of this.viewers.wait(this.dt)) this.tap.gift(g);
    this.me.frame(this.dt);
    this.page.refresh(1000 * this.dt);
  }
  step(action) {
    const { me, extra } = this, old = me.want.slice(), before = this.points.before(this);
    me.act(action);
    for (let f = 0; f < this.frames; f++) this.frame();
    const earned = this.points.after(this, before), turn = Math.abs(me.want[3] - old[3]), still = Math.hypot(me.speed.x, me.speed.z) < 0.5 ? 1 : 0;
    this.clock += DECISION;
    this.own += earned.own ?? earned.count;
    extra[1] += earned.count; extra[2] = this.clock; extra[3] += Math.abs(me.speed.turn) * 0.1; extra[4] += still / (this.long * 10);
    const ended = this.clock >= this.long - 1e-6 ? 1 : 0;
    extra[0] = ended; extra[5] = this.own / this.clock;
    return { reward: earned.reward - 0.04 * turn * turn - 0.01 * Math.abs(me.want[3]) * Math.abs(me.want[3]), ended };
  }
  /** The garden from above around the player. What the cells mean is up to the game, but 0 is always outside and 1 something in the way. */
  view() {
    const { tap, me } = this, cells = new Uint8Array(VIEW * VIEW), half = VIEW / 2, m = tap.events, to = (v) => +Math.max(0.03, Math.min(0.97, v / VIEW + 0.5)).toFixed(3);
    for (let i = 0; i < cells.length; i++) {
      const x = me.x + (i % VIEW) - half + 0.5, z = me.z + Math.floor(i / VIEW) - half + 0.5;
      if (Math.abs(x) < tap.HALF && Math.abs(z) < tap.HALF) cells[i] = me.blocked(x, z) ? 1 : this.cellAt(tap, x, z);
    }
    const dots = (tap.shredders ?? []).filter((s) => !s.away).map((s) => [to(s.group.position.x - me.x), to(s.group.position.z - me.z)]);
    const on = Object.entries(m.left).filter(([, v]) => v > 0).map(([k]) => named(k));
    if (m.effects.length) on.push(`${m.effects.length} more at work`);
    return { side: VIEW, cells, x: 0.5, z: 0.5, way: [-Math.sin(me.yaw), -Math.cos(me.yaw)].map((v) => +v.toFixed(3)), dots, title: `${Math.round(this.extra[5])}`, note: `${Math.round(this.clock)} of ${this.long} seconds`, on };
  }
}
