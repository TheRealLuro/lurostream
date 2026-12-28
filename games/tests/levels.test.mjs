// Every level is a little harder than the one before, in all three games.
import test from "node:test";
import assert from "node:assert/strict";
import { Levels, goalOf, backOf, RULES } from "../play/levels.mjs";
import { paceAfter } from "../play/streak.mjs";

for (const game of ["strimmer", "leaf-blower"]) test(`${game}: levels get harder, and a streak ends when the time runs out`, async () => {
  for (let l = 1; l < 300; l++) { assert.ok(goalOf(game, l + 1) >= goalOf(game, l)); assert.ok(backOf(game, l + 1) > backOf(game, l)); }
  assert.ok(goalOf(game, 2) > goalOf(game, 1) && goalOf(game, 1000) <= RULES[game].last);
  const { Practice } = await import(`../lib/${game}.mjs`), p = new Practice(4, { crowd: "none" });
  await p.ready();
  p.begin({ fresh: true });
  const f = p.tap.field, l = new Levels(game, p.tap, { random: p.random }), clear = () => { for (let i = 0; i < 3000 && l.done < 1; i++) { let n = f.left; for (let k = 0; k < 60 && n - f.left < l.goal; k++) f.cutCircle ? f.cutCircle(p.random() * 90 - 45, p.random() * 90 - 45, 4) : f.suck(p.random() * 90 - 45, p.random() * 90 - 45, 6, 1e5); if (n - f.left >= l.goal) return; } };
  for (let level = 1; level <= 4; level++) { assert.equal(l.level, level); clear(); l.frame(0.1); assert.equal(l.now, level); assert.match(l.line(), new RegExp(`Level ${level} cleared! Level ${level + 1}`)); }
  // What viewers add takes away what was done, and never more than that.
  const cut = f.left; f.cutCircle ? f.cutCircle(20, 20, 3) : f.suck(20, 20, 6, 1e5); l.frame(0.01);
  assert.ok(f.left < cut && l.done > 0, "clearing counts");
  f.addGrass ? f.addGrass(30000, p.random) : p.tap.trees.slice(0, 30).forEach((t) => f.drop(t.x, t.z, 3, 1000));
  l.frame(0.01); assert.equal(l.done, 0);
  l.note({ username: "nightbus", giftName: game === "strimmer" ? "Add Grass" : "Add Leaves" });
  for (let i = 0; i < 900 && l.now; i++) l.frame(0.1);
  assert.deepEqual([l.now, l.best, l.level, l.over.levels, l.over.by?.user], [0, 4, 1, 4, "nightbus"]);
  // A garden that is nearly empty is filled up between levels, and at high levels it comes back by itself.
  if (f.cutCircle) for (let i = 0; i < 9000; i++) f.cutCircle(p.random() * 100 - 50, p.random() * 100 - 50, 2); else for (let i = 0; i < 9000; i++) f.suck(p.random() * 100 - 50, p.random() * 100 - 50, 5, 1e5);
  l.start(40);
  assert.ok((f.ground ?? f.left) > 350000, `only ${f.ground ?? f.left} left`);
  f.cutCircle?.(p.tap.body.position.x + 8, p.tap.body.position.z, 9);
  const was = f.left; for (let i = 0; i < 200; i++) l.frame(0.1);
  assert.ok(f.left - was > 20 * backOf(game, 40) * 0.6, `only ${f.left - was} came back`);
});

test("dropper: every level in a row makes it a little faster, and a crash sets it back", async () => {
  assert.deepEqual([0, 1, 50, 200, 999].map((n) => +paceAfter(n).toFixed(3)), [1, 1.01, 1.5, 3, 3]);
  const { Practice } = await import("../lib/dropper.mjs"), p = new Practice(2, { crowd: "none" }), { tap, me } = p, fall = () => { const y = tap.me.y; for (let i = 0; i < 60; i++) p.frame(); return y - tap.me.y; };
  p.begin({ level: 30, place: false }); assert.equal(tap.pace, 1); const slow = fall();
  p.begin({ level: 30, place: false, streak: 50 }); assert.equal(tap.pace, 1.5); const fast = fall();
  assert.ok(fast > slow * 1.3, `${slow} and ${fast} metres in a second`);
  p.begin({ level: 30, place: false }); me.streak.now = 9; tap.autopilot(true);
  for (let i = 0; i < 9000 && me.streak.now === 9; i++) p.frame();
  if (me.streak.now === 10) assert.equal(tap.pace, 1.1); else assert.equal(tap.pace, 1);
  assert.notEqual(me.streak.now, 9);
});
