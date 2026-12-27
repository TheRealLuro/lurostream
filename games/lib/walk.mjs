// Practice in the two walking games: a minute somewhere in the garden, with viewers interfering.
import { start } from "./load.mjs";
import { controls } from "./quiet.mjs";
import { dice } from "./page.mjs";
import { Viewers, crowdFor, varies } from "../play/viewers.mjs";
import { Levels, RULES } from "../play/levels.mjs";
import { named } from "../live.mjs";

/** The small picture the hub shows: this many cells of a metre each way, with the player in the middle. */
const VIEW = 24;
const DECISION = 0.1; // seconds
export const EXTRA = ["ended", "done", "seconds", "turned", "stood_still", "score", "won", "lost", "backwards"];
/** Levels have no end. Practice plays these, because after them they hardly get harder. */
export const LEVELS = 60;
/** What a metre closer to the patch it chose is worth, until it is there. Walking up and down pays nothing. */
const CLOSER = 0.25, THERE = 5;
/**
 * What a person would not do, as a part of what a good player earns in the same time. Without it a player swings left and right flat out
 * and taps keys four times a second, because that pays a little better. A person walks on, turns when there is a reason to, and holds a key.
 * `back` is for walking backwards, and `lost` for time in which it neither works nor gets closer to the patch it chose, like going over
 * the same ground again. With costs half as high, wiggling along still scored best. Standing still is `lost` too, so it does not pay either.
 */
const COST = { turning: 0.8, jerk: 0.3, key: 0.4, swing: 0.8, back: 0.6, lost: 0.4 };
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
  constructor(game, Player, seed, { crowd = "mixed", points, spoil, cellAt, good, seconds = RULES[game].seconds, fps = varies(crowd) ? 30 : 60 }) {
    this.dt = 1 / fps;
    this.frames = Math.round(DECISION * fps);
    this.random = dice(seed ^ 0x5bd1e995);
    Object.assign(this, start(game, { seed }));
    this.game = game;
    this.crowd = crowd;
    this.long = seconds;
    this.points = points;
    this.good = good; // what a good player earns with one decision: [reward, score]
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
  /** A `fresh` garden is brand new and on level 1, where nothing grows back. */
  begin({ crowd, level, fresh = false } = {}) {
    const { tap, random } = this;
    tap.calm();
    for (const child of [...tap.scene.children]) if (!this.me.scenery.has(child)) tap.scene.remove(child);
    if (!fresh) this.spoil(tap, random);
    this.viewers = new Viewers(this.game, { crowd: crowd ?? crowdFor(this.crowd, random, MIX), random, skip: SKIP });
    this.me.rest();
    this.levels ??= new Levels(this.game, tap, { random: () => this.random(), go: false });
    this.levels.start(fresh ? 1 : 1 + (level ?? Math.floor(random() * LEVELS)));
    this.extra.fill(0);
    this.clock = this.own = 0;
  }
  frame() {
    for (const g of this.viewers.wait(this.dt)) this.tap.gift(g);
    this.levels.frame(this.dt);
    this.me.frame(this.dt);
    this.page.refresh(1000 * this.dt);
  }
  step(action) {
    const { me, extra } = this, before = this.points.before(this), plan = me.plan?.target >= 0 ? me.plan : null, far = plan ? Math.max(THERE, plan.metres(me.x, me.z)) : 0, { keys, swings } = me.fuss;
    me.act(action);
    for (let f = 0; f < this.frames; f++) this.frame();
    const earned = this.points.after(this, before), hand = me.mouse, still = Math.hypot(me.speed.x, me.speed.z) < 0.5 ? 1 : 0;
    this.clock += DECISION;
    const closer = plan ? Math.max(-1, Math.min(1, far - Math.max(THERE, plan.metres(me.x, me.z)))) : 0;
    const behind = Math.max(0, Math.sin(me.yaw) * me.speed.x + Math.cos(me.yaw) * me.speed.z), lost = earned.reward < 0.1 * this.good[0] && closer < 0.05 ? 1 : 0;
    const fuss = COST.back * Math.min(1, behind / 3) + COST.lost * lost + COST.turning * hand.at[0] ** 2 + COST.jerk * Math.min(1, (hand.speed[0] / 3) ** 2) + COST.key * (me.fuss.keys - keys) + COST.swing * (me.fuss.swings - swings);
    this.own += (earned.own ?? earned.count) - fuss * this.good[1];
    extra[1] += earned.count; extra[2] = this.clock; extra[3] += Math.abs(me.speed.turn) * 0.1; extra[4] += still / (this.long * 10);
    const ended = this.clock >= this.long - 1e-6 ? 1 : 0;
    extra[0] = ended; extra[5] = this.own / this.clock; extra[6] = this.levels.won ? 1 : 0;
    extra[7] += lost / (this.long * 10); extra[8] += (behind > 0.5 ? 1 : 0) / (this.long * 10);
    return { reward: earned.reward - fuss * this.good[0] + CLOSER * closer, ended };
  }
  result() { return this.levels.won ? "won" : "missed"; }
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
    return { side: VIEW, cells, x: 0.5, z: 0.5, way: [-Math.sin(me.yaw), -Math.cos(me.yaw)].map((v) => +v.toFixed(3)), dots, title: `Level ${this.levels.level}`, note: `${Math.round(100 * Math.min(1, this.levels.done / Math.max(1, this.levels.goal)))}% done, ${Math.max(0, Math.round(this.long - this.clock))} s left`, on };
  }
}
