// Events that undo each other cancel out, in the real games.   node --test games/tests/cancel.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { cancelOut } from "../play/walker.mjs";

test("the longer one keeps the difference, and equal ones are both gone", () => {
  const left = { fast: 10, slow: 4, wide: 7, narrow: 7, fog: 5 };
  cancelOut(left, [["fast", "slow"], ["wide", "narrow"], ["big", "small"]]);
  assert.deepEqual(left, { fast: 6, slow: 0, wide: 0, narrow: 0, fog: 5 });
});

const PAIRS = {
  dropper: [["Slow Down", "Speed Up", "slow_down", "speed_up"], ["Freeze Obstacles", "Spin Obstacles Faster", "freeze_obstacles", "spin_faster"]],
  strimmer: [["Speed Boost", "Slow Player", "fast", "slow"], ["Wider Blade", "Narrow Blade", "wide", "narrow"]],
  "leaf-blower": [["Speed Boost", "Slow Player", "fast", "slow"], ["Bigger Blower", "Smaller Blower", "big", "small"]],
};
for (const [game, pairs] of Object.entries(PAIRS)) test(`${game}: opposite events cancel out in the game itself`, async () => {
  const { Practice } = await import(`../lib/${game}.mjs`), p = new Practice(6, { crowd: "none" });
  await p.ready?.();
  const left = (id) => (game === "dropper" ? p.tap.effects.timers.get(id)?.left ?? 0 : p.tap.events.left[id]);
  const send = (giftName, amount) => { p.tap.gift({ type: "gift", giftName, amount, count: 1, username: "a" }); for (let f = 0; f < 90; f++) p.frame(); };
  for (const [a, b, ida, idb] of pairs) for (const [first, second, one, two] of [[a, b, ida, idb], [b, a, idb, ida]]) {
    const fresh = () => p.begin(game === "dropper" ? { level: 0, crowd: "none", place: false } : { crowd: "none" });
    fresh(); send(first, 12); send(second, 5);
    assert.ok(left(one) > 2.5 && left(one) < 6.5 && left(two) === 0, `${first} 12 s against ${second} 5 s: ${left(one)} and ${left(two)}`);
    fresh(); send(first, 5); send(second, 12);
    assert.ok(left(two) > 5 && left(two) < 10 && left(one) === 0, `${first} 5 s against ${second} 12 s: ${left(one)} and ${left(two)}`);
    if (game === "dropper") { fresh(); send(first, 5); p.tap.gift({ type: "gift", giftName: second, amount: 12, count: 1, username: "a" }); p.frame(); assert.ok(p.tap.queue.every((e) => Number.isInteger(e.amount)), "the screen shows whole seconds"); }
    fresh(); for (const g of [first, second]) p.tap.gift({ type: "gift", giftName: g, amount: 9, count: 1, username: "a" });
    for (let f = 0; f < 90; f++) p.frame();
    assert.ok(left(one) < 0.1 && left(two) < 0.8, `the same length: ${left(one)} and ${left(two)}`);
  }
});
