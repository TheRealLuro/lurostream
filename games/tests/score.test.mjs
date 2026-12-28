// The score must be about what the player does, not about what viewers' events do.   node --test games/tests/score.test.mjs
import test from "node:test";
import assert from "node:assert/strict";

const make = async (game) => { const { Practice, ACTIONS } = await import(`../lib/${game}.mjs`), p = new Practice(3, { crowd: "none" }); await p.ready(); return { p, tap: p.tap, still: new Float32Array(ACTIONS.length) }; };

test("strimmer: cutting the same spot over and over earns next to nothing, walking does", async () => {
  const { p, tap, still } = await make("strimmer");
  p.begin({ crowd: "none", fresh: true });
  // Rain, seeds and the fertiliser truck do this: the grass is back as soon as it is cut.
  for (let i = 0; i < 100; i++) { p.step(still); tap.field.growCircle(p.me.x, p.me.z, 6); }
  assert.ok(p.me.cut > 5 * p.fresh, `cut ${p.me.cut}, of which ${p.fresh} count`);
  p.begin({ crowd: "none", fresh: true }); assert.equal(p.fresh, 0);
  const walk = still.slice(); walk[0] = 1;
  for (let i = 0; i < 100; i++) p.step(walk);
  assert.ok(p.fresh > 1000 && p.fresh <= p.me.cut, `${p.fresh} of ${p.me.cut}`);
});

test("leaf-blower: what viewers dump does not count, blowing leaves toward a shredder does", async () => {
  const { p, tap, still } = await make("leaf-blower"), off = still.slice();
  p.begin({ crowd: "none", fresh: true });
  tap.events.left.stall = 99; // the blower is always on, so only a viewer can switch it off
  for (let i = 0; i < 20; i++) p.step(off);
  const was = p.moved, left = tap.field.left;
  for (const giftName of ["Add Leaves", "Balloon Drop", "Giant Leaf"]) tap.gift({ type: "gift", giftName, amount: 20, count: 1, username: "a" });
  for (let i = 0; i < 100; i++) p.step(off);
  assert.notEqual(tap.field.left, left, "the events did nothing");
  assert.equal(p.moved, was);
  const s = tap.shredders[0].group.position, on = still.slice(); on[4] = 1; let best = -Infinity, worst = Infinity;
  for (let k = 0; k < 8; k++) for (const turned of [0, Math.PI]) {
    p.begin({ crowd: "none", fresh: true });
    const yaw = (k / 8) * 2 * Math.PI; const far = turned ? 4 : 9; tap.body.position.set(s.x + Math.sin(yaw) * far, 0, s.z + Math.cos(yaw) * far); // only the last 8 m count tap.body.rotation.y = yaw + turned;
    const before = p.moved; for (let i = 0; i < 15; i++) p.step(on);
    if (turned) worst = Math.min(worst, p.moved - before); else best = Math.max(best, p.moved - before);
  }
  assert.ok(best > 1000 && worst < -1000, `toward a shredder ${best}, away from it ${worst}`);
});
