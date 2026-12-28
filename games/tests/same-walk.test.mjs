// The two walking games on screen and with drawing off must play out the same for the same mouse and keys.
// Strimmer matches exactly. Leaf Blower scatters leaves at random and the drawing uses up random numbers too,
// so there the walk may drift a little where it wades through a pile.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { open } from "../lib/film.mjs";

const drive = `async (tap, me, refresh, live) => {
  for (let f = 0; f < 10; f++) refresh(1000 / 60); // both frame limiters fall into step
  tap.calm(); me.rest();
  const path = [];
  for (let f = 0; f < 900; f++) {
    if (f === 120) live({ type: "gift", username: "a", giftName: "Reverse Controls", count: 1, amount: 3 });
    if (f === 400) live({ type: "gift", username: "b", giftName: "Speed Boost", count: 1, amount: 4 });
    if (f % 6 === 0) me.act([Math.cos(f / 160), Math.sin(f / 90) * 0.6, Math.sin(f / 200), Math.sin(f / 70), 1]);
    me.frame(1 / 60);
    refresh(1000 / 60);
    path.push([me.x, me.z, me.yaw, tap.field.left]);
  }
  return path;
}`;

for (const [game, metres, share] of [["strimmer", 1e-6, 0], ["leaf-blower", 1, 0.15]]) test(`${game}: drawing on and drawing off give the same game`, { timeout: 100000, skip: fs.existsSync(new URL(`../players/${game}.json`, import.meta.url)) ? false : "train a player first" }, async () => {
  const { SENSES, ACTIONS } = await import(`../play/${game}.mjs`), { Practice } = await import(`../lib/${game}.mjs`);
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "same-")), player = path.join(home, "still.json");
  fs.writeFileSync(player, JSON.stringify({ senses: SENSES, actions: ACTIONS, mean: SENSES.map(() => 0), scale: SENSES.map(() => 1), layers: [{ in: SENSES.length, out: ACTIONS.length, weight: Array(SENSES.length * ACTIONS.length).fill(0), bias: ACTIONS.map(() => 0) }] }));
  const film = await open(game, "seed=1&nopanel&fresh&plain", { player }), p = new Practice(1, { crowd: "none" });
  await p.ready();
  try {
    // An empty hook keeps the mouse with the player while its own thinking is off.
    const seen = JSON.parse(await film.run(`(async () => { const p = window.__harness; p.before = () => {}; return JSON.stringify(await (${drive})(p.tap, p.me, p.refresh, p.live)); })()`));
    const made = await (0, eval)(drive)(p.tap, p.me, p.page.refresh, p.tap.gift);
    let walked = 0;
    seen.forEach((s, f) => {
      const m = made[f], off = Math.hypot(s[0] - m[0], s[1] - m[1]);
      assert.ok(off <= metres, `frame ${f}: ${off} m apart`);
      assert.ok(Math.abs(s[2] - m[2]) < 1e-9, `frame ${f}: facing ${s[2]} on screen, ${m[2]} off`);
      if (f) walked += Math.hypot(m[0] - made[f - 1][0], m[1] - made[f - 1][1]);
    });
    const [a, b] = [1e6 - seen.at(-1)[3], 1e6 - made.at(-1)[3]];
    console.log(`${game}: walked ${walked.toFixed(0)} m, did ${a} on screen and ${b} off`);
    assert.ok(walked > 20 && a > 500, "nothing happened");
    assert.ok(Math.abs(a - b) <= share * Math.max(a, b), `did ${a} on screen and ${b} off`);
    assert.deepEqual(film.problems, []);
  } finally { await film.close(); fs.rmSync(home, { recursive: true, force: true }); }
});
