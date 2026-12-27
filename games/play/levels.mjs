// Endless levels for the two garden games, which come with none. Every level is a goal and a clock, and every one is a little
// harder: there is more to clear, and more grows back or falls while you work. Clearing one adds to the streak, and running out
// of time ends it. What viewers add takes away from what is done, but never puts anyone in debt.
import PRICES from "./prices.mjs";

/** `first` and `last` are the goals of level 1 and of a level far away. `back` is what comes back each second by then. */
export const RULES = {
  strimmer: { seconds: 60, first: 15000, last: 36000, back: 120, word: "tufts" },
  "leaf-blower": { seconds: 75, first: 10000, last: 32000, back: 120, word: "leaves" },
};
/** 0 at level 1, half way at level 15, and never quite 1. So it keeps getting harder, and never impossible. */
const far = (level) => 1 - Math.exp(-(level - 1) / 20);
export const goalOf = (game, level) => Math.round((RULES[game].first + (RULES[game].last - RULES[game].first) * far(level)) / 100) * 100;
export const backOf = (game, level) => RULES[game].back * far(level);

export class Levels {
  /** `go` moves on to the next level by itself. Practice stays on one level for the whole try. */
  constructor(game, tap, { random = Math.random, go = true } = {}) {
    Object.assign(this, { game, tap, random, go, now: 0, best: 0, over: null, misses: 0, clock: 0, trouble: null, cleared: -99 });
    this.start(1);
  }
  start(level) {
    const { tap, game } = this, f = tap.field;
    this.level = level;
    this.goal = goalOf(game, level);
    this.back = backOf(game, level);
    this.left = RULES[game].seconds;
    this.done = this.owed = 0;
    this.won = false;
    this.began = this.clock;
    if (this.go) this.fill();
    else this.goal = Math.min(this.goal, Math.round(f.left * 0.6)); // practice also starts in gardens that are nearly done
    this.was = f.left;
  }
  /** A garden that is getting empty is filled up again between two levels, so the game never runs out. */
  fill() {
    const f = this.tap.field;
    if (f.addGrass) { if (f.left < 350000) f.addGrass(Math.round((0.6 + this.random() * 0.35) * 1e6 - f.left), this.random); return; }
    // Leaves still on the trees do not count: nobody can blow those away.
    if (f.ground < 200000) for (let i = 0; i < 4000 && f.ground < 420000; i++) this.shed(400);
  }
  /** Some leaves come down under one of the trees. */
  shed(n) {
    const t = this.tap.trees[Math.floor(this.random() * this.tap.trees.length)], turn = this.random() * 6.28, out = Math.sqrt(this.random()) * t.crown;
    return this.tap.field.drop(t.x + Math.cos(turn) * out, t.z + Math.sin(turn) * out, 1.6, n);
  }
  /** Grass comes back in small tufts where it was cut, mostly around the player, but not under the blade. */
  sprout(n) {
    const b = this.tap.body.position, turn = this.random() * 6.28, out = 4 + this.random() * 14, all = this.random() < 0.3;
    const at = (v) => Math.max(-50, Math.min(50, v)), x = all ? (this.random() * 2 - 1) * 50 : at(b.x + Math.cos(turn) * out), z = all ? (this.random() * 2 - 1) * 50 : at(b.z + Math.sin(turn) * out);
    return Math.hypot(x - b.x, z - b.z) < 3 ? 0 : this.tap.field.growCircle(x, z, 0.5 + this.random() * 0.6, n);
  }
  /** Tells it about a gift, so that it can name whoever ended a streak. */
  note(g) { if (PRICES.events[this.game]?.[g.giftName]?.kind === "hinder") this.trouble = { user: g.username, event: g.giftName, at: this.clock }; }
  frame(dt) {
    const f = this.tap.field;
    this.clock += dt;
    this.owed += this.back * dt;
    for (let i = 0; this.owed >= 60 && i < 6; i++) this.owed -= f.growCircle ? this.sprout(Math.round(this.owed)) : this.shed(Math.round(this.owed));
    this.owed = Math.min(this.owed, 600); // nowhere to grow yet: it does not save up for later
    this.done = Math.max(0, this.done + this.was - f.left);
    this.was = f.left;
    this.left -= dt;
    if (!this.won && this.done >= this.goal) {
      this.won = true;
      this.best = Math.max(this.best, ++this.now);
      this.cleared = this.clock;
      if (this.go) this.start(this.level + 1);
    } else if (this.left <= 0 && this.go) {
      const t = this.trouble;
      if (this.now) this.over = { levels: this.now, by: t && t.at >= this.began ? { user: t.user, event: t.event } : null, at: this.clock };
      this.now = 0;
      this.misses++;
      this.start(1);
    }
  }
  /** What the screen shows under the streak. */
  line() {
    const s = Math.max(0, Math.ceil(this.left)), n = (v) => Math.floor(v).toLocaleString("en");
    return `${this.clock - this.cleared < 3 ? `Level ${this.level - 1} cleared! ` : ""}Level ${this.level}: ${n(Math.min(this.done, this.goal))} of ${n(this.goal)} ${RULES[this.game].word}, ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }
  facts() { return { level: this.level, goal: this.goal, done: Math.round(this.done), seconds_left: +this.left.toFixed(1), streak: this.now, best: this.best, last_ended: this.over && { levels: this.over.levels, by: this.over.by } }; }
}
