// A hand on the mouse. The player only ever says where it wants to be; the hand gets there the way an arm does:
// it speeds up, slows down and never jumps. Training happens with this hand in place, so nothing has to be
// smoothed afterwards. The same steps give the same movement at any frame rate.
export class Hand {
  /** `pace` is how quick the hand is. 12 reaches a new spot in about 0.4 s, like a relaxed wrist. */
  constructor(axes = 2, pace = 12) {
    this.pace = pace;
    this.want = new Float64Array(axes); // where the player wants it
    this.lead = new Float64Array(axes); // the same, with the sudden change taken out
    this.at = new Float64Array(axes);
    this.speed = new Float64Array(axes);
  }
  rest() { for (const a of [this.want, this.lead, this.at, this.speed]) a.fill(0); }
  move(dt) {
    const soft = 1 - Math.exp(-dt * 25), w = this.pace, fade = Math.exp(-w * dt);
    for (let i = 0; i < this.at.length; i++) {
      this.lead[i] += (this.want[i] - this.lead[i]) * soft;
      const off = this.at[i] - this.lead[i], push = (this.speed[i] + w * off) * dt;
      this.speed[i] = (this.speed[i] - w * push) * fade;
      this.at[i] = this.lead[i] + (off + push) * fade;
    }
  }
}

/** A key is held or let go, never flickered: it stays the way it is for at least `least` seconds. */
export class Key {
  constructor(least = 0.18, edge = 0.25) { this.least = least; this.edge = edge; this.down = false; this.since = 1; }
  rest() { this.down = false; this.since = 1; }
  /** `want` runs from -1 to 1. The middle leaves the key alone. Returns true when it changed. */
  move(want, dt) {
    this.since += dt;
    const next = want > this.edge ? true : want < -this.edge ? false : this.down;
    if (next === this.down || this.since < this.least) return false;
    this.down = next;
    this.since = 0;
    return true;
  }
}

/** What the player has noticed. A viewer's surprise takes a person about a quarter of a second to see. */
export class Notice {
  constructor(delay = 0.25) { this.delay = delay; this.known = new Map(); this.late = new Map(); }
  rest() { this.known.clear(); this.late.clear(); }
  /** Tell it what is really going on. It believes a change only once that change has lasted long enough. */
  look(name, value, dt) {
    if ((this.known.get(name) ?? 0) === value) { this.late.set(name, 0); return; }
    const t = (this.late.get(name) ?? 0) + dt;
    this.late.set(name, t);
    if (t >= this.delay) { this.known.set(name, value); this.late.set(name, 0); }
  }
  sees(name) { return this.known.get(name) ?? 0; }
}
