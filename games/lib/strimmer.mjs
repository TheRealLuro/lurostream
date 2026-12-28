import { Walk, EXTRA, SCORE, LEVELS } from "./walk.mjs";
import { Strimmer, SENSES, ACTIONS } from "../play/strimmer.mjs";
export { SENSES, ACTIONS, EXTRA, SCORE, LEVELS };

// Every try starts on a lawn of its own: one in five is brand new, and the rest have been cut in strips and patches, up to nearly all of it.
// On a full lawn any way of walking pays. To do well on these, it has to look where grass is left and go there.
function spoil(tap, random) {
  const f = tap.field, spot = () => (random() * 2 - 1) * 50;
  if (random() < 0.8) {
    const much = random();
    // A lawn somebody mowed properly, in lanes, up to some line.
    if (random() < 0.5) {
      const turn = random() * 6.28, s = Math.sin(turn), c = Math.cos(turn), to = -56 + 112 * much;
      for (let a = -78; a < to; a += 2.6) for (let b = -78; b < 78; b += 1.2) if (random() < 0.97) f.cutCircle(a * c - b * s, a * s + b * c, 1.5);
    }
    for (let n = Math.floor(much * 60); n > 0; n--) {
      let x = spot(), z = spot(), turn = random() * 6.28;
      for (let k = 0; k < 40; k++) { f.cutCircle(x, z, 0.6 + random()); x += Math.cos(turn) * 0.8; z += Math.sin(turn) * 0.8; if (random() < 0.05) turn += random() * 2 - 1; }
    }
    for (let n = Math.floor(much * 30); n > 0; n--) f.cutCircle(spot(), spot(), 3 + random() * 9);
  }
  for (let i = 0; i < 40; i++) { const x = spot(), z = spot(); if (!f.blockedAt(x, z)) { tap.body.position.set(x, 0, z); break; } }
  tap.body.rotation.y = random() * 2 * Math.PI;
}
/** Seconds before the same spot counts again. Some events grow grass right under the blade, and standing still there is not playing. */
const AGAIN = 20;
/** Counts the tufts the player's own blade cuts, each spot at most once every AGAIN seconds. */
function credit(w) {
  const { field } = w.tap, cut = field.cutCircle, fell = field.fell.bind(field), last = new Float32Array(field.mask.length);
  let mine = false;
  w.fresh = 0;
  w.forget = () => last.fill(-AGAIN);
  w.forget();
  field.cutCircle = (x, z, r) => { mine = true; try { return cut(x, z, r); } finally { mine = false; } };
  field.fell = (cell, to) => {
    if (mine && to === 0) { if (w.clock - last[cell] >= AGAIN) w.fresh++; last[cell] = w.clock; }
    fell(cell, to);
  };
}
/** For the small picture: from 10, cut, to 250, all still standing. */
const cellAt = (tap, x, z) => {
  let n = 0;
  for (const a of [-0.3, 0.3]) for (const b of [-0.3, 0.3]) n += tap.field.mask[Math.floor((z + b + tap.HALF) / tap.CELL) * tap.SIDE + Math.floor((x + a + tap.HALF) / tap.CELL)] === 255 ? 60 : 0;
  return 10 + n;
};
/** What a tuft is worth: more when there is little left, because it takes longer to get to. From 1 on a full lawn to 4 on one that is nearly done. */
const worth = (left) => Math.min(4, Math.max(0.05, left) ** -0.6);
// A walker with a normal blade can cut about 70 tufts in a tenth of a second.
const points = {
  before: (w) => w.fresh,
  after(w, was) { const n = w.fresh - was, reward = Math.min(3, (n / 60) * worth(w.tap.field.left / 1e6)); return { count: n, own: reward * 60, reward }; },
};
export class Practice extends Walk {
  constructor(seed, o = {}) { super("strimmer", Strimmer, seed, { ...o, points, spoil, cellAt, good: [2, 120] }); credit(this); }
  begin(o) { super.begin(o); this.forget(); this.fresh = 0; }
}
