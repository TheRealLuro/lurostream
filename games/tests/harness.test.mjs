// The harness itself: the starter game is ready to train, and the checker finds the usual mistakes. Needs no download.
//   node --test games/tests/harness.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as starter from "../lib/starter.mjs";
import { check } from "../check.mjs";
import { judge } from "../judge.mjs";

const quick = { decisions: 700 };
/** The starter game with one thing broken. */
const broken = (change) => ({ ...starter, Practice: class extends starter.Practice { constructor(...a) { super(...a); change(this); } } });
const found = async (game) => { const r = await check(game, quick); return [...r.problems, ...r.look].join("; "); };

test("the starter game has nothing wrong with it", async () => {
  const { problems, look, facts } = await check(starter);
  assert.deepEqual([problems, look], [[], []]);
  assert.ok(facts.tries_finished >= 4);
});

test("the checker finds the mistakes that waste a training", async () => {
  assert.match(await found({ ...starter, SCORE: undefined }), /does not export SCORE/);
  assert.match(await found({ ...starter, SCORE: "points" }), /not in EXTRA/);
  assert.match(await found(broken((p) => { const s = p.me.sense.bind(p.me); p.me.sense = (o) => { s(o); o[2] = 0 / 0; return o; }; })), /not numbers.*hand/);
  assert.match(await found(broken((p) => { const s = p.me.sense.bind(p.me); p.me.sense = (o) => { s(o); o[0] *= 500; return o; }; })), /beyond 20.*x/);
  assert.match(await found(broken((p) => { p.me.act = () => {}; })), /actions do nothing/);
  assert.match(await found(broken((p) => { const s = p.step.bind(p); p.step = (a) => ({ ...s(a), reward: 0 }); })), /reward never changed/);
  assert.match(await found(broken((p) => { const s = p.step.bind(p); p.step = (a) => ({ ...s(a), ended: 0 }); })), /no try ended/);
  assert.match(await found(broken((p) => { p.game.random = Math.random; })), /same seed did not give the same game/);
});

test("viewers can do everything in the starter's list, and each one matters", () => {
  for (const e of starter.EVENTS) {
    const p = new starter.Practice(3, { crowd: "none" }), before = p.game.things.length;
    p.game.gift({ giftName: e.gift, amount: e.usual });
    if (e.unit === "seconds") assert.equal(p.game.left[e.gift], e.usual, e.gift);
    else assert.equal(p.game.things.length, before + e.usual, e.gift);
  }
});

test("the trainer gets the right numbers from serve.mjs", async () => {
  const p = spawn(process.execPath, [fileURLToPath(new URL("../serve.mjs", import.meta.url)), "starter", "3", "1", "busy"]), parts = [];
  p.stdout.on("data", (d) => parts.push(d));
  const until = async (n) => { while (Buffer.concat(parts).length < n) await new Promise((r) => setTimeout(r, 5)); return Buffer.concat(parts); };
  const line = (await until(200)).indexOf("\n") + 1, about = JSON.parse(Buffer.concat(parts).subarray(0, line));
  assert.deepEqual([about.senses, about.actions, about.score], [starter.SENSES, starter.ACTIONS, "won"]);
  const size = 3 * (about.senses.length + 2 + about.extra.length) * 4;
  await until(line + size);
  p.stdin.write(Buffer.from(new Float32Array([1, -1, 0]).buffer));
  const all = await until(line + 2 * size), now = new Float32Array(new Uint8Array(all.subarray(line + size, line + 2 * size)).buffer), wide = size / 12;
  assert.ok(now[2] > 0 && now[wide + 2] < 0 && now[2 * wide + 2] === 0, "each game got its own move");
  p.stdin.end();
  await new Promise((r) => p.on("exit", r));
});

test("the judge is fair: the same player twice scores the same, and a better one wins", async () => {
  const lazy = { think: () => [0] }, catcher = { think: (s) => { for (let i = 8; i < s.length; i += 4) if (s[i] && !s[i + 3]) return [Math.max(-1, Math.min(1, s[i + 1] * 6)) * (s[4] ? -1 : 1)]; return [0]; } };
  const [a, b] = await judge("starter", [lazy, lazy], { tries: 6, crowd: "busy" }), [c, d] = await judge("starter", [lazy, catcher], { tries: 6, crowd: "busy" });
  assert.deepEqual(a, b);
  assert.ok(d.every((v, i) => v > c[i]), `${c} against ${d}`);
});
