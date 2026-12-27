// The streak that viewers try to ruin: levels finished in a row without a crash. A skipped level does not count, and being sent
// back does not end it. Only a crash does.
export class Streak {
  constructor(tap) { Object.assign(this, { tap, now: 0, best: 0, over: null, mode: tap.mode, clock: 0, trouble: null, since: 0 }); }
  frame(dt) {
    const { tap } = this;
    this.clock += dt;
    if (tap.trouble !== this.trouble) { this.trouble = tap.trouble; this.since = this.clock; }
    if (tap.mode === this.mode) return;
    this.mode = tap.mode;
    if (this.mode === "won") this.best = Math.max(this.best, ++this.now);
    else if (this.mode === "dead" && this.now) { this.over = { levels: this.now, by: this.blame(), at: this.clock }; this.now = 0; }
  }
  /** The viewer whose event did it: the last one that made it harder, if it was just now or is still going on. */
  blame() {
    const t = this.trouble;
    return t && (this.clock - this.since < 6 || this.tap.effects.timers.has(t.id)) ? { user: t.user, event: t.label } : null;
  }
}
