// The game on screen and the game with drawing off must play out the same, frame by frame, for the same inputs.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { start } from "../lib/load.mjs";
import { controls } from "../lib/quiet.mjs";
import { open } from "../lib/film.mjs";
import { Dropper } from "../play/dropper.mjs";

// Runs in both places. The inputs are made up, but smooth, and include events a viewer could send.
const drive = `(tap, me, refresh, live, level) => {
  tap.calm(); tap.maps.seed(level + 5); tap.go(level); me.rest();
  const path = [];
  for (let f = 0; f < 900; f++) {
    if (f === 150) live({ type: "gift", username: "a", giftName: "Flip Controls", count: 1, amount: 4 });
    if (f === 300) live({ type: "gift", username: "b", giftName: "Slow Down", count: 1, amount: 3 });
    if (f === 420) live({ type: "gift", username: "c", giftName: "Spin Obstacles Faster", count: 1, amount: 5 });
    if (f % 6 === 0) me.act([Math.sin(f / 37 + level) * 0.8, Math.cos(f / 23) * 0.7, Math.sin(f / 90)]);
    me.frame(1 / 60);
    refresh(1000 / 60);
    path.push([tap.mode, tap.me.x, tap.me.y, tap.me.z, tap.me.next, tap.time]);
  }
  return path;
}`;

test("drawing on and drawing off give the same game", { timeout: 100000, skip: fs.existsSync(new URL("../players/dropper.json", import.meta.url)) ? false : "train a player first" }, async () => {
  const film = await open("dropper", "level=1&seed=1&nopanel");
  const g = start("dropper", { seed: 1 }), me = new Dropper(g.tap, controls(g.page));
  try {
    for (const level of [0, 37, 99, 140]) {
      const seen = JSON.parse(await film.run(`(() => { const p = window.__harness; p.before = null; return JSON.stringify((${drive})(p.tap, p.me, p.refresh, p.live, ${level})); })()`));
      const made = (0, eval)(drive)(g.tap, me, g.page.refresh, g.tap.gift, level);
      assert.equal(seen.length, made.length);
      seen.forEach((s, f) => { for (let i = 0; i < s.length; i++) typeof s[i] === "number" ? assert.ok(Math.abs(s[i] - made[f][i]) < 1e-9, `level ${level + 1}, frame ${f}, number ${i}: ${s[i]} on screen, ${made[f][i]} off`) : assert.equal(s[i], made[f][i], `level ${level + 1}, frame ${f}`); });
      assert.ok(made.some((m) => m[4] > 0) || made.some((m) => m[0] === "dead"), "nothing happened");
    }
    assert.deepEqual(film.problems, []);
  } finally { await film.close(); }
});
