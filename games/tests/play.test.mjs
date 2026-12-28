// The hand moves like a hand, surprises take a moment to notice, and the crowd stays inside the app's limits.
import test from "node:test";
import assert from "node:assert/strict";
import { Hand, Key, Notice } from "../play/hand.mjs";
import { Brain } from "../play/brain.mjs";
import PRICES from "../play/prices.mjs";
import { Viewers, EVENTS, CROWDS, STEPS, crowdFor } from "../play/viewers.mjs";
import { dice } from "../lib/page.mjs";

test("the hand never jumps, however wildly the player changes its mind", () => {
  const hand = new Hand(2, 12), random = dice(1);
  let old = 0, speed = 0, step = 0, jerk = 0;
  for (let f = 0; f < 6000; f++) {
    if (f % 6 === 0) hand.want[0] = random() * 2 - 1;
    hand.move(1 / 60);
    const s = hand.at[0] - old;
    step = Math.max(step, Math.abs(s)); jerk = Math.max(jerk, Math.abs(s - speed));
    old = hand.at[0]; speed = s;
  }
  assert.ok(step < 0.15, `moved ${step} in one frame`);
  assert.ok(jerk < 0.06, `changed speed by ${jerk} in one frame`);
});

test("the hand arrives in under half a second without overshooting", () => {
  const hand = new Hand(1, 12);
  hand.want[0] = 1;
  let most = 0, there = 0;
  for (let f = 1; f <= 60; f++) { hand.move(1 / 60); most = Math.max(most, hand.at[0]); if (!there && hand.at[0] > 0.9) there = f / 60; }
  assert.ok(there > 0.15 && there < 0.5, `took ${there} s`);
  assert.ok(most < 1.02, `went to ${most}`);
});

test("the hand moves the same at 30, 60 and 144 frames a second", () => {
  const ends = [30, 60, 144].map((rate) => { const h = new Hand(1, 12); h.want[0] = 1; for (let i = 0; i < rate * 0.3; i++) h.move(1 / rate); return h.at[0]; });
  assert.ok(Math.max(...ends) - Math.min(...ends) < 0.05, ends.join(" "));
});

test("a key is never flickered", () => {
  const key = new Key(0.2), random = dice(2);
  let since = 1, least = 1;
  for (let f = 0; f < 6000; f++) { since += 1 / 60; if (key.move(random() * 2 - 1, 1 / 60)) { least = Math.min(least, since); since = 0; } }
  assert.ok(least >= 0.2 - 1e-9, `held for only ${least} s`);
});

test("a surprise is noticed after a quarter of a second, not at once", () => {
  const n = new Notice(0.25);
  let when = 0;
  for (let f = 1; f <= 60 && !when; f++) { n.look("flip", 1, 1 / 60); if (n.sees("flip")) when = f / 60; }
  assert.ok(when >= 0.25 && when < 0.3, `noticed after ${when} s`);
});

for (const game of Object.keys(EVENTS)) test(`${game}: every event has a price and a real gift, and gets donated within the app's limits`, () => {
  assert.deepEqual(Object.keys(PRICES.events[game]).sort(), EVENTS[game].map((e) => e.gift).sort());
  for (const e of EVENTS[game]) { assert.equal(PRICES.events[game][e.gift].kind, e.kind); assert.ok(PRICES.gifts[PRICES.events[game][e.gift].coins].length); }
  for (const coins of Object.keys(PRICES.gifts)) assert.ok(PRICES.gifts[coins].length >= Object.values(PRICES.events[game]).filter((e) => e.coins === Number(coins)).length, `not enough gifts for ${coins}`);
  for (const crowd of [...Object.keys(CROWDS).filter((c) => c !== "none"), 1, 4, "9"]) {
    const v = new Viewers(game, { crowd, random: dice(3) }), seen = new Set(), limits = new Map(EVENTS[game].map((e) => [e.gift, e]));
    for (let i = 0; i < 12000; i++) {
      const g = v.donate(0), e = limits.get(g.giftName);
      seen.add(g.giftName);
      assert.ok(g.count >= 1 && g.count <= 1000 && g.username);
      if (e.unit === "none") assert.equal(g.amount, undefined); else assert.ok(g.amount >= e.least && g.amount <= e.most, `${g.giftName} ${g.amount}`);
    }
    assert.equal(seen.size, EVENTS[game].length, crowd);
  }
});

const play = (game, crowd, seconds = 36000) => { const v = new Viewers(game, { crowd, random: dice(4) }), got = {}; let most = 0, many = 0; for (let i = 0; i < seconds * 5; i++) { for (const g of v.wait(0.2)) got[g.giftName] = (got[g.giftName] ?? 0) + 1; most = Math.max(most, v.running.size); many += v.running.size >= 8 ? 1 : 0; } return { got, most, share: many / seconds / 5 }; };
test("cheap gifts come far more often than dear ones, and prices can be changed", () => {
  const { got } = play("dropper", "1", 400000); // hardly any trolls yet
  assert.ok(got.Blur > 2 * got.Push && got.Push > 5 * (got["Restart Game"] ?? 0), JSON.stringify(got));
  const other = play("dropper", "7:10:Push=0,Blur=99,Flip Controls=1").got;
  assert.ok(!other.Push && other["Flip Controls"] > 3 * other.Blur, JSON.stringify(other));
  assert.throws(() => new Viewers("dropper", { crowd: "7:10:Push" }));
});
for (const game of Object.keys(EVENTS)) test(`${game}: trolls and attacks grow with the steps, and an attack can always be fought`, () => {
  const kind = Object.fromEntries(EVENTS[game].map((e) => [e.gift, e.kind])), seen = [2, 6, 10].map((step) => {
    const v = new Viewers(game, { crowd: step, random: dice(9) });
    let harm = 0, all = 0, attacks = 0, was = 0;
    for (let i = 0; i < 400000; i++) {
      for (const g of v.wait(0.1)) { all++; harm += kind[g.giftName] === "hinder" ? 1 : 0; }
      if (v.attack.until !== was) { was = v.attack.until; attacks++; for (const e of v.attack.row) assert.ok(e.kind === "help" || !/Restart|Reset|Previous|Jail|Teleport|Stall/.test(e.gift), e.gift); }
    }
    return { harm: harm / all, attacks };
  });
  assert.ok(seen[2].harm > seen[0].harm && seen[1].attacks > 5 * seen[0].attacks && seen[2].attacks > 2 * seen[1].attacks, JSON.stringify(seen));
});
for (const game of Object.keys(EVENTS)) test(`${game}: many events at once are rare, and never more than the streamer allows`, () => {
  assert.ok(play(game, "4").share < 0.002);
  assert.ok(play(game, "10").share < 0.05);
  assert.equal(play(game, "10:3").most, 3);
  assert.ok(play(game, "10").most > 6);
});

test("crowds donate about as often as they say", () => {
  const v = new Viewers("dropper", { crowd: "normal", random: dice(4) });
  let n = 0;
  for (let i = 0; i < 36000; i++) n += v.wait(0.1).length;
  assert.ok(3600 / n > 4 && 3600 / n < 10, `one every ${3600 / n} s`);
  assert.equal(new Viewers("dropper", { crowd: "none" }).wait(1e6).length, 0);
});

test("each step up brings more donations", () => {
  const often = (crowd) => { const v = new Viewers("dropper", { crowd, random: dice(8) }); let n = 0; for (let i = 0; i < 60000; i++) n += v.wait(0.1).length; return n; };
  const steps = Array.from({ length: 10 }, (_, i) => often(i + 1));
  for (let i = 1; i < 10; i++) assert.ok(steps[i] > steps[i - 1] * 1.1, `${steps}`);
  assert.throws(() => new Viewers("dropper", { crowd: "11" }));
});

for (const game of Object.keys(EVENTS)) test(`${game}: a pile-up keeps 4, 7 or 10 events running, never more, and only ones a player can fight`, () => {
  const kinds = new Map(EVENTS[game].map((e) => [e.gift, e]));
  for (const [step, pile] of [["pile4", 4], ["pile7", 7], ["pile10", 10]]) {
    const v = new Viewers(game, { crowd: step, random: dice(5) });
    let sum = 0, n = 0;
    for (let i = 0; i < 18000; i++) {
      for (const g of v.wait(1 / 60)) {
        assert.ok(!/^(Jail|Teleport|Stall|Reset|Restart|Next|Previous)/.test(g.giftName), g.giftName);
        const e = kinds.get(g.giftName);
        assert.ok(e.unit === "none" || (g.amount >= e.least && g.amount <= e.most));
      }
      assert.ok(v.running.size <= pile && !(v.running.has("Slow Down") && v.running.has("Speed Up")));
      if (i > 60) { sum += v.running.size; n++; }
    }
    const most = game === "dropper" ? Math.min(8, pile) : pile; // Dropper only has eight that go together
    assert.ok(sum / n > most * 0.85, `step ${step}: ${sum / n} at once`);
  }
});

test("a player from before new senses were added still plays the same, and one that misses a sense is refused", () => {
  const saved = { senses: ["b", "a"], mean: [0, 1], scale: [1, 2], layers: [{ in: 2, out: 1, weight: [1, 10], bias: [0] }] };
  assert.equal(new Brain(saved, ["a", "new", "b"]).think([2, 99, 3])[0], 3 + 10 * 2);
  assert.throws(() => new Brain(saved, ["a", "new"]));
});

test("practice at a step is mostly that step, keeps the easier ones, and peeks one ahead", () => {
  const random = dice(2), seen = {};
  for (let i = 0; i < 20000; i++) { const c = crowdFor("upto4", random); seen[c] = (seen[c] ?? 0) + 1 / 20000; }
  assert.deepEqual(Object.keys(seen).sort(), ["1", "2", "3", "4", "5", "none"]);
  assert.ok(seen[4] > 0.55 && seen[5] > 0.08 && seen[5] < 0.12 && seen.none > 0.05, JSON.stringify(seen));
  assert.equal(crowdFor("storm", random), "storm");
  assert.match(crowdFor("upto4:3:Push=0", () => 0.9), /^4:3:Push=0$/);
});
