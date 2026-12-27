import { Walk, EXTRA, SCORE } from "./walk.mjs";
import { Strimmer, SENSES, ACTIONS } from "../play/strimmer.mjs";
export { SENSES, ACTIONS, EXTRA, SCORE };

// Half the time the lawn is part cut already, in strips and patches, so it learns to finish a lawn too.
function spoil(tap, random) {
  const f = tap.field, spot = () => (random() * 2 - 1) * 50;
  if (random() < 0.6) {
    const much = random();
    for (let n = Math.floor(much * 60); n > 0; n--) {
      let x = spot(), z = spot(), turn = random() * 6.28;
      for (let k = 0; k < 40; k++) { f.cutCircle(x, z, 0.6 + random()); x += Math.cos(turn) * 0.8; z += Math.sin(turn) * 0.8; if (random() < 0.05) turn += random() * 2 - 1; }
    }
    for (let n = Math.floor(much * 14); n > 0; n--) f.cutCircle(spot(), spot(), 3 + random() * 9);
  }
  for (let i = 0; i < 40; i++) { const x = spot(), z = spot(); if (!f.blockedAt(x, z)) { tap.body.position.set(x, 0, z); break; } }
  tap.body.rotation.y = random() * 2 * Math.PI;
}
// A walker with a normal blade can cut about 70 tufts in a tenth of a second.
const points = { before: (w) => w.me.cut, after: (w, was) => { const n = w.me.cut - was; return { count: n, reward: Math.min(3, n / 60) }; } };
export class Practice extends Walk { constructor(seed, o = {}) { super("strimmer", Strimmer, seed, { ...o, points, spoil }); } }
